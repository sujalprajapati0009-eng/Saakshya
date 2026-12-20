"""Link graph, owner detection and auto-suggested questions (all computed automatically from the evidence)."""
import re
from collections import Counter, defaultdict
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from .extract import extract_datetimes, extract_entities
from .models import Chunk, Document
from .services import TYPE_LABELS

GRAPH_TYPES = {"phone", "upi_id", "ip_address", "bank_account", "email", "imei"}
NAME = r"([A-Z][a-z]+(?: [A-Z][a-z]+){1,2})"
ID_CHUNK = r"(\+?91[\s-]?\d{5}[\s-]?\d{5}|[\w.\-]+@[\w.\-]+|\d{1,3}(?:\.\d{1,3}){3}|\d{9,18})"
OWNER_PATTERNS = [
    re.compile(NAME + r"\s*\((\+91[\d\s-]{10,14})\)"),                                         # Kabir Sethi (+91 90000 77881)
    re.compile(ID_CHUNK + r"[^.\n]{0,80}?\b(?:belongs to|in the name of|registered in the name of|subscriber name)\s+" + NAME),
    re.compile(r"(?:belongs to|in the name of)\s+" + NAME + r"[^.\n]{0,40}?registered mobile(?: number)?\s+(\+91[\d\s-]{10,14})"),
]
HEADER_NAME = re.compile(r"Name:\s*" + NAME)
MY_ID = re.compile(r"\b(?:My|my)\b[^.\n]{0,40}?\b(?:is|:)\s+" + ID_CHUNK)
HEADER_ID = re.compile(r"(?:Mobile number|Registered mobile number)\s*:\s*(\+91[\d\s-]{10,14})")
KV = re.compile(r"(\w+):\s*([^;]+)")
EDGE_KIND = {"call_records": "call", "financial_records": "money", "chat_log": "chat", "system_log": "login",
             "email_export": "record", "witness_statement": "statement", "pdf_report": "report"}


def _norm_ids(text: str) -> list[tuple[str, str]]:
    return [(t, v) for t, v, _ in extract_entities(text)]


def _rows(db: Session, case_id: int):
    return db.execute(select(Chunk, Document).join(Document, Chunk.document_id == Document.id)
                      .where(Chunk.case_id == case_id).order_by(Chunk.id)).all()


def owners(db: Session, case_id: int, rows=None) -> dict[str, dict]:
    """identifier value -> {name, file, locator}. Found from phrases like 'belongs to X' or a statement header."""
    rows = rows or _rows(db, case_id)
    votes: dict[str, Counter] = defaultdict(Counter)
    where: dict[tuple, tuple] = {}

    def add(raw_id, name, d, c):
        ids = _norm_ids(raw_id)
        if not ids and re.fullmatch(r"\d{9,18}", raw_id.strip()):
            ids = [("bank_account", raw_id.strip())]  # bare account number
        for _, v in ids:
            votes[v][name] += 1
            where.setdefault((v, name), (d.filename, c.locator))

    for c, d in rows:
        t = c.text
        for m in OWNER_PATTERNS[0].finditer(t):
            add(m.group(2), m.group(1), d, c)
        for m in OWNER_PATTERNS[1].finditer(t):
            add(m.group(1), m.group(2), d, c)
        for m in OWNER_PATTERNS[2].finditer(t):
            add(m.group(2), m.group(1), d, c)
        hn = HEADER_NAME.search(t)
        if hn:
            for m in HEADER_ID.finditer(t):
                add(m.group(1), hn.group(1), d, c)
    # "My UPI ID is X" inside a statement whose first chunk has "Name: N"
    first_name = {}
    for c, d in rows:
        if d.id not in first_name:
            hn = HEADER_NAME.search(c.text)
            first_name[d.id] = hn.group(1) if hn else None
    for c, d in rows:
        n = first_name.get(d.id)
        if n and d.doc_type == "witness_statement":
            for m in MY_ID.finditer(c.text):
                add(m.group(1), n, d, c)
    out = {}
    for v, cnt in votes.items():
        name, _ = cnt.most_common(1)[0]
        f, loc = where[(v, name)]
        out[v] = {"name": name, "file": f, "locator": loc}
    return out


def graph(db: Session, case_id: int) -> dict:
    rows = _rows(db, case_id)
    own = owners(db, case_id, rows)
    nodes: dict[str, dict] = {}
    edges: dict[tuple, dict] = {}
    for c, d in rows:
        ents = [(t, v) for t, v in _norm_ids(c.text) if t in GRAPH_TYPES]
        uniq = list(dict.fromkeys(ents))
        for t, v in uniq:
            n = nodes.setdefault(v, {"id": v, "type": t, "type_label": TYPE_LABELS.get(t, t), "files": set(), "mentions": 0,
                                     "owner": own.get(v, {}).get("name")})
            n["files"].add(d.filename)
            n["mentions"] += 1
        kind = EDGE_KIND.get(d.doc_type, "mentioned")
        directed = []
        if d.doc_type in ("call_records", "financial_records"):
            kv = {k.lower(): val.strip() for k, val in KV.findall(c.text)}
            src = kv.get("caller_number") or kv.get("debit_upi") or kv.get("from")
            dst = kv.get("called_number") or kv.get("credit_upi") or kv.get("to")
            if not (src and dst) and kv.get("account") and kv.get("counterparty"):
                acct, cp, tt = kv["account"], kv["counterparty"], kv.get("txn_type", "").upper()
                src, dst = (cp, acct) if "CREDIT" in tt and "DEBIT" not in tt else (acct, cp)
            def ids_of(x):
                found = [v for _, v in _norm_ids(x or "")]
                if not found:
                    found = re.findall(r"\b\d{9,18}\b", x or "")
                return found
            s_ids, d_ids = ids_of(src), ids_of(dst)
            if s_ids and d_ids:
                directed.append((s_ids[0], d_ids[0], kv.get("amount_inr")))
        pairs = [(a, b, amt) for a, b, amt in directed] or \
                [(uniq[i][1], uniq[j][1], None) for i in range(len(uniq)) for j in range(i + 1, len(uniq))]
        for a, b, amt in pairs:
            if a == b or a not in nodes or b not in nodes:
                continue
            key = (a, b) if directed else tuple(sorted((a, b)))
            e = edges.setdefault(key, {"source": key[0], "target": key[1], "kind": kind, "directed": bool(directed),
                                       "weight": 0, "amount": 0, "sources": []})
            e["weight"] += 1
            if amt and amt.replace(".", "").isdigit():
                e["amount"] += float(amt)
            if len(e["sources"]) < 6:
                e["sources"].append({"file": d.filename, "locator": c.locator})
    deg = Counter()
    for e in edges.values():
        deg[e["source"]] += 1
        deg[e["target"]] += 1
    out_nodes = []
    for n in nodes.values():
        out_nodes.append({**n, "files": sorted(n["files"]), "file_count": len(n["files"]), "degree": deg[n["id"]]})
    return {"nodes": out_nodes, "edges": list(edges.values()), "owners": own}


def suggestions(db: Session, case_id: int) -> list[dict]:
    """Investigative questions generated from the case data itself (no AI needed, instant)."""
    rows = _rows(db, case_id)
    if not rows:
        return []
    g = graph(db, case_id)
    nodes = sorted(g["nodes"], key=lambda n: (-n["file_count"], -n["degree"]))
    types = {d.doc_type for _, d in rows}
    out = []

    def label(n):
        return f"{n['id']} ({n['owner']})" if n.get("owner") else n["id"]

    outgoing = Counter(e["source"] for e in g["edges"] if e["kind"] == "call" and e["directed"])
    phones = sorted([n for n in nodes if n["type"] == "phone" and n["file_count"] > 1],
                    key=lambda n: (-outgoing[n["id"]], -n["file_count"]))
    if phones and "call_records" in types and outgoing[phones[0]["id"]]:
        out.append({"q": f"Which numbers did {phones[0]['id']} call, and when?",
                    "why": f"{label(phones[0])} appears in {phones[0]['file_count']} files"})
    ips = [n for n in nodes if n["type"] == "ip_address" and n["file_count"] > 1]
    if ips:
        out.append({"q": f"Who was the IP address {ips[0]['id']} assigned to, and what was done from it?",
                    "why": f"IP links {ips[0]['file_count']} files"})
    money_in, money_out = Counter(), Counter()
    for e in g["edges"]:
        if e["kind"] == "money" and e["directed"]:
            money_out[e["source"]] += e["amount"] or 1
            money_in[e["target"]] += e["amount"] or 1
    # possible mule: large amounts both come in and go out
    mules = sorted([v for v in money_in if money_out[v]], key=lambda v: -min(money_in[v], money_out[v]))
    if mules:
        n = next(x for x in nodes if x["id"] == mules[0])
        out.append({"q": f"Where did the money received by {n['id']} go?", "why": "Money both enters and leaves this account (possible mule)"})
    else:
        upis = [n for n in nodes if n["type"] in ("upi_id", "bank_account") and n["file_count"] > 1]
        if upis:
            out.append({"q": f"Which transactions involve {upis[0]['id']}?", "why": f"appears in {upis[0]['file_count']} files"})
    people = []
    for c, d in rows:
        if d.doc_type == "witness_statement":
            m = HEADER_NAME.search(c.text)
            if m and m.group(1) not in people:
                people.append(m.group(1))
    for p in people[-2:][::-1]:
        out.append({"q": f"Does {p}'s statement match the call records, logs and chats?", "why": "Checks the statement against other evidence"})
    days = Counter()
    for c, _ in rows:
        for dt, has_time, _, _ in extract_datetimes(c.text):
            if has_time and dt <= datetime.now():
                days[dt.date()] += 1
    if days:
        day, n = days.most_common(1)[0]
        out.append({"q": f"What happened on {day.strftime('%d %B %Y').lstrip('0')}?", "why": f"busiest day in the evidence ({n} timestamped events)"})
    if "seizure_memo" in types or "pdf_report" in types:
        out.append({"q": "What was seized and what did the forensic examination find?", "why": "Seizure memo / lab report present"})
    return out[:7]


def overview(db: Session, case_id: int) -> dict:
    """Case-at-a-glance numbers and automatically generated key findings (each linked to where to look)."""
    import json as _json
    from pathlib import Path as _Path

    from . import contradictions as _contra
    from .audit import verify_chain
    from .models import AuditLog, ChunkFlag
    from .services import case_timeline, sha256_file, stored_file

    docs = db.execute(select(Document).where(Document.case_id == case_id)).scalars().all()
    g = graph(db, case_id)
    items = _contra.list_items(db, case_id)
    tl = case_timeline(db, case_id)
    flags = db.execute(select(ChunkFlag).where(ChunkFlag.case_id == case_id)).scalars().all()
    queries = db.execute(select(AuditLog).where(AuditLog.case_id == case_id, AuditLog.action == "QUERY")).scalars().all()
    failed = [d.filename for d in docs if not (stored_file(d).exists() and sha256_file(stored_file(d)) == d.sha256)]

    by_type = Counter(d.doc_type for d in docs)
    timed = [e for e in tl if e["has_time"]]
    per_day = Counter(e["datetime"][:10] for e in timed)
    money = sorted([e for e in g["edges"] if e["kind"] == "money" and e["directed"] and e["amount"] > 0], key=lambda e: -e["amount"])
    m_in, m_out = Counter(), Counter()
    for e in money:
        m_out[e["source"]] += e["amount"]
        m_in[e["target"]] += e["amount"]
    # possible mule = receives a large amount and forwards most of it (50-120 %) onwards
    mules = sorted([v for v in m_in if m_in[v] >= 10000 and 0.5 * m_in[v] <= m_out[v] <= 1.2 * m_in[v]], key=lambda v: -m_in[v])
    people = sorted({o["name"] for o in g["owners"].values()})
    linked = sorted([n for n in g["nodes"] if n["file_count"] > 1], key=lambda n: (-n["file_count"], -n["degree"]))
    answered = abstained = 0
    for q in queries:
        st = _json.loads(q.details).get("status")
        abstained += st == "abstained"
        answered += st != "abstained"
    own = g["owners"]
    nm = lambda v: f"{v} ({own[v]['name']})" if v in own else v  # noqa: E731

    findings = []
    if failed:
        findings.append({"level": "critical", "text": f"{len(failed)} evidence file(s) no longer match their intake hash: {', '.join(failed[:3])}.", "tab": "evidence"})
    if items:
        top = items[0]
        findings.append({"level": "high", "text": f"{len(items)} contradiction(s) between statements and records. Top: {top['explanation']}", "tab": "contradictions"})
    if money:
        e = money[0]
        findings.append({"level": "high", "text": f"Largest transfer: Rs. {e['amount']:,.0f} from {nm(e['source'])} to {nm(e['target'])}.", "tab": "graph",
                         "ask": f"Where did the money received by {e['target']} go?"})
    for v in mules[:2]:
        findings.append({"level": "high", "text": f"Possible mule account: {nm(v)} received Rs. {m_in[v]:,.0f} and sent out Rs. {m_out[v]:,.0f}.", "tab": "graph",
                         "ask": f"Where did the money received by {v} go?"})
    if linked:
        n = linked[0]
        findings.append({"level": "medium", "text": f"{nm(n['id'])} links {n['file_count']} different evidence files.", "tab": "entities",
                         "ask": f"What do the documents say about {n['id']}?"})
    if flags:
        findings.append({"level": "medium", "text": f"The shield blocked {len(flags)} passage(s) that tried to manipulate the AI.", "tab": "evidence"})
    if per_day:
        d, c = per_day.most_common(1)[0]
        findings.append({"level": "info", "text": f"Busiest day in the evidence: {d} with {c} timestamped events.", "tab": "timeline",
                         "ask": f"What happened on {datetime.strptime(d, '%Y-%m-%d').strftime('%d %B %Y').lstrip('0')}?"})
    future = [e for e in tl if e.get("future")]
    if future:
        findings.append({"level": "critical", "text": f"{len(future)} timestamp(s) are in the future - check for wrong clocks or back-dated documents.", "tab": "timeline"})
    if not failed and docs:
        findings.append({"level": "good", "text": f"All {len(docs)} evidence files match the SHA-256 recorded at intake.", "tab": "evidence"})

    return {
        "stats": {"files": len(docs), "bytes": sum(d.size_bytes for d in docs), "chunks": sum(d.num_chunks for d in docs),
                  "identifiers": len(g["nodes"]), "linked_identifiers": len(linked), "people": people,
                  "money_total": sum(e["amount"] for e in money), "transfers": len(money), "mules": [nm(v) for v in mules],
                  "contradictions": len(items), "contradictions_high": sum(1 for i in items if i["severity"] == "high"),
                  "events": len(timed), "first_event": timed[0]["datetime"] if timed else None, "last_event": timed[-1]["datetime"] if timed else None,
                  "integrity_failed": len(failed), "shield_flags": len(flags), "questions": len(queries), "answered": answered,
                  "abstained": abstained, "chain_ok": verify_chain(db)["ok"]},
        "by_type": [{"type": t, "count": c} for t, c in by_type.most_common()],
        "per_day": [{"day": d, "count": per_day[d]} for d in sorted(per_day)],
        "findings": findings,
    }

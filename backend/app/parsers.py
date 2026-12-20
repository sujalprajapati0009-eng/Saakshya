"""Turns an evidence file into citable chunks, each with a precise locator
(row number, page + paragraph, line range or record number)."""
import csv
import io
import json
import re
from pathlib import Path

CHAT_LINE = re.compile(r"^\[?\d{1,2}[/\-.]\d{1,2}[/\-.]\d{2,4},?\s+\d{1,2}:\d{2}")
LOG_LINE = re.compile(r"^\s*(?:\d{4}-\d{2}-\d{2}[T\s]\d{2}:\d{2}|[A-Z][a-z]{2}\s+\d{1,2}\s+\d{2}:\d{2})")

SUPPORTED = {".txt", ".md", ".log", ".csv", ".json", ".pdf"}


def detect_doc_type(filename: str, text: str) -> str:
    name = filename.lower()
    ext = Path(name).suffix
    if ext == ".pdf":
        return "pdf_report"
    if ext == ".csv":
        if any(k in name for k in ("cdr", "call")):
            return "call_records"
        if any(k in name for k in ("bank", "upi", "txn", "transaction")):
            return "financial_records"
        return "csv_records"
    if ext == ".json":
        return "email_export" if "email" in name or '"subject"' in text[:5000] else "json_records"
    lines = [l for l in text.splitlines() if l.strip()]
    if ext == ".log" or (lines and sum(bool(LOG_LINE.match(l)) for l in lines) / len(lines) > 0.5):
        return "system_log"
    if "chat" in name or "whatsapp" in name or (lines and sum(bool(CHAT_LINE.match(l)) for l in lines) / len(lines) > 0.4):
        return "chat_log"
    if "statement" in name:
        return "witness_statement"
    if "seizure" in name:
        return "seizure_memo"
    if "fir" in name:
        return "fir_report"
    return "report"


def _decode(data: bytes) -> str:
    for enc in ("utf-8-sig", "utf-16"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("latin-1", errors="replace")


def _windows(lines: list[str], size: int, stride: int, offset: int = 1):
    out = []
    i = 0
    while i < len(lines):
        block = lines[i:i + size]
        if any(l.strip() for l in block):
            start, end = i + offset, i + offset + len(block) - 1
            out.append((f"lines {start}-{end}" if end > start else f"line {start}", "\n".join(block).strip()))
        if i + size >= len(lines):
            break
        i += stride
    return out


def _prose_chunks(text: str, max_chars: int = 700, line_offset: int = 1):
    """Paragraph-based chunks with line ranges, merging small paragraphs."""
    lines = text.splitlines()
    paras, cur, cur_start = [], [], None
    for idx, line in enumerate(lines):
        if line.strip():
            if cur_start is None:
                cur_start = idx
            cur.append(line)
        elif cur:
            paras.append((cur_start, idx - 1, "\n".join(cur)))
            cur, cur_start = [], None
    if cur:
        paras.append((cur_start, len(lines) - 1, "\n".join(cur)))
    chunks, buf, bstart, bend = [], "", None, None
    for s, e, p in paras:
        if buf and len(buf) + len(p) > max_chars:
            chunks.append((bstart, bend, buf))
            buf, bstart = "", None
        if bstart is None:
            bstart = s
        buf = (buf + "\n" + p).strip()
        bend = e
    if buf:
        chunks.append((bstart, bend, buf))
    out = []
    for s, e, t in chunks:
        a, b = s + line_offset, e + line_offset
        out.append((f"lines {a}-{b}" if b > a else f"line {a}", t))
    return out


def parse_file(filename: str, data: bytes) -> tuple[str, list[tuple[str, str]], str]:
    """Returns (doc_type, [(locator, text)], full_text)."""
    ext = Path(filename).suffix.lower()

    if ext == ".pdf":
        from pypdf import PdfReader
        reader = PdfReader(io.BytesIO(data))
        chunks, pages = [], []
        for pno, page in enumerate(reader.pages, 1):
            ptext = page.extract_text() or ""
            pages.append(ptext)
            paras = [p.strip() for p in re.split(r"\n\s*\n|(?<=[.:])\n(?=[A-Z0-9*])", ptext) if p.strip()]
            buf, k = "", 0
            for para in paras:
                para = re.sub(r"\s*\n\s*", " ", para)
                if buf and len(buf) + len(para) > 700:
                    k += 1
                    chunks.append((f"page {pno}, part {k}", buf))
                    buf = ""
                buf = (buf + " " + para).strip()
            if buf:
                k += 1
                chunks.append((f"page {pno}, part {k}", buf))
        return "pdf_report", chunks, "\n\n".join(pages)

    text = _decode(data)
    doc_type = detect_doc_type(filename, text)

    if ext == ".csv":
        reader = csv.reader(io.StringIO(text))
        rows = list(reader)
        if not rows:
            return doc_type, [], text
        header = [h.strip() for h in rows[0]]
        chunks = []
        for i, row in enumerate(rows[1:], 1):
            if not any(c.strip() for c in row):
                continue
            pairs = [f"{header[j] if j < len(header) else f'col{j+1}'}: {v.strip()}" for j, v in enumerate(row) if v.strip()]
            chunks.append((f"row {i} (file line {i + 1})", "; ".join(pairs)))
        return doc_type, chunks, text

    if ext == ".json":
        try:
            obj = json.loads(text)
        except json.JSONDecodeError:
            return doc_type, _prose_chunks(text), text
        records = None
        if isinstance(obj, list):
            records = obj
        elif isinstance(obj, dict):
            for v in obj.values():
                if isinstance(v, list) and v and isinstance(v[0], dict):
                    records = v
                    break
        if records:
            chunks = []
            for i, rec in enumerate(records, 1):
                if isinstance(rec, dict):
                    t = "; ".join(f"{k}: {v}" for k, v in rec.items())
                    rid = rec.get("message_id") or rec.get("id")
                    chunks.append((f"record {i}" + (f" ({rid})" if rid else ""), t))
                else:
                    chunks.append((f"record {i}", str(rec)))
            return doc_type, chunks, text
        return doc_type, _prose_chunks(json.dumps(obj, indent=2)), text

    lines = text.splitlines()
    if doc_type in ("system_log", "chat_log"):
        return doc_type, _windows(lines, size=4, stride=3), text
    return doc_type, _prose_chunks(text), text

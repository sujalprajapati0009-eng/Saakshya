"""Evidence ingestion, integrity verification, entity cross-referencing and timeline building."""
import hashlib
import os
import re
import stat
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import config, retrieval, shield
from .audit import log_event
from .extract import extract_datetimes, extract_entities
from .models import Chunk, Document, now_utc
from .parsers import SUPPORTED, parse_file


class IngestError(Exception):
    pass


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def _safe_name(name: str) -> str:
    name = Path(name).name
    return re.sub(r"[^A-Za-z0-9._\- ]", "_", name)[:150] or "evidence"


def ingest_file(db: Session, case_id: int, filename: str, data: bytes, uploaded_by: str) -> dict:
    ext = Path(filename).suffix.lower()
    if ext not in SUPPORTED:
        raise IngestError(f"{filename}: unsupported type {ext or '(none)'}. Supported: {', '.join(sorted(SUPPORTED))}")
    if len(data) > config.MAX_UPLOAD_MB * 1024 * 1024:
        raise IngestError(f"{filename}: larger than {config.MAX_UPLOAD_MB} MB")
    digest = sha256_bytes(data)

    dup = db.execute(select(Document).where(Document.case_id == case_id, Document.sha256 == digest)).scalar_one_or_none()
    if dup:
        log_event(db, uploaded_by, "DUPLICATE_REJECTED", {"filename": filename, "sha256": digest, "duplicate_of": dup.filename}, case_id)
        return {"filename": filename, "status": "duplicate", "sha256": digest,
                "message": f"Identical file already in case as '{dup.filename}' (same SHA-256). Not added again."}

    try:
        doc_type, chunks, _ = parse_file(filename, data)
    except Exception as exc:
        raise IngestError(f"{filename}: could not be parsed ({exc})") from exc
    if not chunks:
        raise IngestError(f"{filename}: no readable text found")

    case_dir = config.STORAGE_DIR / f"case_{case_id}"
    case_dir.mkdir(parents=True, exist_ok=True)
    path = case_dir / f"{digest[:12]}_{_safe_name(filename)}"
    if path.exists():
        os.chmod(path, stat.S_IWRITE | stat.S_IREAD)
    path.write_bytes(data)
    os.chmod(path, stat.S_IREAD)  # stored evidence is read-only

    doc = Document(case_id=case_id, filename=_safe_name(filename), doc_type=doc_type, sha256=digest, size_bytes=len(data),
                   storage_path=str(path), uploaded_by=uploaded_by or "anonymous", num_chunks=len(chunks),
                   last_verified_at=now_utc(), last_verify_ok=1)
    db.add(doc)
    db.flush()
    for i, (loc, txt) in enumerate(chunks):
        db.add(Chunk(document_id=doc.id, case_id=case_id, chunk_index=i, locator=loc[:120], text=txt))
    db.flush()
    flagged = shield.scan_document(db, doc)  # prompt-injection shield runs automatically on every upload
    log_event(db, uploaded_by, "EVIDENCE_INGESTED",
              {"document_id": doc.id, "filename": doc.filename, "sha256": digest, "size_bytes": len(data),
               "doc_type": doc_type, "chunks": len(chunks)}, case_id)
    if flagged:
        log_event(db, "prompt-shield", "INJECTION_FLAGGED",
                  {"document_id": doc.id, "filename": doc.filename, "flagged_chunks": flagged}, case_id)
    retrieval.invalidate(case_id)
    return {"filename": doc.filename, "status": "ingested", "document_id": doc.id, "sha256": digest,
            "doc_type": doc_type, "chunks": len(chunks), "injection_flags": flagged}



def stored_file(doc) -> Path:
    """Where the stored evidence copy is now. The database keeps the full path from intake; if the project
    folder was moved or renamed, look for the same file under the current STORAGE_DIR instead."""
    p = Path(doc.storage_path)
    if p.exists():
        return p
    alt = config.STORAGE_DIR / f"case_{doc.case_id}" / Path(str(doc.storage_path).replace("\\", "/")).name
    return alt if alt.exists() else p


def verify_document(db: Session, doc: Document, actor: str, log: bool = True) -> dict:
    path = stored_file(doc)
    if not path.exists():
        ok, current, msg = False, None, "Stored evidence file is MISSING from storage."
    else:
        current = sha256_file(path)
        ok = current == doc.sha256
        msg = "Integrity verified: current SHA-256 matches the hash recorded at intake." if ok else \
            "TAMPERING DETECTED: the stored file no longer matches the hash recorded at intake."
    doc.last_verified_at = now_utc()
    doc.last_verify_ok = 1 if ok else 0
    if log:
        log_event(db, actor, "INTEGRITY_CHECK", {"document_id": doc.id, "filename": doc.filename, "ok": ok,
                                                 "recorded_sha256": doc.sha256, "current_sha256": current}, doc.case_id, commit=False)
    db.commit()
    return {"document_id": doc.id, "filename": doc.filename, "ok": ok, "recorded_sha256": doc.sha256,
            "current_sha256": current, "message": msg, "checked_at": doc.last_verified_at.isoformat() + "Z"}


def quick_integrity(doc_ids: set[int], db: Session) -> dict[int, bool]:
    out = {}
    for d in db.execute(select(Document).where(Document.id.in_(doc_ids))).scalars():
        p = stored_file(d)
        out[d.id] = p.exists() and sha256_file(p) == d.sha256
    return out


TYPE_LABELS = {"phone": "Phone number", "upi_id": "UPI ID", "ip_address": "IP address", "email": "Email",
               "transaction_id": "Transaction / UTR", "bank_account": "Bank account", "imei": "IMEI"}


def case_entities(db: Session, case_id: int) -> list[dict]:
    rows = db.execute(select(Chunk, Document).join(Document, Chunk.document_id == Document.id)
                      .where(Chunk.case_id == case_id).order_by(Chunk.id)).all()
    agg: dict[tuple, dict] = {}
    for c, d in rows:
        for etype, value, raw in extract_entities(c.text):
            key = (etype, value)
            e = agg.setdefault(key, {"type": etype, "type_label": TYPE_LABELS.get(etype, etype), "value": value,
                                     "mentions": 0, "documents": defaultdict(list)})
            e["mentions"] += 1
            if c.locator not in e["documents"][d.filename]:
                e["documents"][d.filename].append(c.locator)
    out = []
    for e in agg.values():
        docs = [{"filename": fn, "locators": locs[:8], "more": max(0, len(locs) - 8)} for fn, locs in e["documents"].items()]
        out.append({**e, "documents": docs, "document_count": len(docs)})
    out.sort(key=lambda x: (-x["document_count"], -x["mentions"], x["type"], x["value"]))
    return out


def now_ist() -> datetime:
    return datetime.utcnow() + timedelta(hours=5, minutes=30)


def case_timeline(db: Session, case_id: int) -> list[dict]:
    """All timestamps in the case, normalised and sorted. Any timestamp later than the
    current IST time is flagged: evidence cannot describe the future, so it points to a
    wrong device clock, a typing error or a fabricated/back-dated document."""
    rows = db.execute(select(Chunk, Document).join(Document, Chunk.document_id == Document.id)
                      .where(Chunk.case_id == case_id).order_by(Chunk.id)).all()
    now = now_ist()
    events, seen = [], set()
    for c, d in rows:
        for dt, has_time, raw, pos in extract_datetimes(c.text):
            # the line of text that contains the timestamp
            start = c.text.rfind("\n", 0, pos) + 1
            end = c.text.find("\n", pos)
            line = c.text[start: end if end != -1 else len(c.text)].strip()
            if len(line) > 260:
                s = max(0, pos - start - 100)
                line = ("…" if s else "") + line[s:s + 240] + "…"
            key = (dt, d.id, line)
            if key in seen:
                continue
            seen.add(key)
            future = dt > now if has_time else dt.date() > now.date()
            events.append({"datetime": dt.isoformat(), "has_time": has_time, "raw": raw, "text": line, "future": future,
                           "document_id": d.id, "filename": d.filename, "doc_type": d.doc_type, "locator": c.locator})
    events.sort(key=lambda e: (e["datetime"], e["filename"]))
    return events


def delete_stored_files(docs: list[Document], case_id: int) -> None:
    """Removes stored evidence copies (they are read-only, so make them writable first)."""
    for d in docs:
        p = stored_file(d)
        for f in (p, p.with_suffix(p.suffix + ".orig")):
            try:
                if f.exists():
                    os.chmod(f, stat.S_IWRITE | stat.S_IREAD)
                    f.unlink()
            except OSError:
                pass
    case_dir = config.STORAGE_DIR / f"case_{case_id}"
    try:
        if case_dir.exists() and not any(case_dir.iterdir()):
            case_dir.rmdir()
    except OSError:
        pass

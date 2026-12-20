"""Hash-chained audit log (tamper-evident)."""
import hashlib
import json
import threading

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import AuditLog, now_utc

GENESIS = "0" * 64
_chain_lock = threading.Lock()  # one writer at a time, so two entries never share a prev_hash


def _canonical(details: dict) -> str:
    return json.dumps(details, sort_keys=True, ensure_ascii=False, separators=(",", ":"), default=str)


def _compute_hash(prev_hash: str, case_id, actor: str, action: str, details_json: str, created_at) -> str:
    payload = "|".join([prev_hash, str(case_id or ""), actor, action, details_json, created_at.strftime("%Y-%m-%dT%H:%M:%S")])
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def log_event(db: Session, actor: str, action: str, details: dict, case_id: int | None = None, commit: bool = True) -> AuditLog:
    """Appends one entry and commits immediately (together with the caller's pending changes).
    The lock covers read-last -> insert -> commit, so background jobs and requests cannot fork the chain."""
    with _chain_lock:
        last = db.execute(select(AuditLog).order_by(AuditLog.id.desc()).limit(1)).scalar_one_or_none()
        prev_hash = last.entry_hash if last else GENESIS
        created_at = now_utc()
        details_json = _canonical(details)
        who = (actor or "anonymous")[:100]
        entry = AuditLog(case_id=case_id, actor=who, action=action, details=details_json, created_at=created_at,
                         prev_hash=prev_hash, entry_hash=_compute_hash(prev_hash, case_id, who, action, details_json, created_at))
        db.add(entry)
        db.commit()
    return entry


def verify_chain(db: Session) -> dict:
    entries = db.execute(select(AuditLog).order_by(AuditLog.id.asc())).scalars().all()
    prev = GENESIS
    for e in entries:
        if e.prev_hash != prev:
            return {"ok": False, "checked": len(entries), "broken_at_id": e.id,
                    "reason": f"Entry #{e.id} does not link to the previous entry (an entry before it was deleted or altered)."}
        expected = _compute_hash(e.prev_hash, e.case_id, e.actor, e.action, e.details, e.created_at)
        if expected != e.entry_hash:
            return {"ok": False, "checked": len(entries), "broken_at_id": e.id,
                    "reason": f"Entry #{e.id} content was modified after it was written (hash mismatch)."}
        prev = e.entry_hash
    return {"ok": True, "checked": len(entries), "broken_at_id": None, "reason": "All entries intact. Chain verified."}

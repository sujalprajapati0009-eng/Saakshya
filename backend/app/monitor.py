"""Automatic integrity monitor.

A background thread re-hashes every stored evidence file and re-verifies the audit chain every
INTEGRITY_INTERVAL seconds. Changes are written to the audit log and exposed to the UI, which shows an
alert banner without the investigator clicking anything."""
import logging
import threading
from datetime import datetime
from pathlib import Path

from sqlalchemy import select

from . import config
from .audit import log_event, verify_chain
from .database import SessionLocal
from .models import Case, Document, now_utc
from .services import sha256_file, stored_file

log = logging.getLogger("forensicquery.monitor")

_state = {"running": False, "last_run": None, "interval": config.INTEGRITY_INTERVAL, "checked_files": 0,
          "problems": [], "chain": {"ok": True, "reason": "Not checked yet"}, "runs": 0}
_lock = threading.Lock()
_stop = threading.Event()
_chain_alerted = False


def run_once() -> dict:
    """One full check. Safe to call from the API ("check now") as well as from the thread."""
    global _chain_alerted
    db = SessionLocal()
    try:
        cases = {c.id: c.case_number for c in db.execute(select(Case)).scalars()}
        problems = []
        docs = db.execute(select(Document)).scalars().all()
        for d in docs:
            p = stored_file(d)
            current = sha256_file(p) if p.exists() else None
            ok = current == d.sha256
            was_ok = d.last_verify_ok != 0
            if not ok:
                problems.append({"type": "file", "case_id": d.case_id, "case_number": cases.get(d.case_id, "?"),
                                 "document_id": d.id, "filename": d.filename,
                                 "detail": "File is missing from storage" if current is None else "File content changed after intake (SHA-256 mismatch)"})
            if ok != was_ok:
                d.last_verify_ok = 1 if ok else 0
                d.last_verified_at = now_utc()
                log_event(db, "integrity-monitor", "INTEGRITY_ALERT" if not ok else "INTEGRITY_RESTORED",
                          {"document_id": d.id, "filename": d.filename, "recorded_sha256": d.sha256,
                           "current_sha256": current, "ok": ok}, d.case_id)
        db.commit()
        chain = verify_chain(db)
        if not chain["ok"]:
            problems.append({"type": "audit", "case_id": None, "case_number": None, "document_id": None,
                             "filename": None, "detail": chain["reason"]})
        if not chain["ok"] and not _chain_alerted:
            log.error("Audit chain broken: %s", chain["reason"])
        _chain_alerted = not chain["ok"]
        with _lock:
            _state.update(last_run=datetime.utcnow().replace(microsecond=0).isoformat() + "Z", checked_files=len(docs),
                          problems=problems, chain=chain, runs=_state["runs"] + 1)
        return status()
    finally:
        db.close()


def _loop():
    while not _stop.is_set():
        try:
            run_once()
        except Exception:  # never let the monitor die
            log.exception("Integrity monitor run failed")
        _stop.wait(config.INTEGRITY_INTERVAL)


def start():
    if config.INTEGRITY_INTERVAL <= 0 or _state["running"]:
        return
    _stop.clear()
    threading.Thread(target=_loop, name="integrity-monitor", daemon=True).start()
    _state["running"] = True
    log.info("Integrity monitor started (every %ss)", config.INTEGRITY_INTERVAL)


def stop():
    _stop.set()
    _state["running"] = False


def status() -> dict:
    with _lock:
        return {**_state, "problems": list(_state["problems"])}

"""Saakshya API (FastAPI). Run: uvicorn app.main:app --reload --port 8000

Every case route requires a logged-in user and only works on that user's own cases.
The audit-log 'actor' is taken from the logged-in account, never from the browser."""
import json
import logging
from contextlib import asynccontextmanager

import hashlib

from fastapi import Depends, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select, text
from sqlalchemy.orm import Session

from . import auth, config, contradictions, insights, llm, monitor, shield
from .audit import log_event, verify_chain
from .auth import current_token, current_user, display_name
from .database import SessionLocal, engine, get_db, init_db
from .models import AuditLog, Case, Chunk, ChunkFlag, Contradiction, DocScan, Document, ReportRecord, User
from .qa import answer_question
from .report import build_report
from .retrieval import embedding_backend_name, invalidate
from .services import IngestError, case_entities, case_timeline, delete_stored_files, ingest_file, verify_document

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("forensicquery")


@asynccontextmanager
async def lifespan(app: FastAPI):
    config.STORAGE_DIR.mkdir(parents=True, exist_ok=True)
    init_db()
    log.info("Database ready. LLM: %s", f"{config.LLM_PROVIDER}/{config.LLM_MODEL}" if config.llm_enabled() else "not configured (extractive mode)")
    db = SessionLocal()
    try:
        n = shield.scan_unscanned(db, log_event)  # older evidence gets scanned once by the prompt-injection shield
        if n:
            log.info("Prompt-injection shield scanned %d existing document(s)", n)
    finally:
        db.close()
    monitor.start()
    yield
    monitor.stop()


app = FastAPI(title="Saakshya API", version="1.4.0", lifespan=lifespan,
              description="Retrieval-based evidence Q&A with citations, abstention and tamper-evident audit (FOR06).")


@app.exception_handler(RequestValidationError)
async def validation_error(request, exc: RequestValidationError):
    """Readable form errors, e.g. 'Password must be at least 8 characters.'"""
    msgs = []
    for e in exc.errors():
        m = str(e.get("msg", "Invalid value")).removeprefix("Value error, ")
        field = e.get("loc", [""])[-1]
        if m.startswith("String should have at least"):
            m = f"{str(field).replace('_', ' ').capitalize()} is too short."
        if m not in msgs:
            msgs.append(m)
    return JSONResponse(status_code=422, content={"detail": " ".join(msgs) or "Invalid input."})


@app.exception_handler(Exception)
async def unexpected_error(request, exc: Exception):
    """Show the real cause in the app instead of a bare 'Internal Server Error'."""
    log.exception("Unhandled error on %s %s", request.method, request.url.path)
    return JSONResponse(status_code=500, content={"detail": f"Server error ({type(exc).__name__}): {exc}. "
                                                            "Run 'python check_install.py' in the backend folder to find outdated files."})


app.add_middleware(CORSMiddleware, allow_origins=config.CORS_ORIGINS, allow_credentials=True,
                   allow_methods=["*"], allow_headers=["*"])


# ------------------------------------------------------------------ schemas
class CaseIn(BaseModel):
    case_number: str = Field(min_length=2, max_length=64)
    title: str = Field(min_length=2, max_length=255)
    description: str = ""


class AskIn(BaseModel):
    question: str = Field(min_length=3, max_length=1000)


def _case_or_404(db: Session, case_id: int, user: User) -> Case:
    """Returns the case only if it belongs to the logged-in user (otherwise 404, so other users' cases stay invisible)."""
    case = db.get(Case, case_id)
    if not case or case.owner_id != user.id:
        raise HTTPException(404, "Case not found")
    return case


def _doc_or_404(db: Session, doc_id: int, user: User) -> Document:
    d = db.get(Document, doc_id)
    if not d:
        raise HTTPException(404, "Document not found")
    _case_or_404(db, d.case_id, user)
    return d


def _flag_counts(db: Session, doc_ids: list[int]) -> dict[int, int]:
    if not doc_ids:
        return {}
    return dict(db.execute(select(DocScan.document_id, DocScan.flagged_chunks).where(DocScan.document_id.in_(doc_ids))).all())


def _doc_dict(d: Document) -> dict:
    return {"id": d.id, "case_id": d.case_id, "filename": d.filename, "doc_type": d.doc_type, "sha256": d.sha256,
            "size_bytes": d.size_bytes, "uploaded_by": d.uploaded_by, "uploaded_at": d.uploaded_at.isoformat() + "Z",
            "num_chunks": d.num_chunks,
            "last_verified_at": d.last_verified_at.isoformat() + "Z" if d.last_verified_at else None,
            "last_verify_ok": None if d.last_verify_ok is None else bool(d.last_verify_ok)}


# ------------------------------------------------------------------ health (public)
@app.get("/api/health")
def health(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    return {"status": "ok", "database": engine.url.get_backend_name(),
            "llm": {"enabled": config.llm_enabled() and not llm.auth_problem(), "provider": config.LLM_PROVIDER,
                    "model": llm.current_model() if config.llm_enabled() else None, "problem": llm.auth_problem()},
            "embedding_backend": embedding_backend_name(), "coverage_threshold": config.COVERAGE_THRESHOLD}


# ------------------------------------------------------------------ accounts
@app.post("/api/auth/register", status_code=201)
def register(body: auth.RegisterIn, db: Session = Depends(get_db)):
    if db.execute(select(User).where(User.email == body.email)).scalar_one_or_none():
        raise HTTPException(409, "An account with this email already exists. Please log in.")
    first_user = db.execute(select(func.count(User.id))).scalar_one() == 0
    user = User(first_name=body.first_name, last_name=body.last_name, email=body.email,
                password_hash=auth.hash_password(body.password), country=body.country, state=body.state, city=body.city)
    db.add(user)
    db.commit()
    claimed = auth.claim_orphan_cases(db, user) if first_user else 0
    log_event(db, display_name(user), "USER_REGISTERED", {"email": user.email, "user_id": user.id, "existing_cases_assigned": claimed})
    return {"message": "Account created. Please log in.", "email": user.email}


@app.post("/api/auth/login")
def login(body: auth.LoginIn, db: Session = Depends(get_db)):
    email = body.email.strip().lower()
    wait = auth.locked_for(email)
    if wait:
        raise HTTPException(429, f"Too many wrong passwords. This account is locked for {max(1, wait // 60)} more minute(s).")
    user = db.execute(select(User).where(User.email == email)).scalar_one_or_none()
    if not user or not auth.verify_password(body.password, user.password_hash):
        left = auth.record_fail(email)
        log_event(db, email, "LOGIN_FAILED", {"email": email, "reason": "unknown email" if not user else "wrong password"})
        extra = f" {left} attempt(s) left before a {auth.LOCK_MINUTES}-minute lock." if 0 < left <= 3 else ""
        raise HTTPException(401, "Incorrect email or password." + extra)
    auth.clear_fails(email)
    token, expires = auth.create_session(db, user)
    log_event(db, display_name(user), "LOGIN_SUCCESS", {"email": user.email, "user_id": user.id})
    return {"token": token, "expires_at": expires, "user": auth.user_dict(user)}


@app.post("/api/auth/logout")
def logout(user: User = Depends(current_user), token: str | None = Depends(current_token), db: Session = Depends(get_db)):
    if token:
        auth.revoke_session(db, token)
    log_event(db, display_name(user), "LOGOUT", {"email": user.email, "user_id": user.id})
    return {"ok": True}


@app.get("/api/auth/me")
def me(user: User = Depends(current_user)):
    return auth.user_dict(user)


# ------------------------------------------------------------------ cases
@app.get("/api/cases")
def list_cases(user: User = Depends(current_user), db: Session = Depends(get_db)):
    counts = dict(db.execute(select(Document.case_id, func.count(Document.id)).group_by(Document.case_id)).all())
    cases = db.execute(select(Case).where(Case.owner_id == user.id).order_by(Case.created_at.desc(), Case.id.desc())).scalars().all()
    return [{"id": c.id, "case_number": c.case_number, "title": c.title, "description": c.description,
             "created_by": c.created_by, "created_at": c.created_at.isoformat() + "Z", "document_count": counts.get(c.id, 0)}
            for c in cases]


@app.post("/api/cases", status_code=201)
def create_case(body: CaseIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if db.execute(select(Case).where(Case.case_number == body.case_number.strip())).scalar_one_or_none():
        raise HTTPException(409, "This case number is already in use. Please choose another.")
    case = Case(case_number=body.case_number.strip(), title=body.title.strip(), description=body.description.strip(),
                created_by=display_name(user), owner_id=user.id)
    db.add(case)
    db.flush()
    log_event(db, display_name(user), "CASE_CREATED", {"case_number": case.case_number, "title": case.title}, case.id)
    return {"id": case.id, "case_number": case.case_number, "title": case.title}


@app.put("/api/cases/{case_id}")
def update_case(case_id: int, body: CaseIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    case = _case_or_404(db, case_id, user)
    new_number = body.case_number.strip()
    if new_number != case.case_number and db.execute(select(Case).where(Case.case_number == new_number)).scalar_one_or_none():
        raise HTTPException(409, "This case number is already in use. Please choose another.")
    before = {"case_number": case.case_number, "title": case.title, "description": case.description}
    case.case_number, case.title, case.description = new_number, body.title.strip(), body.description.strip()
    after = {"case_number": case.case_number, "title": case.title, "description": case.description}
    changed = {k: {"from": before[k], "to": after[k]} for k in before if before[k] != after[k]}
    log_event(db, display_name(user), "CASE_UPDATED", {"case_number": case.case_number, "changes": changed}, case.id)
    return {"id": case.id, "case_number": case.case_number, "title": case.title, "description": case.description}


@app.delete("/api/cases/{case_id}")
def delete_case(case_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Deletes a case, its evidence files and search index. The audit log keeps a permanent record."""
    case = _case_or_404(db, case_id, user)
    docs = list(case.documents)
    record = {"case_number": case.case_number, "title": case.title, "documents_deleted": len(docs),
              "files": [{"filename": d.filename, "sha256": d.sha256} for d in docs]}
    delete_stored_files(docs, case.id)
    db.execute(delete(ChunkFlag).where(ChunkFlag.case_id == case_id))
    db.execute(delete(DocScan).where(DocScan.case_id == case_id))
    db.execute(delete(Contradiction).where(Contradiction.case_id == case_id))
    db.delete(case)
    log_event(db, display_name(user), "CASE_DELETED", record, case_id)
    invalidate(case_id)
    return {"deleted": True, "case_id": case_id, "documents_deleted": len(docs)}


@app.post("/api/demo/seed")
def seed_demo(user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Creates the fictional demo case for this user from sample_data/ (idempotent per user)."""
    actor = display_name(user)
    case = db.execute(select(Case).where(Case.owner_id == user.id, Case.case_number.like("CR-2026-0417%"))).scalars().first()
    if not case:
        number = "CR-2026-0417"
        if db.execute(select(Case).where(Case.case_number == number)).scalar_one_or_none():
            number = f"CR-2026-0417-U{user.id}"  # another user already has the demo case
        case = Case(case_number=number, title="Zentrova customer data leak & UPI fraud (FICTIONAL)",
                    description="Synthetic demo case: insider data export, call-centre fraud, money trail. All people, numbers and companies are fictional.",
                    created_by=actor, owner_id=user.id)
        db.add(case)
        db.flush()
        log_event(db, actor, "CASE_CREATED", {"case_number": number, "title": case.title, "demo": True}, case.id)
    results = []
    if not config.SAMPLE_DATA_DIR.exists():
        raise HTTPException(500, f"Sample data folder not found: {config.SAMPLE_DATA_DIR}")
    for p in sorted(config.SAMPLE_DATA_DIR.iterdir()):
        if p.is_file():
            try:
                results.append(ingest_file(db, case.id, p.name, p.read_bytes(), actor))
            except IngestError as exc:
                results.append({"filename": p.name, "status": "error", "message": str(exc)})
    if config.AUTO_CONTRADICTION_SCAN and any(r["status"] == "ingested" for r in results):
        contradictions.start_scan(case.id, actor)
    return {"case_id": case.id, "results": results}


# ------------------------------------------------------------------ evidence
@app.get("/api/cases/{case_id}/documents")
def list_documents(case_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    _case_or_404(db, case_id, user)
    docs = db.execute(select(Document).where(Document.case_id == case_id).order_by(Document.filename)).scalars().all()
    flags = _flag_counts(db, [d.id for d in docs])
    return [{**_doc_dict(d), "injection_flags": flags.get(d.id, 0)} for d in docs]


@app.post("/api/cases/{case_id}/documents")
async def upload_documents(case_id: int, files: list[UploadFile] = File(...), user: User = Depends(current_user),
                           db: Session = Depends(get_db)):
    _case_or_404(db, case_id, user)
    actor = display_name(user)
    results = []
    for f in files:
        data = await f.read()
        try:
            results.append(ingest_file(db, case_id, f.filename or "evidence", data, actor))
        except IngestError as exc:
            db.rollback()
            results.append({"filename": f.filename, "status": "error", "message": str(exc)})
    if config.AUTO_CONTRADICTION_SCAN and any(r["status"] == "ingested" for r in results):
        contradictions.start_scan(case_id, actor)  # runs in the background
    return {"results": results}


@app.get("/api/documents/{doc_id}")
def get_document(doc_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    d = _doc_or_404(db, doc_id, user)
    # every time an investigator opens a file it is recorded (access log, like chain of custody)
    log_event(db, display_name(user), "DOCUMENT_VIEWED", {"document_id": d.id, "filename": d.filename, "sha256": d.sha256}, d.case_id)
    chunks = db.execute(select(Chunk).where(Chunk.document_id == doc_id).order_by(Chunk.chunk_index)).scalars().all()
    flags = shield.flags_by_chunk(db, {c.id for c in chunks})
    return {**_doc_dict(d), "chunks": [{"id": c.id, "index": c.chunk_index, "locator": c.locator, "text": c.text,
                                        "injection": flags.get(c.id)} for c in chunks]}


@app.post("/api/documents/{doc_id}/verify")
def verify_one(doc_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    d = _doc_or_404(db, doc_id, user)
    return verify_document(db, d, display_name(user))


@app.post("/api/cases/{case_id}/verify-all")
def verify_all(case_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    _case_or_404(db, case_id, user)
    docs = db.execute(select(Document).where(Document.case_id == case_id).order_by(Document.filename)).scalars().all()
    results = [verify_document(db, d, display_name(user)) for d in docs]
    return {"ok": all(r["ok"] for r in results), "checked": len(results), "results": results}


# ------------------------------------------------------------------ question answering & analysis
@app.post("/api/cases/{case_id}/ask")
def ask(case_id: int, body: AskIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    _case_or_404(db, case_id, user)
    return answer_question(db, case_id, body.question, display_name(user))


@app.get("/api/cases/{case_id}/entities")
def entities(case_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    _case_or_404(db, case_id, user)
    return case_entities(db, case_id)


@app.get("/api/cases/{case_id}/timeline")
def timeline(case_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    _case_or_404(db, case_id, user)
    return case_timeline(db, case_id)


@app.get("/api/cases/{case_id}/contradictions")
def get_contradictions(case_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    _case_or_404(db, case_id, user)
    return {"status": contradictions.status(case_id), "items": contradictions.list_items(db, case_id)}


@app.post("/api/cases/{case_id}/contradictions/scan")
def scan_contradictions(case_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    _case_or_404(db, case_id, user)
    return contradictions.start_scan(case_id, display_name(user))


@app.get("/api/cases/{case_id}/graph")
def case_graph(case_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    _case_or_404(db, case_id, user)
    return insights.graph(db, case_id)


@app.get("/api/cases/{case_id}/suggestions")
def case_suggestions(case_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    _case_or_404(db, case_id, user)
    return insights.suggestions(db, case_id)


@app.get("/api/cases/{case_id}/overview")
def case_overview(case_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    _case_or_404(db, case_id, user)
    return insights.overview(db, case_id)


@app.get("/api/cases/{case_id}/report.pdf")
def case_report(case_id: int, mask: int = 0, user: User = Depends(current_user), db: Session = Depends(get_db)):
    _case_or_404(db, case_id, user)
    pdf, fname = build_report(db, case_id, display_name(user), masked=bool(mask))
    return Response(content=pdf, media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="{fname}"'})


def _my_monitor(status: dict, user: User, db: Session) -> dict:
    mine = set(db.execute(select(Case.id).where(Case.owner_id == user.id)).scalars().all())
    return {**status, "problems": [p for p in status["problems"] if p["type"] == "audit" or p["case_id"] in mine]}


@app.get("/api/monitor")
def monitor_status(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return _my_monitor(monitor.status(), user, db)


@app.post("/api/monitor/run")
def monitor_run(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return _my_monitor(monitor.run_once(), user, db)


# ------------------------------------------------------------------ public report verification (no login needed)
def _report_info(r: ReportRecord) -> dict:
    return {"code": r.code, "case_number": r.case_number, "case_title": r.case_title, "generated_by": r.generated_by,
            "generated_at": r.created_at.isoformat() + "Z", "sha256": r.sha256, "size_bytes": r.size_bytes, "masked": bool(r.masked)}


@app.get("/api/reports/verify")
def verify_report_code(code: str, db: Session = Depends(get_db)):
    r = db.execute(select(ReportRecord).where(ReportRecord.code == code.strip().upper())).scalar_one_or_none()
    if not r:
        raise HTTPException(404, "No report was issued with this verification code.")
    return {"found": True, "report": _report_info(r)}


@app.post("/api/reports/verify")
async def verify_report_file(file: UploadFile = File(...), code: str = Form(""), db: Session = Depends(get_db)):
    data = await file.read()
    if len(data) > 30 * 1024 * 1024:
        raise HTTPException(413, "File too large.")
    digest = hashlib.sha256(data).hexdigest()
    by_hash = db.execute(select(ReportRecord).where(ReportRecord.sha256 == digest)).scalars().first()
    by_code = db.execute(select(ReportRecord).where(ReportRecord.code == code.strip().upper())).scalar_one_or_none() if code.strip() else None
    if by_hash:
        verdict, message, rec = "genuine", "Genuine and unchanged: this exact file was issued by Saakshya.", by_hash
    elif by_code:
        verdict, message, rec = "modified", "A report with this code was issued, but this file is different from it: its SHA-256 does not match, so it was changed after it was issued.", by_code
    else:
        verdict, message, rec = "unknown", "This file was not issued by Saakshya, or it was changed after it was issued. Enter the verification code from its first page to check against the original.", None
    log_event(db, "public-verifier", "REPORT_VERIFIED", {"result": verdict, "file_sha256": digest, "code": rec.code if rec else code[:20]},
              rec.case_id if rec else None)
    return {"verdict": verdict, "message": message, "file_sha256": digest, "report": _report_info(rec) if rec else None}


# ------------------------------------------------------------------ audit
@app.get("/api/audit")
def audit(case_id: int, page: int = 1, page_size: int = 10, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Newest first, paginated (page 1 = latest 10 entries) for one of the user's cases."""
    _case_or_404(db, case_id, user)
    page_size = max(1, min(page_size, 100))
    total = db.execute(select(func.count(AuditLog.id)).where(AuditLog.case_id == case_id)).scalar_one()
    pages = max(1, (total + page_size - 1) // page_size)
    page = max(1, min(page, pages))
    rows = db.execute(select(AuditLog).where(AuditLog.case_id == case_id).order_by(AuditLog.id.desc())
                      .offset((page - 1) * page_size).limit(page_size)).scalars().all()
    items = []
    for e in rows:
        try:
            details = json.loads(e.details)
        except json.JSONDecodeError:
            details = {"raw": e.details}
        items.append({"id": e.id, "case_id": e.case_id, "actor": e.actor, "action": e.action, "details": details,
                      "created_at": e.created_at.isoformat() + "Z", "prev_hash": e.prev_hash, "entry_hash": e.entry_hash})
    total_all = db.execute(select(func.count(AuditLog.id))).scalar_one()
    return {"total": total, "total_all": total_all, "page": page, "pages": pages, "page_size": page_size, "items": items}


@app.get("/api/audit/verify")
def audit_verify(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return verify_chain(db)


# ------------------------------------------------------------------ serve built frontend (optional, after `npm run build`)
_DIST = config.PROJECT_DIR / "frontend" / "dist"
if _DIST.exists():
    app.mount("/assets", StaticFiles(directory=_DIST / "assets"), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def spa(full_path: str):
        if full_path.startswith("api/"):
            raise HTTPException(404)
        target = (_DIST / full_path).resolve()
        if full_path and target.is_file() and _DIST.resolve() in target.parents:
            return FileResponse(target)
        return FileResponse(_DIST / "index.html")

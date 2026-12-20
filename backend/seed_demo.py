"""Loads the fictional demo case (sample_data/case_CR-2026-0417) into the database.
Usage:  python seed_demo.py
The case is given to the first registered user; if nobody has registered yet, the first account
that registers receives it automatically. (You can also click "Load demo case" after logging in.)"""
from sqlalchemy import select

from app.audit import log_event
from app.config import SAMPLE_DATA_DIR, STORAGE_DIR
from app.database import SessionLocal, init_db
from app.models import Case, User
from app.services import IngestError, ingest_file

if __name__ == "__main__":
    STORAGE_DIR.mkdir(parents=True, exist_ok=True)
    init_db()
    db = SessionLocal()
    try:
        owner = db.execute(select(User).order_by(User.id)).scalars().first()
        case = db.execute(select(Case).where(Case.case_number == "CR-2026-0417")).scalar_one_or_none()
        if not case:
            case = Case(case_number="CR-2026-0417", title="Zentrova customer data leak & UPI fraud (FICTIONAL)",
                        description="Synthetic demo case: insider data export, call-centre fraud, money trail. All people, numbers and companies are fictional.",
                        created_by="seed-script", owner_id=owner.id if owner else None)
            db.add(case)
            db.flush()
            log_event(db, "seed-script", "CASE_CREATED", {"case_number": case.case_number, "title": case.title, "demo": True}, case.id)
        print(f"Demo case id: {case.id}  owner: {owner.email if owner else 'first account to register'}")
        for p in sorted(SAMPLE_DATA_DIR.iterdir()):
            if p.is_file():
                try:
                    r = ingest_file(db, case.id, p.name, p.read_bytes(), "seed-script")
                    print(f"  {r['status']:<10} {r['filename']}  {r.get('chunks', '')} {r.get('message', '')}")
                except IngestError as exc:
                    print(f"  error      {p.name}  {exc}")
    finally:
        db.close()

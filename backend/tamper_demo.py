"""Simulates an attacker editing a stored evidence file, so you can show tamper detection live.

  python tamper_demo.py list               -> shows stored documents and their ids
  python tamper_demo.py tamper <doc_id>    -> secretly changes the stored file (backup kept)
  python tamper_demo.py restore <doc_id>   -> puts the original file back

After 'tamper', click Verify in the Evidence tab: it will show TAMPERING DETECTED."""
import os
import shutil
import stat
import sys
from pathlib import Path

from sqlalchemy import select

from app.database import SessionLocal, init_db
from app.models import Document


def main():
    init_db()
    db = SessionLocal()
    if len(sys.argv) < 2 or sys.argv[1] == "list":
        for d in db.execute(select(Document).order_by(Document.case_id, Document.id)).scalars():
            print(f"doc_id={d.id:<4} case={d.case_id:<3} {d.filename}")
        return
    action, doc_id = sys.argv[1], int(sys.argv[2])
    d = db.get(Document, doc_id)
    if not d:
        print("No such document")
        return
    p = Path(d.storage_path)
    backup = p.with_suffix(p.suffix + ".orig")
    if action == "tamper":
        if not backup.exists():
            shutil.copy2(p, backup)
        os.chmod(p, stat.S_IWRITE | stat.S_IREAD)
        with open(p, "ab") as f:
            f.write(b"\nEdited line added after seizure.\n")
        os.chmod(p, stat.S_IREAD)
        print(f"Tampered with {d.filename}. Now press Verify in the Evidence tab.")
    elif action == "restore":
        if not backup.exists():
            print("No backup found - file was not tampered with by this script.")
            return
        os.chmod(p, stat.S_IWRITE | stat.S_IREAD)
        shutil.copy2(backup, p)
        os.chmod(p, stat.S_IREAD)
        os.chmod(backup, stat.S_IWRITE | stat.S_IREAD)
        backup.unlink()
        print(f"Restored original {d.filename}.")
    db.close()


if __name__ == "__main__":
    main()

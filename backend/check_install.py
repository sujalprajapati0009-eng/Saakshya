"""Checks that every Saakshya file is the latest version and all libraries are installed.
Usage (backend folder, venv active):  python check_install.py"""
import hashlib
import importlib.util
from pathlib import Path

VERSION = "1.6.2"
ROOT = Path(__file__).resolve().parent.parent  # the 'forensicquery' folder
EXPECTED = {
    "backend/app/__init__.py": "e3b0c44298fc1c14",
    "backend/app/audit.py": "7f8d622c3513a3cb",
    "backend/app/auth.py": "33cc2d25e1d91c94",
    "backend/app/config.py": "a07b7cee17dc0f16",
    "backend/app/contradictions.py": "0f8f665c2ba48888",
    "backend/app/database.py": "afee09d12aaf5555",
    "backend/app/extract.py": "48188b829818a180",
    "backend/app/insights.py": "709e4a78fbd95a5f",
    "backend/app/llm.py": "0e5ba923043e12d8",
    "backend/app/main.py": "0246e05263a09983",
    "backend/app/masking.py": "f8407ff5bc989a76",
    "backend/app/models.py": "bc16072695141187",
    "backend/app/monitor.py": "00efd4c3a3655161",
    "backend/app/parsers.py": "d9a6f319101575cd",
    "backend/app/qa.py": "565399318c17420c",
    "backend/app/report.py": "787bda8f7a58a244",
    "backend/app/retrieval.py": "7717bac5650eb560",
    "backend/app/services.py": "4633bd809107b70a",
    "backend/app/shield.py": "cf8dcffe78607883",
    "backend/check_llm.py": "37868df253330770",
    "backend/eval.py": "b99c0e81a89f8ccb",
    "backend/requirements.txt": "b76842dba5d99cfe",
    "backend/seed_demo.py": "296ed000582dcdff",
    "backend/tamper_demo.py": "9bd64bdbbe009a3a",
    "frontend/package.json": "a6f278cbe347e38e",
    "frontend/src/App.jsx": "0bf4c879d4ce53d0",
    "frontend/src/api.js": "0179ff5ad36ae6f0",
    "frontend/src/components/AskTab.jsx": "6853f256459818a6",
    "frontend/src/components/AuditTab.jsx": "1da7a535643c727d",
    "frontend/src/components/AuthPage.jsx": "05c0f25cab23fdfd",
    "frontend/src/components/ContradictionsTab.jsx": "278debfae769397e",
    "frontend/src/components/EntitiesTab.jsx": "20f9cf45d4bba6a5",
    "frontend/src/components/EvidenceTab.jsx": "ad14e1b0bf2254c9",
    "frontend/src/components/Footer.jsx": "5aa2baf35231ed7a",
    "frontend/src/components/GraphTab.jsx": "bf56dc98ad42b3be",
    "frontend/src/components/Highlight.jsx": "02f57b0cbf2750dd",
    "frontend/src/components/Icons.jsx": "836913d290e888d9",
    "frontend/src/components/IntegrityBanner.jsx": "5f7bc7a3cb6ad5db",
    "frontend/src/components/Modal.jsx": "806a25c2348ab85c",
    "frontend/src/components/OverviewTab.jsx": "3184f1a7cb39c59c",
    "frontend/src/components/Pager.jsx": "c83a47f685fb7607",
    "frontend/src/components/Profile.jsx": "0bba1e00c5462980",
    "frontend/src/components/Sidebar.jsx": "57c8283e2d0aa678",
    "frontend/src/components/TimelineTab.jsx": "58c9d94652dcbbc5",
    "frontend/src/components/VerifyPage.jsx": "f4ca7f9432354701",
    "frontend/src/components/VoiceButton.jsx": "d15a9d364bc3ff36",
    "frontend/src/main.jsx": "e0872e5d0d073dc8",
    "frontend/src/mask.js": "00d3d3e1feec9a31",
    "frontend/src/styles.css": "b18f5509b7d35936"
}
PY_PACKAGES = ["fastapi", "uvicorn", "sqlalchemy", "pymysql", "cryptography", "dotenv", "multipart", "rank_bm25",
               "sklearn", "numpy", "pypdf", "httpx", "reportlab"]


def digest(p: Path) -> str:
    return hashlib.sha256(p.read_bytes().replace(b"\r\n", b"\n")).hexdigest()[:16]


def main():
    print(f"\nSaakshya installation check (expected version {VERSION})\n")
    missing, outdated = [], []
    for rel, want in EXPECTED.items():
        p = ROOT / rel
        if not p.exists():
            missing.append(rel)
        elif digest(p) != want:
            outdated.append(rel)
    ok = len(EXPECTED) - len(missing) - len(outdated)
    print(f"  Files up to date: {ok} of {len(EXPECTED)}")
    for rel in missing:
        print(f"  [MISSING]   {rel}")
    for rel in outdated:
        print(f"  [OUTDATED]  {rel}   <- replace with the latest file")
    libs = [m for m in PY_PACKAGES if importlib.util.find_spec(m) is None]
    for m in libs:
        print(f"  [LIBRARY]   Python package '{m}' is not installed -> run: pip install -r requirements.txt")
    if not (ROOT / "frontend" / "node_modules" / "d3-force").exists():
        print("  [LIBRARY]   Frontend package 'd3-force' is missing -> run 'npm install' in the frontend folder")
    if not (ROOT / "backend" / ".env").exists():
        print("  [CONFIG]    backend/.env is missing -> copy .env.example .env and fill it in")
    if not (missing or outdated or libs):
        print("\n  All good. Restart uvicorn (Ctrl+C, then uvicorn app.main:app --reload --port 8000).\n")
    else:
        print("\n  Fix the lines above, then restart uvicorn.\n")


if __name__ == "__main__":
    main()

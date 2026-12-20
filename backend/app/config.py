"""Central configuration. Values come from backend/.env (copy .env.example to .env)."""
import os
from pathlib import Path
from urllib.parse import quote_plus

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_DIR = BACKEND_DIR.parent
load_dotenv(BACKEND_DIR / ".env")


def _env(name: str, default: str = "") -> str:
    # tolerate KEY="value" / KEY='value' and stray spaces in .env
    return os.getenv(name, default).strip().strip('"').strip("'").strip()


# ---------- Database ----------
MYSQL_HOST = _env("MYSQL_HOST", "localhost")
MYSQL_PORT = _env("MYSQL_PORT", "3306")
MYSQL_USER = _env("MYSQL_USER", "root")
MYSQL_PASSWORD = _env("MYSQL_PASSWORD", "")
MYSQL_DB = _env("MYSQL_DB", "forensicquery")

# DATABASE_URL overrides the MySQL settings (e.g. sqlite:///./test.db for quick tests)
DATABASE_URL = _env("DATABASE_URL") or (
    f"mysql+pymysql://{quote_plus(MYSQL_USER)}:{quote_plus(MYSQL_PASSWORD)}"
    f"@{MYSQL_HOST}:{MYSQL_PORT}/{MYSQL_DB}?charset=utf8mb4"
)

# ---------- Evidence storage ----------
STORAGE_DIR = Path(_env("STORAGE_DIR") or (BACKEND_DIR / "storage"))
SAMPLE_DATA_DIR = PROJECT_DIR / "sample_data" / "case_CR-2026-0417"
MAX_UPLOAD_MB = int(_env("MAX_UPLOAD_MB", "25"))

# ---------- LLM ----------
# LLM_PROVIDER: groq | ollama | openai_compatible | none
LLM_PROVIDER = _env("LLM_PROVIDER", "groq").lower()
_DEFAULTS = {
    "groq": ("https://api.groq.com/openai/v1", "openai/gpt-oss-120b"),
    "ollama": ("http://localhost:11434/v1", "llama3.1:8b"),
    "openai_compatible": ("", ""),
    "none": ("", ""),
}
_base, _model = _DEFAULTS.get(LLM_PROVIDER, ("", ""))
LLM_BASE_URL = (_env("LLM_BASE_URL") or _base).rstrip("/")
LLM_MODEL = _env("LLM_MODEL") or _model
LLM_API_KEY = (_env("LLM_API_KEY") or _env("GROQ_API_KEY")).strip('"').strip("'").strip()
LLM_TIMEOUT = float(_env("LLM_TIMEOUT", "60"))

# ---------- Retrieval ----------
# EMBEDDING_BACKEND: auto | sentence-transformers | tfidf
EMBEDDING_BACKEND = _env("EMBEDDING_BACKEND", "auto").lower()
EMBEDDING_MODEL = _env("EMBEDDING_MODEL", "sentence-transformers/all-MiniLM-L6-v2")
TOP_K = int(_env("TOP_K", "6"))
# Abstain when the best evidence chunk covers less than this share of the question's key terms
COVERAGE_THRESHOLD = float(_env("COVERAGE_THRESHOLD", "0.45"))

# Address of the web app, printed in report QR codes (the /verify page)
PUBLIC_APP_URL = (_env("PUBLIC_APP_URL") or "http://localhost:5173").rstrip("/")

# Automatic integrity monitor: re-hash all evidence + re-verify audit chain every N seconds (0 = off)
INTEGRITY_INTERVAL = int(_env("INTEGRITY_INTERVAL", "20"))
# Automatic contradiction scan after every upload (needs the AI model)
AUTO_CONTRADICTION_SCAN = _env("AUTO_CONTRADICTION_SCAN", "true").lower() in ("1", "true", "yes")

CORS_ORIGINS = [o.strip() for o in _env("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",") if o.strip()]


_PLACEHOLDERS = ("paste_your", "your_", "your-", "xxxx", "changeme", "<")


def api_key_looks_valid() -> bool:
    k = LLM_API_KEY.strip().strip('"').strip("'")
    return bool(k) and not any(k.lower().startswith(p) for p in _PLACEHOLDERS)


def llm_enabled() -> bool:
    if LLM_PROVIDER == "none" or not LLM_BASE_URL or not LLM_MODEL:
        return False
    if LLM_PROVIDER in ("groq", "openai_compatible") and not api_key_looks_valid():
        return False
    return True

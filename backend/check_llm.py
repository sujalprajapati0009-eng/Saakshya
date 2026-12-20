"""Checks the AI model setup in backend/.env and tells you exactly what is wrong.
Usage (in the backend folder, venv active):  python check_llm.py"""
import sys
from pathlib import Path

import httpx

ENV = Path(__file__).resolve().parent / ".env"


def say(ok, msg):
    print(("  [OK]   " if ok else "  [FIX]  ") + msg)


def main():
    print("\nForensicQuery - AI model check\n")
    if not ENV.exists():
        say(False, f"No .env file found at {ENV}. Run:  copy .env.example .env")
        return 1
    raw = {}
    for line in ENV.read_text(encoding="utf-8", errors="replace").splitlines():
        if "=" in line and not line.strip().startswith("#"):
            k, v = line.split("=", 1)
            raw[k.strip()] = v
    provider = raw.get("LLM_PROVIDER", "groq").strip().strip('"').strip("'").lower()
    say(True, f"LLM_PROVIDER = {provider}")
    if provider == "none":
        say(False, "LLM_PROVIDER is 'none', so AI answers are switched off. Change it to: LLM_PROVIDER=groq")
        return 1
    if provider != "groq":
        say(True, "Not using Groq; this checker only tests Groq keys.")
        return 0

    key_line = raw.get("GROQ_API_KEY", raw.get("LLM_API_KEY"))
    if key_line is None:
        say(False, "There is no GROQ_API_KEY line in .env. Add:  GROQ_API_KEY=gsk_...")
        return 1
    if key_line != key_line.strip():
        say(False, "The key has spaces around it. Remove spaces before/after the key.")
    key = key_line.strip()
    if key[:1] in "\"'":
        say(False, "The key is wrapped in quotes. Write it without quotes:  GROQ_API_KEY=gsk_...")
        key = key.strip("\"'")
    if not key or key.lower().startswith(("paste_", "your_")):
        say(False, "GROQ_API_KEY is still the placeholder. Create a key at https://console.groq.com/keys and paste it.")
        return 1
    if not key.startswith("gsk_"):
        say(False, f"Groq keys start with 'gsk_' but yours starts with '{key[:4]}'. Copy the key again from console.groq.com/keys.")
    if len(key) < 40:
        say(False, f"The key looks too short ({len(key)} characters). It was probably cut off while copying.")
    say(True, f"Key found: {key[:7]}...{key[-4:]} ({len(key)} characters)")

    print("\n  Contacting Groq...")
    try:
        r = httpx.get("https://api.groq.com/openai/v1/models", headers={"Authorization": f"Bearer {key}"}, timeout=20)
    except httpx.HTTPError as exc:
        say(False, f"Could not reach api.groq.com ({exc.__class__.__name__}). Check internet / VPN / firewall.")
        return 1
    if r.status_code == 401:
        say(False, "Groq says the key is INVALID. It was deleted, mistyped or copied incompletely. Create a new key and paste it again.")
        return 1
    if r.status_code != 200:
        say(False, f"Groq answered with HTTP {r.status_code}: {r.text[:200]}")
        return 1
    models = [m["id"] for m in r.json().get("data", [])]
    say(True, f"Key accepted by Groq. {len(models)} models available.")
    wanted = raw.get("LLM_MODEL", "").strip() or "openai/gpt-oss-120b"
    if wanted in models:
        say(True, f"Model '{wanted}' is available.")
    else:
        say(False, f"Model '{wanted}' is not available. The app will switch automatically, or set LLM_MODEL to one of: "
                   + ", ".join(m for m in models if "whisper" not in m)[:300])
    print("\n  Everything looks good. Restart the backend (Ctrl+C, then uvicorn ...) so it reads the key.\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())

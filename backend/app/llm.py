"""Minimal OpenAI-compatible chat client (works with Groq, Ollama, Gemini's OpenAI endpoint, etc.)."""
import logging
import re

import httpx

from . import config

log = logging.getLogger("forensicquery.llm")

_resolved_model: str | None = None
PREFERRED_FALLBACKS = ["openai/gpt-oss-120b", "llama-3.3-70b-versatile", "openai/gpt-oss-20b", "qwen/qwen3-32b", "llama-3.1-8b-instant"]


class LLMError(Exception):
    pass


class LLMAuthError(LLMError):
    """The provider rejected the API key (401/403). Not retried until the server restarts."""


_auth_failed: str | None = None


def auth_problem() -> str | None:
    return _auth_failed


def _headers():
    h = {"Content-Type": "application/json"}
    if config.LLM_API_KEY:
        h["Authorization"] = f"Bearer {config.LLM_API_KEY}"
    return h


def _pick_available_model(client: httpx.Client) -> str | None:
    """If the configured model was retired, pick another available chat model automatically."""
    try:
        r = client.get(f"{config.LLM_BASE_URL}/models", headers=_headers())
        r.raise_for_status()
        ids = [m.get("id", "") for m in r.json().get("data", [])]
    except Exception:
        return None
    for name in PREFERRED_FALLBACKS:
        if name in ids:
            return name
    chat = [i for i in ids if not any(x in i for x in ("whisper", "tts", "guard", "embed", "playai", "orpheus", "compound"))]
    return chat[0] if chat else None


def _is_reasoning(model: str) -> bool:
    m = model.lower()
    return "gpt-oss" in m or "qwen3" in m or "qwen/qwen3" in m or "deepseek-r1" in m


def _body(model: str, messages: list[dict], max_tokens: int, extras: bool) -> dict:
    body = {"model": model, "messages": messages, "temperature": 0, "max_tokens": max_tokens}
    if _is_reasoning(model):
        # reasoning models spend tokens "thinking" first: give them room so the answer is never cut off
        body["max_tokens"] = max_tokens + 2000
        if extras and "gpt-oss" in model.lower():
            body["reasoning_effort"] = "low"     # fast, enough for evidence Q&A
            body["include_reasoning"] = False    # only the final answer comes back
    return body


def _clean(text: str) -> str:
    text = re.sub(r"<think>.*?</think>", "", text or "", flags=re.S)  # qwen-style thinking blocks
    return text.replace("<|return|>", "").strip()


def chat(messages: list[dict], max_tokens: int = 600) -> str:
    global _resolved_model, _auth_failed
    if not config.llm_enabled():
        raise LLMError("LLM is not configured")
    if _auth_failed:
        raise LLMAuthError(_auth_failed)
    model = _resolved_model or config.LLM_MODEL
    extras = True
    with httpx.Client(timeout=config.LLM_TIMEOUT) as client:
        for attempt in range(4):
            try:
                r = client.post(f"{config.LLM_BASE_URL}/chat/completions", headers=_headers(),
                                json=_body(model, messages, max_tokens, extras))
            except httpx.HTTPError as exc:
                raise LLMError("Could not reach the AI model. Check your internet connection.") from exc
            low = r.text.lower()
            if r.status_code in (400, 404) and ("model" in low and ("not found" in low or "decommission" in low or "does not exist" in low)):
                alt = _pick_available_model(client)
                if alt and alt != model:
                    log.warning("Model %s unavailable, switching to %s", model, alt)
                    model = alt
                    continue
            if r.status_code == 400 and extras and ("reasoning" in low or "unsupported" in low or "property" in low):
                extras = False  # provider does not accept the reasoning options: retry without them
                continue
            if r.status_code in (401, 403):
                _auth_failed = ("The API key in backend/.env was rejected (invalid or deleted). "
                                "Put a valid key in GROQ_API_KEY and restart the backend.")
                log.error("LLM authentication failed: %s", r.text[:200])
                raise LLMAuthError(_auth_failed)
            if r.status_code == 429:
                raise LLMError("The AI model's rate limit was reached. Wait a minute and ask again.")
            if r.status_code >= 400:
                log.error("LLM error %s: %s", r.status_code, r.text[:300])
                raise LLMError(f"The AI model returned an error ({r.status_code}).")
            _resolved_model = model
            msg = r.json()["choices"][0]["message"]
            out = _clean(msg.get("content") or "")
            if not out:
                raise LLMError("The AI model returned an empty answer. Try asking again.")
            return out
    raise LLMError("LLM request failed")


def current_model() -> str:
    return _resolved_model or config.LLM_MODEL

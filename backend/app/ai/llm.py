"""Ollama client (local Gemma). Model name only from .env."""
import json, logging
import httpx
from ..config import settings

log = logging.getLogger("llm")
OPTS = {"num_ctx": 8192}


def keep_alive():
    v = settings.llm_keep_alive
    return int(v) if v.lstrip("-").isdigit() else v  # -1 = keep loaded forever


def chat(messages, tools=None, temperature=0.2, fmt=None, timeout=None) -> dict:
    body = {"model": settings.llm_model, "messages": messages, "stream": False, "think": False, "keep_alive": keep_alive(),
            "options": {**OPTS, "temperature": temperature}}
    if tools:
        body["tools"] = tools
    if fmt:
        body["format"] = fmt
    r = httpx.post(f"{settings.ollama_url}/api/chat", json=body, timeout=timeout or settings.llm_timeout)
    r.raise_for_status()
    return r.json()["message"]


def chat_json(messages, temperature=0.1, schema=None) -> dict:
    m = chat(messages, temperature=temperature, fmt=schema or "json")
    try:
        return json.loads(m.get("content") or "{}")
    except json.JSONDecodeError:
        log.warning("bad json from llm: %s", m.get("content", "")[:200])
        return {}


def stream(messages, temperature=0.2, timeout=None):
    """Yields text pieces as the model writes them."""
    body = {"model": settings.llm_model, "messages": messages, "stream": True, "think": False, "keep_alive": keep_alive(),
            "options": {**OPTS, "temperature": temperature}}
    with httpx.stream("POST", f"{settings.ollama_url}/api/chat", json=body, timeout=timeout or settings.llm_timeout) as r:
        r.raise_for_status()
        for line in r.iter_lines():
            if not line:
                continue
            d = json.loads(line)
            piece = d.get("message", {}).get("content")
            if piece:
                yield piece
            if d.get("done"):
                break


def available() -> bool:
    try:
        return httpx.get(f"{settings.ollama_url}/api/tags", timeout=3).status_code == 200
    except Exception:
        return False

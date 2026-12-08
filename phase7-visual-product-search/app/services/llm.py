"""Thin Ollama client (local Qwen). Uses structured JSON output so replies can be validated."""
import json
import re

import httpx

from app.config import settings


class OllamaError(Exception):
    pass


def chat_json(messages: list[dict], schema: dict, num_predict: int = 400) -> dict:
    payload = {
        "model": settings.ollama_model, "messages": messages, "stream": False, "format": schema,
        "think": False, "keep_alive": "30m",
        "options": {"temperature": 0.2, "num_ctx": 4096, "num_predict": num_predict},
    }
    try:
        r = httpx.post(f"{settings.ollama_url}/api/chat", json=payload, timeout=settings.ollama_timeout)
    except httpx.HTTPError as e:
        raise OllamaError(f"Cannot reach Ollama at {settings.ollama_url} ({e.__class__.__name__}). Is `ollama serve` running?") from e
    if r.status_code == 404:
        raise OllamaError(f"Model '{settings.ollama_model}' not found. Run: ollama pull {settings.ollama_model}")
    if r.status_code != 200:
        raise OllamaError(f"Ollama error {r.status_code}: {r.text[:200]}")
    content = (r.json().get("message") or {}).get("content", "")
    content = re.sub(r"^```(?:json)?|```$", "", content.strip(), flags=re.M).strip()
    try:
        return json.loads(content)
    except ValueError as e:
        raise OllamaError("Model returned invalid JSON") from e


def status() -> dict:
    try:
        r = httpx.get(f"{settings.ollama_url}/api/tags", timeout=5)
        names = [m.get("name", "") for m in r.json().get("models", [])]
    except Exception:
        return {"ollama": False, "model": settings.ollama_model, "model_ready": False,
                "hint": f"Start Ollama (`ollama serve`) and run: ollama pull {settings.ollama_model}"}
    ready = any(n == settings.ollama_model or n.split(":")[0] == settings.ollama_model for n in names) or any(n.startswith(settings.ollama_model) for n in names)
    return {"ollama": True, "model": settings.ollama_model, "model_ready": ready,
            "hint": "" if ready else f"Run: ollama pull {settings.ollama_model}"}

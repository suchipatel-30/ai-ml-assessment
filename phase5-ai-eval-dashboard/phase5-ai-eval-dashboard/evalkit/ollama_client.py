"""Thin, connection-pooled wrapper around the Ollama REST API."""
from __future__ import annotations

import re
import time
from dataclasses import dataclass

import requests

_THINK_RE = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)


@dataclass
class ChatResult:
    ok: bool
    text: str = ""
    error: str = ""
    latency_s: float = 0.0        # wall-clock time of the request we measured
    load_s: float = 0.0           # time Ollama spent loading the model (0 when already in memory)
    prompt_tokens: int = 0
    completion_tokens: int = 0
    tokens_per_s: float = 0.0
    attempts: int = 1


def normalize_tag(name: str) -> str:
    """'llama3.2' -> 'llama3.2:latest' so installed-model checks match Ollama's naming."""
    return name if ":" in name else f"{name}:latest"


class OllamaClient:
    def __init__(self, host: str = "http://localhost:11434", timeout_s: int = 300):
        self.host = host.rstrip("/")
        self.timeout_s = timeout_s
        self._session = requests.Session()

    # ---------- discovery ----------
    def list_models(self) -> list[str]:
        try:
            r = self._session.get(f"{self.host}/api/tags", timeout=3)
            r.raise_for_status()
            return sorted(m["name"] for m in r.json().get("models", []))
        except Exception:
            return []

    def is_up(self) -> bool:
        try:
            return self._session.get(f"{self.host}/api/tags", timeout=3).status_code == 200
        except Exception:
            return False

    def is_installed(self, model: str, installed: list[str] | None = None) -> bool:
        installed = installed if installed is not None else self.list_models()
        return normalize_tag(model) in {normalize_tag(m) for m in installed}

    # ---------- chat ----------
    def _chat_once(self, model, messages, temperature, seed, num_predict) -> ChatResult:
        payload = {
            "model": model,
            "messages": messages,
            "stream": False,
            "keep_alive": "10m",
            "options": {"temperature": temperature, "seed": seed, "num_predict": num_predict},
        }
        t0 = time.perf_counter()
        try:
            r = self._session.post(f"{self.host}/api/chat", json=payload, timeout=self.timeout_s)
        except requests.Timeout:
            return ChatResult(False, error=f"timeout after {self.timeout_s}s",
                              latency_s=time.perf_counter() - t0)
        except requests.RequestException as e:
            return ChatResult(False, error=f"connection error: {str(e)[:200]}",
                              latency_s=time.perf_counter() - t0)
        latency = time.perf_counter() - t0

        if r.status_code != 200:
            try:
                msg = r.json().get("error", r.text)
            except ValueError:
                msg = r.text
            return ChatResult(False, error=f"HTTP {r.status_code}: {str(msg)[:300]}", latency_s=latency)
        try:
            data = r.json()
        except ValueError:
            return ChatResult(False, error="invalid JSON from Ollama", latency_s=latency)
        if data.get("error"):
            return ChatResult(False, error=str(data["error"])[:300], latency_s=latency)

        text = _THINK_RE.sub("", (data.get("message") or {}).get("content") or "").strip()
        eval_count = int(data.get("eval_count") or 0)
        eval_ns = int(data.get("eval_duration") or 0)
        res = ChatResult(
            ok=bool(text),
            text=text,
            latency_s=latency,
            load_s=(data.get("load_duration") or 0) / 1e9,
            prompt_tokens=int(data.get("prompt_eval_count") or 0),
            completion_tokens=eval_count,
            tokens_per_s=(eval_count / (eval_ns / 1e9)) if eval_ns else 0.0,
        )
        if not text:
            res.error = "empty response (no final answer produced - try raising NUM_PREDICT)"
        return res

    def chat(self, model, messages, *, temperature=0.0, seed=42, num_predict=1024,
             max_retries=0) -> ChatResult:
        """Call the model; retry on failure. Returns the last result with `attempts` filled in."""
        res = ChatResult(False, error="not run")
        for attempt in range(1, max_retries + 2):
            res = self._chat_once(model, messages, temperature, seed, num_predict)
            res.attempts = attempt
            if res.ok:
                return res
            if attempt <= max_retries:
                time.sleep(0.5)
        return res

    # ---------- embeddings ----------
    def embed(self, model: str, texts: list[str]) -> list[list[float]]:
        r = self._session.post(
            f"{self.host}/api/embed",
            json={"model": model, "input": texts, "keep_alive": "10m"},
            timeout=self.timeout_s,
        )
        r.raise_for_status()
        embs = r.json().get("embeddings")
        if not embs or len(embs) != len(texts):
            raise RuntimeError("Ollama returned no/mismatched embeddings")
        return embs

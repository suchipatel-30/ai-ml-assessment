"""LOCAL open-source provider: Ollama (https://ollama.com) via its REST API."""
from __future__ import annotations

from typing import Any, Dict, Tuple

import httpx

from ..base import LLMProvider, register_provider
from ..errors import ProviderUnavailable, ProviderError
from ..types import LLMRequest, Usage
from ._http import raise_for_status


@register_provider("ollama")
class OllamaProvider(LLMProvider):
    def __init__(self, name, model, base_url="http://localhost:11434", timeout_s=300,
                 transport: httpx.BaseTransport | None = None, **kw):
        super().__init__(name, model, **kw)
        self.base_url = base_url.rstrip("/")
        self._client = httpx.Client(timeout=timeout_s, transport=transport)

    def _complete(self, request: LLMRequest) -> Tuple[str, Usage | None, Dict[str, Any]]:
        msgs = []
        if request.system:
            msgs.append({"role": "system", "content": request.system})
        msgs += [{"role": m.role, "content": m.content} for m in request.messages]
        payload = {
            "model": self.model,
            "messages": msgs,
            "stream": False,
            "options": {
                "temperature": request.temperature,
                "num_predict": request.max_tokens,
                "num_ctx": self.context_window,
            },
        }
        try:
            resp = self._client.post(f"{self.base_url}/api/chat", json=payload)
        except httpx.ConnectError as e:
            raise ProviderUnavailable(
                f"Cannot reach Ollama at {self.base_url}. Is `ollama serve` running? ({e})") from e
        except httpx.HTTPError as e:
            raise ProviderUnavailable(f"Network error: {e}") from e
        if resp.status_code == 404:
            raise ProviderError(f"Model '{self.model}' not found. Run: ollama pull {self.model}")
        raise_for_status(resp)
        data = resp.json()
        text = data.get("message", {}).get("content", "")
        if "prompt_eval_count" in data or "eval_count" in data:
            usage = Usage(data.get("prompt_eval_count", 0), data.get("eval_count", 0))
        else:
            usage = None
        return text, usage, data

    def close(self):
        self._client.close()

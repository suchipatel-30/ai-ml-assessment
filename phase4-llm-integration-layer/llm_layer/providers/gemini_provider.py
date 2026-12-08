"""HOSTED provider: Google Gemini API (free tier via Google AI Studio key).

Plain HTTPS via httpx (no SDK). Endpoint:
    POST {base_url}/v1beta/models/{model}:generateContent   (header: x-goog-api-key)

Free-tier keys are rate limited (about 15 requests/min at time of writing), so
`min_interval_s` spaces requests out client-side. Gemini "thinking" tokens are billed
as output and counted in `output_tokens`.
"""
from __future__ import annotations

import os
import time
from typing import Any, Dict, Tuple

import httpx

from ..base import LLMProvider, register_provider
from ..errors import AuthenticationError, ProviderError, ProviderUnavailable
from ..types import LLMRequest, Usage
from ._http import raise_for_status


@register_provider("gemini")
class GeminiProvider(LLMProvider):
    def __init__(self, name, model, api_key_env="GEMINI_API_KEY",
                 base_url="https://generativelanguage.googleapis.com", timeout_s=60,
                 min_interval_s=0.0, thinking_budget=None,
                 transport: httpx.BaseTransport | None = None, **kw):
        super().__init__(name, model, **kw)
        self.api_key_env = api_key_env
        self.base_url = base_url.rstrip("/")
        self.min_interval_s = float(min_interval_s)
        self.thinking_budget = thinking_budget
        self._last_call = 0.0
        self._client = httpx.Client(timeout=timeout_s, transport=transport)

    def _throttle(self) -> None:
        wait = self.min_interval_s - (time.monotonic() - self._last_call)
        if wait > 0:
            time.sleep(wait)
        self._last_call = time.monotonic()

    def _complete(self, request: LLMRequest) -> Tuple[str, Usage | None, Dict[str, Any]]:
        key = os.environ.get(self.api_key_env)
        if not key:
            raise AuthenticationError(
                f"Environment variable {self.api_key_env} is not set. "
                "Get a free key at https://aistudio.google.com/apikey")

        gen_cfg: Dict[str, Any] = {"temperature": request.temperature,
                                   "maxOutputTokens": request.max_tokens}
        if self.thinking_budget is not None:
            gen_cfg["thinkingConfig"] = {"thinkingBudget": int(self.thinking_budget)}
        payload: Dict[str, Any] = {
            "contents": [{"role": "model" if m.role == "assistant" else "user",
                          "parts": [{"text": m.content}]} for m in request.messages],
            "generationConfig": gen_cfg,
        }
        if request.system:
            payload["systemInstruction"] = {"parts": [{"text": request.system}]}

        self._throttle()
        try:
            resp = self._client.post(
                f"{self.base_url}/v1beta/models/{self.model}:generateContent",
                headers={"x-goog-api-key": key, "content-type": "application/json"},
                json=payload,
            )
        except httpx.HTTPError as e:
            raise ProviderUnavailable(f"Network error: {e}") from e

        if resp.status_code == 400 and "api key" in resp.text.lower():
            raise AuthenticationError(f"Gemini rejected the API key: {resp.text[:200]}")
        if resp.status_code == 404:
            raise ProviderError(
                f"Model '{self.model}' not found or not available to your project. "
                "Check available models in Google AI Studio and update config.yaml.")
        raise_for_status(resp)

        data = resp.json()
        cands = data.get("candidates") or []
        if not cands:
            reason = (data.get("promptFeedback") or {}).get("blockReason", "no candidates returned")
            raise ProviderError(f"Gemini returned no answer ({reason}).")
        parts = (cands[0].get("content") or {}).get("parts") or []
        text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
        if not text and cands[0].get("finishReason") == "MAX_TOKENS":
            raise ProviderError("Gemini hit max_tokens before producing text (thinking tokens use "
                                "the same budget). Raise max_tokens or set thinking_budget: 0.")

        u = data.get("usageMetadata")
        usage = None
        if u:
            usage = Usage(u.get("promptTokenCount", 0),
                          u.get("candidatesTokenCount", 0) + u.get("thoughtsTokenCount", 0))
        return text, usage, data

    def close(self):
        self._client.close()

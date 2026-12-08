"""LLMClient: the one object application code talks to.

    client = LLMClient.from_config()            # provider chosen by config/env
    resp = client.chat("Capital of France?")
    print(resp.text, resp.usage, resp.cost.total_usd)

Adds retries with exponential backoff and logs tokens / latency / cost per call.
"""
from __future__ import annotations

import time
from typing import List, Optional, Sequence, Union

from .base import LLMProvider
from .call_logger import CallLogger
from .config import load_config, resolve_active_name, resolve_log_path
from .errors import LLMError
from .factory import build_provider
from .types import LLMRequest, LLMResponse, Message

log_fmt = ("[{provider}/{model}] {status} in={input_tokens} out={output_tokens} "
           "latency={latency_ms:.0f}ms cost=${cost_usd:.6f}")


class LLMClient:
    def __init__(self, provider: LLMProvider, logger: Optional[CallLogger] = None,
                 max_retries: int = 3, backoff_seconds: float = 1.0, verbose: bool = False):
        self.provider = provider
        self.logger = logger
        self.max_retries = max_retries
        self.backoff = backoff_seconds
        self.verbose = verbose

    @classmethod
    def from_config(cls, config_path: Optional[str] = None, provider: Optional[str] = None,
                    verbose: bool = False, **provider_overrides) -> "LLMClient":
        cfg = load_config(config_path)
        prov = build_provider(resolve_active_name(cfg, provider), cfg, **provider_overrides)
        logger = CallLogger(resolve_log_path(cfg, config_path))
        c = cfg.get("client", {})
        return cls(prov, logger, c.get("max_retries", 3), c.get("backoff_seconds", 1.0), verbose)

    def chat(self, prompt: Union[str, Sequence[Message]], system: Optional[str] = None,
             max_tokens: int = 512, temperature: float = 0.0, tag: Optional[str] = None) -> LLMResponse:
        messages: List[Message] = [Message("user", prompt)] if isinstance(prompt, str) else list(prompt)
        req = LLMRequest(messages, system, max_tokens, temperature)

        attempt = 0
        while True:
            try:
                resp = self.provider.generate(req)
                self._log_ok(resp, attempt, tag)
                return resp
            except LLMError as e:
                if e.retryable and attempt < self.max_retries:
                    time.sleep(self.backoff * (2 ** attempt))
                    attempt += 1
                    continue
                self._log_error(e, attempt, tag)
                raise

    # ---- logging ----------------------------------------------------------
    def _emit(self, rec: dict) -> None:
        if self.logger:
            self.logger.log(rec)
        if self.verbose:
            print(log_fmt.format(**rec))

    def _log_ok(self, r: LLMResponse, retries: int, tag):
        self._emit(dict(call_id=r.call_id, provider=r.provider, model=r.model, status="ok",
                        input_tokens=r.usage.input_tokens, output_tokens=r.usage.output_tokens,
                        tokens_estimated=r.usage.estimated, latency_ms=r.latency_s * 1000,
                        cost_usd=r.cost.total_usd, retries=retries, tag=tag))

    def _log_error(self, e: Exception, retries: int, tag):
        self._emit(dict(call_id="", provider=self.provider.name, model=self.provider.model,
                        status=f"error:{type(e).__name__}", error=str(e)[:300],
                        input_tokens=0, output_tokens=0, latency_ms=0.0, cost_usd=0.0,
                        retries=retries, tag=tag))

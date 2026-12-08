"""Deterministic offline provider for tests and demos."""
from __future__ import annotations

import time
from typing import Any, Dict, Tuple

from ..base import LLMProvider, register_provider
from ..errors import LLMError
from ..tokens import estimate_prompt_tokens, estimate_tokens
from ..types import LLMRequest, Usage


@register_provider("mock")
class MockProvider(LLMProvider):
    def __init__(self, name, model="mock-1", latency_s=0.0, responses=None,
                 fail_times=0, fail_with: type = None, **kw):
        super().__init__(name, model, **kw)
        self.latency_s = latency_s
        self.responses = responses or {}   # substring-of-prompt -> reply
        self.fail_times = fail_times       # fail first N calls (to test retries)
        self.fail_with = fail_with
        self.calls = 0

    def _complete(self, request: LLMRequest) -> Tuple[str, Usage | None, Dict[str, Any]]:
        self.calls += 1
        if self.calls <= self.fail_times:
            from ..errors import ProviderUnavailable
            raise (self.fail_with or ProviderUnavailable)("simulated failure")
        if self.latency_s:
            time.sleep(self.latency_s)
        prompt = request.messages[-1].content
        reply = next((v for k, v in self.responses.items() if k.lower() in prompt.lower()),
                     f"[mock:{self.name}] {prompt[:60]}")
        usage = Usage(estimate_prompt_tokens(request.messages, request.system),
                      estimate_tokens(reply))
        return reply, usage, {"mock": True}

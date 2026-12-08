"""Abstract LLM provider interface (Template Method pattern).

To add a provider, subclass `LLMProvider`, implement `_complete`, and register it:

    @register_provider("myvendor")
    class MyProvider(LLMProvider): ...

Everything else (timing, token fallback, context guard, cost) is shared.
"""
from __future__ import annotations

import time
import uuid
from abc import ABC, abstractmethod
from typing import Any, Dict, Tuple, Type

from .pricing import Pricing, calculate_cost
from .tokens import check_context, estimate_prompt_tokens, estimate_tokens
from .types import LLMRequest, LLMResponse, Usage

_REGISTRY: Dict[str, Type["LLMProvider"]] = {}


def register_provider(type_name: str):
    def deco(cls):
        _REGISTRY[type_name] = cls
        cls.type_name = type_name
        return cls
    return deco


def get_provider_class(type_name: str) -> Type["LLMProvider"]:
    from . import providers  # noqa: F401  (ensures built-ins are registered)
    if type_name not in _REGISTRY:
        from .errors import ConfigError
        raise ConfigError(f"Unknown provider type '{type_name}'. Known: {sorted(_REGISTRY)}")
    return _REGISTRY[type_name]


class LLMProvider(ABC):
    type_name = "abstract"

    def __init__(self, name: str, model: str, context_window: int = 8192,
                 pricing: Pricing | None = None, **options: Any):
        self.name = name
        self.model = model
        self.context_window = context_window
        self.pricing = pricing or Pricing()
        self.options = options

    # ---- the only thing subclasses must implement -------------------------
    @abstractmethod
    def _complete(self, request: LLMRequest) -> Tuple[str, Usage | None, Dict[str, Any]]:
        """Call the backend. Return (text, usage-or-None, raw_payload).

        Raise subclasses of `LLMError` on failure.
        """

    # ---- shared behaviour -------------------------------------------------
    def generate(self, request: LLMRequest) -> LLMResponse:
        prompt_tokens = estimate_prompt_tokens(request.messages, request.system)
        check_context(prompt_tokens, request.max_tokens, self.context_window)

        start = time.perf_counter()
        text, usage, raw = self._complete(request)
        latency = time.perf_counter() - start

        if usage is None:  # provider didn't report usage -> estimate
            usage = Usage(prompt_tokens, estimate_tokens(text), estimated=True)

        return LLMResponse(
            text=text, provider=self.name, model=self.model, usage=usage,
            cost=calculate_cost(usage, self.pricing, latency),
            latency_s=latency, call_id=uuid.uuid4().hex[:12], raw=raw,
        )

    def close(self) -> None:  # optional cleanup hook
        pass

"""Plain data types shared by every provider."""
from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import Any, Dict, List, Optional


@dataclass
class Message:
    role: str  # "user" | "assistant"
    content: str


@dataclass
class LLMRequest:
    messages: List[Message]
    system: Optional[str] = None
    max_tokens: int = 512
    temperature: float = 0.0


@dataclass
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0
    estimated: bool = False  # True if provider did not report usage and we estimated

    @property
    def total_tokens(self) -> int:
        return self.input_tokens + self.output_tokens


@dataclass
class Cost:
    input_usd: float = 0.0
    output_usd: float = 0.0
    compute_usd: float = 0.0  # amortised hardware cost for local models

    @property
    def total_usd(self) -> float:
        return self.input_usd + self.output_usd + self.compute_usd


@dataclass
class LLMResponse:
    text: str
    provider: str
    model: str
    usage: Usage
    cost: Cost
    latency_s: float
    call_id: str = ""
    raw: Optional[Dict[str, Any]] = field(default=None, repr=False)

    def to_dict(self) -> dict:
        d = asdict(self)
        d.pop("raw", None)
        d["usage"]["total_tokens"] = self.usage.total_tokens
        d["cost"]["total_usd"] = self.cost.total_usd
        return d

"""Cost calculation.

cost = input_tokens/1e6 * input_price + output_tokens/1e6 * output_price
       (+ latency_hours * hardware_cost_per_hour  for local models)
"""
from __future__ import annotations

from dataclasses import dataclass

from .types import Cost, Usage


@dataclass(frozen=True)
class Pricing:
    input_per_mtok: float = 0.0
    output_per_mtok: float = 0.0
    hardware_cost_per_hour: float = 0.0

    @classmethod
    def from_dict(cls, d: dict | None) -> "Pricing":
        d = d or {}
        return cls(
            float(d.get("input_per_mtok", 0.0)),
            float(d.get("output_per_mtok", 0.0)),
            float(d.get("hardware_cost_per_hour", 0.0)),
        )


def calculate_cost(usage: Usage, pricing: Pricing, latency_s: float = 0.0) -> Cost:
    return Cost(
        input_usd=usage.input_tokens / 1_000_000 * pricing.input_per_mtok,
        output_usd=usage.output_tokens / 1_000_000 * pricing.output_per_mtok,
        compute_usd=(latency_s / 3600.0) * pricing.hardware_cost_per_hour,
    )

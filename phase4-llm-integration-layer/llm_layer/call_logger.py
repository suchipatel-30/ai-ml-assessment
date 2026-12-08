"""Structured per-call logging (JSON Lines) + aggregation."""
from __future__ import annotations

import json
import threading
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional


class CallLogger:
    def __init__(self, path: str = "logs/llm_calls.jsonl"):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()

    def log(self, record: Dict[str, Any]) -> None:
        record = {"timestamp": datetime.now(timezone.utc).isoformat(), **record}
        with self._lock, self.path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")

    def read(self) -> list[dict]:
        if not self.path.exists():
            return []
        return [json.loads(l) for l in self.path.read_text(encoding="utf-8").splitlines() if l.strip()]


def summarize(records: list[dict]) -> Dict[str, Dict[str, Any]]:
    """Aggregate by provider/model: calls, errors, tokens, avg latency, cost."""
    agg: Dict[str, Dict[str, Any]] = defaultdict(lambda: dict(
        calls=0, errors=0, input_tokens=0, output_tokens=0, total_latency_ms=0.0, cost_usd=0.0))
    for r in records:
        a = agg[f"{r.get('provider')}/{r.get('model')}"]
        a["calls"] += 1
        a["errors"] += r.get("status") != "ok"
        a["input_tokens"] += r.get("input_tokens", 0)
        a["output_tokens"] += r.get("output_tokens", 0)
        a["total_latency_ms"] += r.get("latency_ms", 0.0)
        a["cost_usd"] += r.get("cost_usd", 0.0)
    for a in agg.values():
        a["avg_latency_ms"] = a["total_latency_ms"] / a["calls"] if a["calls"] else 0.0
    return dict(agg)

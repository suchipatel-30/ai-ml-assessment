from __future__ import annotations

import re
from typing import Any

from fileengine.interfaces import Transformer
from fileengine.models import Dataset
from fileengine.registry import transformer_registry

_INT = re.compile(r"^[+-]?(0|[1-9]\d*)$")  # leading zeros stay strings (ids, zip codes)
_FLOAT = re.compile(r"^[+-]?(0|[1-9]\d*)\.\d+$")


def infer_value(value: Any) -> Any:
    if not isinstance(value, str):
        return value
    text = value.strip()
    lowered = text.lower()
    if lowered == "true":
        return True
    if lowered == "false":
        return False
    if _INT.match(text):
        return int(text)
    if _FLOAT.match(text):
        return float(text)
    return value


@transformer_registry.register()
class InferTypes(Transformer):
    """Convert strings to bool/int/float. Only runs for readers that yield untyped values (CSV)."""

    name = "infer_types"

    def supports(self, dataset: Dataset) -> bool:
        return dataset.needs_type_inference

    def apply(self, dataset: Dataset) -> Dataset:
        records = [
            {k: infer_value(v) for k, v in record.items()} for record in dataset.records
        ]
        return dataset.with_records(records)

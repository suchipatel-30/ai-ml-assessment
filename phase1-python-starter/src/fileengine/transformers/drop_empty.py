from __future__ import annotations

from typing import Any

from fileengine.interfaces import Transformer
from fileengine.models import Dataset
from fileengine.registry import transformer_registry


def _is_empty(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, str):
        return not value.strip()
    if isinstance(value, (list, dict, tuple, set)):
        return len(value) == 0
    return False


@transformer_registry.register()
class DropEmptyRecords(Transformer):
    name = "drop_empty_records"

    def apply(self, dataset: Dataset) -> Dataset:
        kept = [r for r in dataset.records if not all(_is_empty(v) for v in r.values())]
        dropped = len(dataset.records) - len(kept)
        warnings = (f"dropped {dropped} empty record(s)",) if dropped else ()
        return dataset.with_records(kept, warnings=warnings)

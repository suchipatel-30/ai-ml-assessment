from __future__ import annotations

from fileengine.interfaces import Transformer
from fileengine.models import Dataset
from fileengine.registry import transformer_registry


@transformer_registry.register()
class StripWhitespace(Transformer):
    name = "strip_whitespace"

    def apply(self, dataset: Dataset) -> Dataset:
        records = [
            {k: v.strip() if isinstance(v, str) else v for k, v in record.items()}
            for record in dataset.records
        ]
        return dataset.with_records(records)

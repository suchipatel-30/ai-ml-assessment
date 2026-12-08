from __future__ import annotations

import re
from typing import Any

from fileengine.interfaces import Transformer
from fileengine.models import Dataset
from fileengine.registry import transformer_registry

_CAMEL_1 = re.compile(r"(.)([A-Z][a-z]+)")
_CAMEL_2 = re.compile(r"([a-z0-9])([A-Z])")
_NON_ALNUM = re.compile(r"[^0-9a-zA-Z]+")


def to_snake_case(key: object) -> str:
    """'First Name' / 'firstName' / 'First-Name' -> 'first_name'."""
    text = _CAMEL_1.sub(r"\1_\2", str(key).strip())
    text = _CAMEL_2.sub(r"\1_\2", text)
    return _NON_ALNUM.sub("_", text).strip("_").lower() or "field"


@transformer_registry.register()
class NormalizeKeys(Transformer):
    name = "normalize_keys"

    def apply(self, dataset: Dataset) -> Dataset:
        records: list[dict[str, Any]] = []
        for record in dataset.records:
            fresh: dict[str, Any] = {}
            for key, value in record.items():
                new_key = base = to_snake_case(key)
                counter = 2
                while new_key in fresh:  # avoid silently overwriting colliding keys
                    new_key = f"{base}_{counter}"
                    counter += 1
                fresh[new_key] = value
            records.append(fresh)
        return dataset.with_records(records)

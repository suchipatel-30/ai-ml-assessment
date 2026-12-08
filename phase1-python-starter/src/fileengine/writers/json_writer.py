from __future__ import annotations

import json
from typing import TextIO

from fileengine.interfaces import Writer
from fileengine.models import Dataset
from fileengine.registry import writer_registry


@writer_registry.register()
class JsonWriter(Writer):
    """The standard output: a JSON envelope with metadata + records."""

    format_name = "json"
    extension = ".json"

    def write_to(self, dataset: Dataset, fh: TextIO) -> None:
        json.dump(dataset.to_envelope(), fh, indent=2, ensure_ascii=False, default=str)
        fh.write("\n")

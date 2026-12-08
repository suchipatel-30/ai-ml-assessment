from __future__ import annotations

from pathlib import Path
from typing import Any

from fileengine.core.exceptions import ReadError
from fileengine.interfaces import Reader
from fileengine.registry import reader_registry


@reader_registry.register()
class TxtReader(Reader):
    """One record per non-blank line: ``{"line_number": n, "text": "..."}``."""

    extensions = (".txt",)

    def read(self, path: Path) -> list[dict[str, Any]]:
        records: list[dict[str, Any]] = []
        try:
            with path.open("r", encoding=self.open_encoding) as fh:
                for number, line in enumerate(fh, start=1):
                    text = line.rstrip("\r\n")
                    if text.strip():
                        records.append({"line_number": number, "text": text})
        except UnicodeDecodeError as exc:
            raise ReadError(
                f"{path.name} is not valid {self.encoding}",
                context={"file": str(path)},
                cause=exc,
            ) from exc
        return records

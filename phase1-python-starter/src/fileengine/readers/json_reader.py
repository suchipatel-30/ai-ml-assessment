from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from fileengine.core.exceptions import ParseError, ReadError
from fileengine.interfaces import Reader
from fileengine.registry import reader_registry


@reader_registry.register()
class JsonReader(Reader):
    """Accepts a list of objects, a single object, or a list of scalars."""

    extensions = (".json",)

    def read(self, path: Path) -> list[dict[str, Any]]:
        try:
            with path.open("r", encoding=self.open_encoding) as fh:
                data = json.load(fh)
        except json.JSONDecodeError as exc:
            raise ParseError(
                f"Invalid JSON in {path.name}: {exc.msg} (line {exc.lineno}, column {exc.colno})",
                context={"file": str(path)},
                cause=exc,
            ) from exc
        except UnicodeDecodeError as exc:
            raise ReadError(
                f"{path.name} is not valid {self.encoding}",
                context={"file": str(path)},
                cause=exc,
            ) from exc

        items = data if isinstance(data, list) else [data]
        return [item if isinstance(item, dict) else {"value": item} for item in items]

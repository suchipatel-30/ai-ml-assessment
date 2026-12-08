from __future__ import annotations

import csv
from pathlib import Path
from typing import Any

from fileengine.core.exceptions import ParseError, ReadError
from fileengine.interfaces import Reader
from fileengine.registry import reader_registry


@reader_registry.register()
class CsvReader(Reader):
    extensions = (".csv",)
    produces_untyped_values = True
    delimiter = ","

    def read(self, path: Path) -> list[dict[str, Any]]:
        try:
            with path.open("r", encoding=self.open_encoding, newline="") as fh:
                reader = csv.DictReader(fh, delimiter=self.delimiter, restkey="_extra")
                return [dict(row) for row in reader]
        except csv.Error as exc:
            raise ParseError(
                f"Invalid CSV in {path.name}: {exc}",
                context={"file": str(path)},
                cause=exc,
            ) from exc
        except UnicodeDecodeError as exc:
            raise ReadError(
                f"{path.name} is not valid {self.encoding}",
                context={"file": str(path)},
                cause=exc,
            ) from exc

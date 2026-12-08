"""Extension points (the abstractions the engine depends on)."""

from __future__ import annotations

import os
import tempfile
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any, ClassVar, TextIO, cast

from fileengine.core.exceptions import FileEngineError, WriteError
from fileengine.models import Dataset


class Reader(ABC):
    """Turns one file type into a list of records (dicts)."""

    extensions: ClassVar[tuple[str, ...]] = ()
    # True when every value comes back as a string (e.g. CSV) and may benefit
    # from the ``infer_types`` transformer.
    produces_untyped_values: ClassVar[bool] = False

    def __init__(self, encoding: str = "utf-8") -> None:
        self.encoding = encoding

    @property
    def open_encoding(self) -> str:
        """Tolerate a UTF-8 BOM (common in files exported from Excel)."""
        return (
            "utf-8-sig"
            if self.encoding.lower().replace("_", "-") == "utf-8"
            else self.encoding
        )

    @abstractmethod
    def read(self, path: Path) -> list[dict[str, Any]]: ...


class Transformer(ABC):
    """One step of the transformation pipeline."""

    name: ClassVar[str]

    def supports(self, dataset: Dataset) -> bool:
        """Return False to be skipped for a given dataset."""
        return True

    @abstractmethod
    def apply(self, dataset: Dataset) -> Dataset: ...


class Writer(ABC):
    """Exports a dataset. Subclasses only implement :meth:`write_to`;
    the atomic temp-file-then-rename logic lives here (template method)."""

    format_name: ClassVar[str]
    extension: ClassVar[str]

    @abstractmethod
    def write_to(self, dataset: Dataset, fh: TextIO) -> None: ...

    def export(self, dataset: Dataset, destination: Path) -> Path:
        destination.parent.mkdir(parents=True, exist_ok=True)
        tmp_name: str | None = None
        try:
            with tempfile.NamedTemporaryFile(
                "w",
                encoding="utf-8",
                newline="",
                dir=destination.parent,
                suffix=".tmp",
                delete=False,
            ) as fh:
                tmp_name = fh.name
                self.write_to(dataset, cast(TextIO, fh))
            os.replace(tmp_name, destination)
        except Exception as exc:
            if tmp_name:
                Path(tmp_name).unlink(missing_ok=True)
            if isinstance(exc, FileEngineError):
                raise
            raise WriteError(
                f"Could not write {self.format_name} output to {destination}: {exc}",
                context={"destination": str(destination)},
                cause=exc,
            ) from exc
        return destination

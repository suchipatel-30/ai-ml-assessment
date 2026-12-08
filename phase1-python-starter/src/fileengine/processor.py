"""The Universal File Processing Engine.

``FileProcessor`` knows nothing about CSV, JSON or TXT. It only talks to the
abstractions in ``interfaces.py`` and looks implementations up in registries
that are *injected* through the constructor (dependency injection).
"""

from __future__ import annotations

import logging
import time
from collections.abc import Sequence
from pathlib import Path

from fileengine.config.settings import BaseAppSettings
from fileengine.core.exceptions import (
    FileEngineError,
    FileTooLargeError,
    InputFileError,
    ReadError,
    TransformError,
)
from fileengine.interfaces import Reader, Transformer, Writer
from fileengine.models import Dataset, ProcessingResult, SourceInfo
from fileengine.registry import Registry


class FileProcessor:
    def __init__(
        self,
        *,
        readers: Registry[Reader],
        writers: Registry[Writer],
        transformers: Sequence[Transformer],
        settings: BaseAppSettings,
        logger: logging.Logger | None = None,
    ) -> None:
        self._readers = readers
        self._writers = writers
        self._transformers = list(transformers)
        self._settings = settings
        self._log = logger or logging.getLogger(__name__)

    # -- stages -----------------------------------------------------------
    def load(self, input_path: Path | str) -> Dataset:
        path = Path(input_path)
        if not path.is_file():
            raise InputFileError(
                f"Input file not found: {path}", context={"file": str(path)}
            )

        size = path.stat().st_size
        limit = self._settings.max_file_size_mb * 1024 * 1024
        if size > limit:
            raise FileTooLargeError(
                f"{path.name} is {size} bytes; limit is {self._settings.max_file_size_mb} MB",
                context={"file": str(path), "size_bytes": size, "limit_bytes": limit},
            )

        extension = path.suffix.lower()
        reader = self._readers.get(extension)(encoding=self._settings.default_encoding)
        try:
            records = reader.read(path)
        except FileEngineError:
            raise
        except OSError as exc:
            raise ReadError(
                f"Cannot read {path.name}: {exc}",
                context={"file": str(path)},
                cause=exc,
            ) from exc
        except Exception as exc:  # a buggy plugin must not crash the engine opaquely
            raise ReadError(
                f"Unexpected error while reading {path.name}: {exc}",
                context={"file": str(path)},
                cause=exc,
            ) from exc

        return Dataset(
            source=SourceInfo(path=path, file_type=extension, size_bytes=size),
            records=records,
            needs_type_inference=reader.produces_untyped_values,
        )

    def transform(self, dataset: Dataset) -> Dataset:
        for step in self._transformers:
            if not step.supports(dataset):
                continue
            try:
                dataset = step.apply(dataset)
            except FileEngineError:
                raise
            except Exception as exc:
                raise TransformError(
                    f"Transformer '{step.name}' failed: {exc}",
                    context={"transformer": step.name},
                    cause=exc,
                ) from exc
        return dataset

    # -- public API -------------------------------------------------------
    def process(
        self,
        input_path: Path | str,
        *,
        output_format: str | None = None,
        output_path: Path | str | None = None,
    ) -> ProcessingResult:
        started = time.perf_counter()
        path = Path(input_path)
        fmt = (output_format or self._settings.default_output_format).lower()
        writer = self._writers.get(fmt)()  # fail early on a bad output format

        self._log.info(
            "processing started", extra={"input_file": str(path), "output_format": fmt}
        )
        dataset = self.transform(self.load(path))

        destination = (
            Path(output_path)
            if output_path
            else self._settings.output_dir / f"{path.stem}.processed{writer.extension}"
        )
        writer.export(dataset, destination)

        result = ProcessingResult(
            input_path=path,
            output_path=destination,
            input_type=dataset.source.file_type,
            output_format=fmt,
            record_count=len(dataset.records),
            duration_ms=round((time.perf_counter() - started) * 1000, 2),
            warnings=dataset.warnings,
        )
        self._log.info(
            "processing finished",
            extra={
                "input_file": str(path),
                "output_file": str(destination),
                "record_count": result.record_count,
                "duration_ms": result.duration_ms,
            },
        )
        return result

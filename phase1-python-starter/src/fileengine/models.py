"""Data models passed between pipeline stages."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

SCHEMA_VERSION = "1.0"


class SourceInfo(BaseModel):
    path: Path
    file_type: str
    size_bytes: int

    @property
    def name(self) -> str:
        return self.path.name


class Dataset(BaseModel):
    """Format-neutral representation: every reader produces one, every writer consumes one."""

    source: SourceInfo
    records: list[dict[str, Any]] = Field(default_factory=list)
    needs_type_inference: bool = False
    warnings: list[str] = Field(default_factory=list)

    def with_records(
        self, records: list[dict[str, Any]], *, warnings: tuple[str, ...] = ()
    ) -> Dataset:
        """Return a copy with new records (datasets are treated as immutable)."""
        return self.model_copy(
            update={"records": records, "warnings": [*self.warnings, *warnings]}
        )

    def to_envelope(self) -> dict[str, Any]:
        """The *standard output* shape shared by all exports."""
        return {
            "schema_version": SCHEMA_VERSION,
            "source": {
                "name": self.source.name,
                "type": self.source.file_type,
                "size_bytes": self.source.size_bytes,
            },
            "processed_at": datetime.now(timezone.utc).isoformat(),
            "record_count": len(self.records),
            "warnings": list(self.warnings),
            "records": self.records,
        }


class ProcessingResult(BaseModel):
    input_path: Path
    output_path: Path
    input_type: str
    output_format: str
    record_count: int
    duration_ms: float
    warnings: list[str] = Field(default_factory=list)

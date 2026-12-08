"""Exception hierarchy.

Every error raised on purpose by this project derives from
:class:`FileEngineError`, so callers can catch one type at the boundary
(CLI, API, worker) and still inspect a stable ``code`` and ``context``.
"""

from __future__ import annotations

from typing import Any


class FileEngineError(Exception):
    """Base class for all project errors."""

    default_code = "FILEENGINE_ERROR"

    def __init__(
        self,
        message: str,
        *,
        code: str | None = None,
        context: dict[str, Any] | None = None,
        cause: BaseException | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.code = code or self.default_code
        self.context: dict[str, Any] = context or {}
        if cause is not None:
            self.__cause__ = cause

    def to_dict(self) -> dict[str, Any]:
        """Machine-readable form (handy for JSON logs and API responses)."""
        return {"code": self.code, "message": self.message, "context": self.context}


class ConfigurationError(FileEngineError):
    default_code = "CONFIG_ERROR"


class RegistryError(FileEngineError):
    default_code = "REGISTRY_ERROR"


class PluginLoadError(FileEngineError):
    default_code = "PLUGIN_LOAD_ERROR"


class FileProcessingError(FileEngineError):
    """Anything that goes wrong while processing a file."""

    default_code = "PROCESSING_ERROR"


class InputFileError(FileProcessingError):
    default_code = "INPUT_FILE_ERROR"


class FileTooLargeError(FileProcessingError):
    default_code = "FILE_TOO_LARGE"


class UnsupportedFormatError(FileProcessingError):
    default_code = "UNSUPPORTED_FORMAT"


class ReadError(FileProcessingError):
    default_code = "READ_ERROR"


class ParseError(ReadError):
    default_code = "PARSE_ERROR"


class TransformError(FileProcessingError):
    default_code = "TRANSFORM_ERROR"


class WriteError(FileProcessingError):
    default_code = "WRITE_ERROR"

"""Pydantic configuration for dev / staging / prod.

How it works
------------
1. ``FILEENGINE_ENV`` (dev | staging | prod, default dev) picks the settings class.
2. Each class carries safe defaults for its environment.
3. Environment variables (``FILEENGINE_*``) override the defaults.
4. Everything is validated at start-up, so bad config fails fast.
"""

from __future__ import annotations

import os
from enum import Enum
from functools import lru_cache
from pathlib import Path
from typing import ClassVar, Literal

from pydantic import Field, ValidationError, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from fileengine.core.exceptions import ConfigurationError

LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]


class Environment(str, Enum):
    DEV = "dev"
    STAGING = "staging"
    PROD = "prod"


class BaseAppSettings(BaseSettings):
    """Settings shared by every environment."""

    model_config = SettingsConfigDict(
        env_prefix="FILEENGINE_",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    ENVIRONMENT: ClassVar[Environment]

    app_name: str = "fileengine"
    debug: bool = False
    log_level: LogLevel = "INFO"
    log_format: Literal["console", "json"] = "console"
    log_file: Path | None = None

    output_dir: Path = Path("output")
    default_output_format: str = "json"
    default_encoding: str = "utf-8"
    max_file_size_mb: int = Field(default=50, gt=0, le=10_240)

    # Ordered names of transformers (see fileengine/transformers/).
    transform_steps: list[str] = Field(
        default_factory=lambda: [
            "strip_whitespace",
            "normalize_keys",
            "infer_types",
            "drop_empty_records",
        ]
    )

    @property
    def environment(self) -> Environment:
        return self.ENVIRONMENT

    @model_validator(mode="after")
    def _guard_production(self) -> BaseAppSettings:
        if self.ENVIRONMENT is Environment.PROD:
            if self.debug:
                raise ValueError("debug must be False in prod")
            if self.log_level == "DEBUG":
                raise ValueError("log_level DEBUG is not allowed in prod")
        return self


class DevSettings(BaseAppSettings):
    ENVIRONMENT: ClassVar[Environment] = Environment.DEV
    debug: bool = True
    log_level: LogLevel = "DEBUG"
    log_format: Literal["console", "json"] = "console"


class StagingSettings(BaseAppSettings):
    ENVIRONMENT: ClassVar[Environment] = Environment.STAGING
    log_level: LogLevel = "INFO"
    log_format: Literal["console", "json"] = "json"
    log_file: Path | None = Path("logs/fileengine-staging.log")
    max_file_size_mb: int = Field(default=200, gt=0, le=10_240)


class ProdSettings(BaseAppSettings):
    ENVIRONMENT: ClassVar[Environment] = Environment.PROD
    log_level: LogLevel = "INFO"
    log_format: Literal["console", "json"] = "json"
    log_file: Path | None = Path("logs/fileengine.log")
    max_file_size_mb: int = Field(default=500, gt=0, le=10_240)


_SETTINGS_BY_ENV: dict[str, type[BaseAppSettings]] = {
    "dev": DevSettings,
    "staging": StagingSettings,
    "prod": ProdSettings,
}
_ALIASES = {"development": "dev", "stage": "staging", "production": "prod"}


@lru_cache
def get_settings(env: str | None = None) -> BaseAppSettings:
    """Return validated settings for ``env`` (default: ``$FILEENGINE_ENV`` or dev).

    Cached per ``env`` argument; call ``get_settings.cache_clear()`` after
    changing environment variables at runtime (mostly useful in tests).
    """
    name = (env or os.environ.get("FILEENGINE_ENV") or "dev").strip().lower()
    name = _ALIASES.get(name, name)
    settings_cls = _SETTINGS_BY_ENV.get(name)
    if settings_cls is None:
        raise ConfigurationError(
            f"Unknown environment '{name}'",
            context={"allowed": sorted(_SETTINGS_BY_ENV)},
        )
    try:
        return settings_cls()
    except ValidationError as exc:
        raise ConfigurationError(
            f"Invalid configuration for '{name}': {exc}",
            context={"errors": exc.errors(include_url=False, include_context=False)},
            cause=exc,
        ) from exc

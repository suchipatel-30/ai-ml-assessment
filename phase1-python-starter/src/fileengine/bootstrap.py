"""Composition root: the only place where concrete pieces are wired together."""

from __future__ import annotations

from fileengine.config.settings import BaseAppSettings, get_settings
from fileengine.plugins import BUILTIN_PACKAGES, discover_plugins
from fileengine.processor import FileProcessor
from fileengine.registry import reader_registry, transformer_registry, writer_registry


def build_processor(settings: BaseAppSettings | None = None) -> FileProcessor:
    settings = settings or get_settings()
    discover_plugins(BUILTIN_PACKAGES)
    transformers = [
        transformer_registry.get(name)() for name in settings.transform_steps
    ]
    return FileProcessor(
        readers=reader_registry,
        writers=writer_registry,
        transformers=transformers,
        settings=settings,
    )

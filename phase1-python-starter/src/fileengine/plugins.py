"""Auto-discovery: import every module in a package so its decorators run."""

from __future__ import annotations

import importlib
import pkgutil
from collections.abc import Iterable

from fileengine.core.exceptions import PluginLoadError
from fileengine.core.logging_setup import get_logger

log = get_logger(__name__)

BUILTIN_PACKAGES = (
    "fileengine.readers",
    "fileengine.writers",
    "fileengine.transformers",
)


def discover_plugins(packages: Iterable[str]) -> list[str]:
    """Import ``packages`` and all their submodules. Returns imported module names."""
    imported: list[str] = []
    for package_name in packages:
        try:
            package = importlib.import_module(package_name)
            imported.append(package_name)
            for info in pkgutil.iter_modules(getattr(package, "__path__", [])):
                module_name = f"{package_name}.{info.name}"
                importlib.import_module(module_name)
                imported.append(module_name)
        except Exception as exc:
            raise PluginLoadError(
                f"Failed to load plugin package '{package_name}': {exc}",
                context={"package": package_name},
                cause=exc,
            ) from exc
    log.debug("plugins loaded", extra={"modules": imported})
    return imported

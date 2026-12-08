"""Config loading. Provider switching happens here and nowhere else."""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Dict, Optional

import yaml

from .errors import ConfigError

DEFAULT_CONFIG = "config.yaml"


def _load_dotenv(path: Path) -> None:
    """Tiny .env reader (no extra dependency). Existing env vars win."""
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def load_config(path: Optional[str] = None) -> Dict[str, Any]:
    p = Path(path or os.environ.get("LLM_CONFIG", DEFAULT_CONFIG))
    if not p.exists():
        raise ConfigError(f"Config file not found: {p}")
    _load_dotenv(p.parent / ".env")
    cfg = yaml.safe_load(p.read_text()) or {}
    if "providers" not in cfg:
        raise ConfigError("Config must define a `providers` section.")
    return cfg


def resolve_active_name(cfg: Dict[str, Any], override: Optional[str] = None) -> str:
    """Priority: explicit arg > LLM_PROVIDER env var > config `active_provider`."""
    name = override or os.environ.get("LLM_PROVIDER") or cfg.get("active_provider")
    if not name:
        raise ConfigError("No active provider. Set `active_provider` in config or LLM_PROVIDER env var.")
    if name not in cfg["providers"]:
        raise ConfigError(f"Provider '{name}' not in config. Available: {sorted(cfg['providers'])}")
    return name


def resolve_log_path(cfg: Dict[str, Any], config_path: Optional[str] = None) -> str:
    """Resolve `logging.path` relative to the config file directory when relative."""
    raw = cfg.get("logging", {}).get("path", "logs/llm_calls.jsonl")
    p = Path(raw)
    if p.is_absolute():
        return str(p)
    base = Path(config_path or os.environ.get("LLM_CONFIG", DEFAULT_CONFIG)).resolve().parent
    return str(base / p)

"""Build providers/clients from configuration."""
from __future__ import annotations

from typing import Any, Dict, Optional

from .base import LLMProvider, get_provider_class
from .config import load_config, resolve_active_name
from .errors import ConfigError
from .pricing import Pricing


def build_provider(name: str, cfg: Dict[str, Any], **overrides) -> LLMProvider:
    spec = dict(cfg["providers"][name])
    type_name = spec.pop("type", None)
    if not type_name:
        raise ConfigError(f"Provider '{name}' has no `type`.")
    pricing = Pricing.from_dict(spec.pop("pricing", None))
    spec.update(overrides)
    cls = get_provider_class(type_name)
    try:
        return cls(name=name, pricing=pricing, **spec)
    except TypeError as e:
        raise ConfigError(f"Bad options for provider '{name}': {e}") from e


def get_provider(config_path: Optional[str] = None, provider: Optional[str] = None) -> LLMProvider:
    cfg = load_config(config_path)
    return build_provider(resolve_active_name(cfg, provider), cfg)

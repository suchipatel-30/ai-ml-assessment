"""Reads .env and exposes one Settings object used by every other module."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")


def split_csv(value: str) -> list[str]:
    return [v.strip() for v in (value or "").split(",") if v.strip()]


def _bool(value: str | None, default: bool) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


@dataclass
class Settings:
    ollama_host: str = "http://localhost:11434"
    models: list[str] = field(default_factory=lambda: ["qwen2.5:7b", "llama3.2:latest"])
    judge_model: str = "qwen2.5:7b"
    embed_model: str = "nomic-embed-text"
    temperature: float = 0.0
    seed: int = 42
    num_predict: int = 1024
    timeout_s: int = 300
    max_retries: int = 1
    warmup: bool = True
    dataset_path: Path = ROOT / "data" / "golden_dataset.json"
    results_dir: Path = ROOT / "results"


def load_settings() -> Settings:
    """Build Settings from environment variables (read fresh on every call)."""
    return Settings(
        ollama_host=os.getenv("OLLAMA_HOST", "http://localhost:11434"),
        models=split_csv(os.getenv("MODELS", "qwen2.5:7b,llama3.2:latest")),
        judge_model=os.getenv("JUDGE_MODEL", "qwen2.5:7b"),
        embed_model=os.getenv("EMBED_MODEL", "nomic-embed-text"),
        temperature=float(os.getenv("TEMPERATURE", "0")),
        seed=int(os.getenv("SEED", "42")),
        num_predict=int(os.getenv("NUM_PREDICT", "1024")),
        timeout_s=int(os.getenv("REQUEST_TIMEOUT_S", "300")),
        max_retries=int(os.getenv("MAX_RETRIES", "1")),
        warmup=_bool(os.getenv("WARMUP"), True),
    )

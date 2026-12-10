"""Reads .env and exposes one Settings object used by every other module."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

DEFAULT_HOST = "http://192.168.1.195:11434"
DEFAULT_MODELS = ["gpt-oss:20b", "dlasher/Qwen3.5-4B:IQ4_NL", "qwen3:8b"]


def split_csv(value: str) -> list[str]:
    return [v.strip() for v in (value or "").split(",") if v.strip()]


def _bool(value: str | None, default: bool) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


@dataclass
class Settings:
    ollama_host: str = DEFAULT_HOST
    models: list[str] = field(default_factory=lambda: list(DEFAULT_MODELS))
    judge_model: str = "qwen3:8b"
    embed_model: str = "nomic-embed-text"
    temperature: float = 0.0
    seed: int = 42
    num_predict: int = 4096
    timeout_s: int = 300
    max_retries: int = 1
    warmup: bool = True
    judge_workers: int = 4          # parallel judge calls for RAGAS / DeepEval
    cost_in_per_1m: float = 0.0     # USD per 1M prompt tokens
    cost_out_per_1m: float = 0.0    # USD per 1M completion tokens
    dataset_path: Path = ROOT / "data" / "golden_dataset.json"
    results_dir: Path = ROOT / "results"


def load_settings() -> Settings:
    """Build Settings from environment variables (read fresh on every call)."""
    return Settings(
        ollama_host=os.getenv("OLLAMA_HOST", DEFAULT_HOST),
        models=split_csv(os.getenv("MODELS", ",".join(DEFAULT_MODELS))),
        judge_model=os.getenv("JUDGE_MODEL", "qwen3:8b"),
        embed_model=os.getenv("EMBED_MODEL", "nomic-embed-text"),
        temperature=float(os.getenv("TEMPERATURE", "0")),
        seed=int(os.getenv("SEED", "42")),
        num_predict=int(os.getenv("NUM_PREDICT", "4096")),
        timeout_s=int(os.getenv("REQUEST_TIMEOUT_S", "300")),
        max_retries=int(os.getenv("MAX_RETRIES", "1")),
        warmup=_bool(os.getenv("WARMUP"), True),
        judge_workers=max(1, int(os.getenv("JUDGE_WORKERS", "4"))),
        cost_in_per_1m=float(os.getenv("COST_INPUT_PER_1M", "0") or 0),
        cost_out_per_1m=float(os.getenv("COST_OUTPUT_PER_1M", "0") or 0),
        results_dir=Path(os.getenv("RESULTS_DIR") or ROOT / "results"),
    )

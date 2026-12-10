"""Saving and loading runs under results/run_YYYYmmdd_HHMMSS/."""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

import pandas as pd


def new_run_dir(results_dir: Path) -> Path:
    results_dir.mkdir(parents=True, exist_ok=True)
    base = datetime.now().strftime("run_%Y%m%d_%H%M%S")
    d, n = results_dir / base, 1
    while d.exists():
        d = results_dir / f"{base}_{n}"
        n += 1
    d.mkdir()
    return d


def save_frame(run_dir: Path, name: str, df: pd.DataFrame) -> None:
    df.to_csv(run_dir / f"{name}.csv", index=False)


def save_meta(run_dir: Path, meta: dict) -> None:
    (run_dir / "meta.json").write_text(json.dumps(meta, indent=2, default=str), encoding="utf-8")


def list_runs(results_dir: Path) -> list[str]:
    if not results_dir.exists():
        return []
    return sorted((p.name for p in results_dir.iterdir()
                   if p.is_dir() and (p / "custom.csv").exists()), reverse=True)


def load_run(run_dir: Path) -> dict:
    def _read(name):
        f = run_dir / f"{name}.csv"
        return pd.read_csv(f) if f.exists() else None
    custom = _read("custom")
    if custom is not None:                      # runs saved by older versions may lack these columns
        for col in ("cost_usd", "prompt_tokens", "completion_tokens"):
            if col not in custom.columns:
                custom[col] = 0.0
        custom["answer"] = custom["answer"].fillna("")
        custom["error"] = custom["error"].fillna("")
    meta_f = run_dir / "meta.json"
    return {"custom": custom, "ragas": _read("ragas"), "deepeval": _read("deepeval"),
            "meta": json.loads(meta_f.read_text(encoding="utf-8")) if meta_f.exists() else {}}

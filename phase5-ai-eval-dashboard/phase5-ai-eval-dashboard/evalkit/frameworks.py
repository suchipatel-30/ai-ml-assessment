"""Runs RAGAS and/or DeepEval on the answers of a finished custom run and saves the result CSVs."""
from __future__ import annotations

from pathlib import Path

import pandas as pd

from .storage import save_frame


def run_frameworks(run_dir: Path, custom_df: pd.DataFrame, items, settings, judge_model: str,
                   embed_model: str, ragas: bool = True, deepeval: bool = True, progress=None) -> dict:
    """Returns {'ragas': df|None, 'deepeval': df|None, 'errors': {name: message}}."""
    items_by_id = {i.id: i for i in items}
    out: dict = {"ragas": None, "deepeval": None, "errors": {}}
    if ragas:
        try:
            from .ragas_runner import run_ragas
            out["ragas"] = run_ragas(custom_df, items_by_id, settings, judge_model, embed_model, progress)
            save_frame(run_dir, "ragas", out["ragas"])
        except Exception as e:
            out["errors"]["ragas"] = f"{type(e).__name__}: {e}"
    if deepeval:
        try:
            from .deepeval_runner import run_deepeval
            out["deepeval"] = run_deepeval(custom_df, items_by_id, settings, judge_model, progress)
            save_frame(run_dir, "deepeval", out["deepeval"])
        except Exception as e:
            out["errors"]["deepeval"] = f"{type(e).__name__}: {e}"
    return out

"""Aggregation + comparison logic (pure pandas, no UI). Used by the dashboard and the CLI."""
from __future__ import annotations

import numpy as np
import pandas as pd

# The same idea measured by the three systems
GROUPS = {
    "Correctness": ["accuracy", "ragas_factual_correctness", "deepeval_correctness"],
    "Relevance": ["relevance", "ragas_answer_relevancy", "deepeval_answer_relevancy"],
}
FRAMEWORK_COLS = ["ragas_factual_correctness", "ragas_answer_relevancy",
                  "deepeval_correctness", "deepeval_answer_relevancy"]


def source_of(col: str) -> str:
    if col.startswith("ragas_"):
        return "RAGAS"
    if col.startswith("deepeval_"):
        return "DeepEval"
    return "Custom"


def leaderboard(df: pd.DataFrame) -> pd.DataFrame:
    """One row per model with the custom matrix: accuracy, relevance, latency, cost, failure rate."""
    rows = []
    for model, g in df.groupby("model", sort=False):
        ok = g[g["ok"].astype(bool)]
        lat = ok["latency_s"]
        rows.append({
            "model": model,
            "questions": len(g),
            "accuracy": g["accuracy"].mean(),
            "correct_rate": g["correct"].mean(),
            "relevance": ok["relevance"].mean(),
            "latency_mean_s": lat.mean(),
            "latency_p95_s": lat.quantile(0.95) if len(lat) else np.nan,
            "tokens_per_s": ok["tokens_per_s"].mean(),
            "avg_tokens": (ok["prompt_tokens"] + ok["completion_tokens"]).mean(),
            "cost_total_usd": g["cost_usd"].sum(),
            "cost_per_correct_usd": (g["cost_usd"].sum() / g["correct"].sum()) if g["correct"].sum() else np.nan,
            "failure_rate": g["failed"].mean(),
        })
    return pd.DataFrame(rows)


def by_category(df: pd.DataFrame) -> pd.DataFrame:
    return df.groupby(["category", "model"], sort=False)["accuracy"].mean().reset_index()


def merge_frameworks(custom: pd.DataFrame, ragas: pd.DataFrame | None,
                     deepeval: pd.DataFrame | None) -> pd.DataFrame:
    """Per-answer table: custom scores + RAGAS + DeepEval (successful requests only)."""
    keep = ["model", "id", "category", "accuracy", "relevance"]
    m = custom[custom["ok"].astype(bool)][keep].copy()
    for frame in (ragas, deepeval):
        if frame is not None and len(frame):
            cols = ["model", "id"] + [c for c in FRAMEWORK_COLS if c in frame.columns]
            m = m.merge(frame[cols], on=["model", "id"], how="left")
    return m


def available_metrics(merged: pd.DataFrame) -> dict[str, list[str]]:
    return {g: [c for c in cols if c in merged.columns and merged[c].notna().any()]
            for g, cols in GROUPS.items()}


def framework_means(merged: pd.DataFrame) -> pd.DataFrame:
    cols = [c for cs in available_metrics(merged).values() for c in cs]
    return merged.groupby("model", sort=False)[cols].mean().reset_index()


def agreement_table(merged: pd.DataFrame) -> pd.DataFrame:
    """How closely each framework metric follows the matching custom metric, answer by answer."""
    rows = []
    for group, cols in available_metrics(merged).items():
        if "accuracy" in cols or "relevance" in cols:
            base = cols[0]
        else:
            continue
        for other in cols[1:]:
            pair = merged[[base, other]].dropna()
            ok = len(pair) >= 3 and pair[base].std() > 0 and pair[other].std() > 0
            rows.append({
                "metric group": group, "custom metric": base, "compared with": other, "answers": len(pair),
                "correlation": pair[base].corr(pair[other]) if ok else np.nan,
                "mean abs diff": (pair[base] - pair[other]).abs().mean() if len(pair) else np.nan,
            })
    return pd.DataFrame(rows)


def rank_table(merged: pd.DataFrame) -> pd.DataFrame:
    """Rank of every model (1 = best) according to every metric."""
    means = framework_means(merged).set_index("model")
    return means.rank(ascending=False, method="min").astype("Int64").reset_index()


def coverage(merged: pd.DataFrame) -> pd.DataFrame:
    """Share of answers that actually received a score for each metric (NaN = judge failed)."""
    cols = [c for cs in available_metrics(merged).values() for c in cs]
    return pd.DataFrame({"metric": cols,
                         "source": [source_of(c) for c in cols],
                         "scored": [int(merged[c].notna().sum()) for c in cols],
                         "of": len(merged),
                         "coverage": [merged[c].notna().mean() for c in cols]})

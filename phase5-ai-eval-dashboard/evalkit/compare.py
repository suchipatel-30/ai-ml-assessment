"""Aggregation + comparison logic (pure pandas, no UI). Used by the dashboard and the CLI."""
from __future__ import annotations

import numpy as np
import pandas as pd

# metric columns that measure the "same idea" in the three systems
GROUPS = {
    "Correctness": ["accuracy", "ragas_factual_correctness", "deepeval_correctness"],
    "Similarity to reference": ["semantic_sim", "ragas_semantic_similarity"],
    "Relevance": ["relevance", "ragas_answer_relevancy", "deepeval_answer_relevancy"],
    "Grounding / faithfulness": ["groundedness", "ragas_faithfulness", "deepeval_faithfulness"],
}
SOURCE = {"accuracy": "Custom", "semantic_sim": "Custom", "relevance": "Custom", "groundedness": "Custom"}


def source_of(col: str) -> str:
    return SOURCE.get(col) or ("RAGAS" if col.startswith("ragas_") else "DeepEval")


def leaderboard(df: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for model, g in df.groupby("model", sort=False):
        ok = g[g["ok"].astype(bool)]
        n = len(g)
        lat = ok["latency_s"]
        rows.append({
            "model": model,
            "questions": n,
            "accuracy": g["accuracy"].mean(),
            "correct_rate": g["correct"].mean(),
            "f1": g["f1"].mean(),
            "relevance": ok["relevance"].mean(),
            "semantic_sim": ok["semantic_sim"].mean(),
            "groundedness": ok["groundedness"].mean(),
            "latency_mean_s": lat.mean(),
            "latency_p50_s": lat.median(),
            "latency_p95_s": lat.quantile(0.95) if len(lat) else np.nan,
            "tokens_per_s": ok["tokens_per_s"].mean(),
            "failure_rate": g["failed"].mean(),
            "retry_rate": g["retried"].mean(),
        })
    return pd.DataFrame(rows)


def by_category(df: pd.DataFrame) -> pd.DataFrame:
    return (df.groupby(["category", "model"], sort=False)["accuracy"].mean()
            .reset_index().rename(columns={"accuracy": "accuracy"}))


def overview_scores(board: pd.DataFrame) -> pd.DataFrame:
    """0-1 'higher is better' scores for overall model comparison."""
    out = pd.DataFrame({"model": board["model"]})
    out["Accuracy"] = board["accuracy"].fillna(0)
    out["Relevance"] = board["relevance"].fillna(0)
    out["Reliability"] = 1 - board["failure_rate"].fillna(1)
    lat = board["latency_mean_s"].replace(0, np.nan)
    out["Speed"] = (lat.min() / lat).fillna(0)
    return out


def merge_frameworks(custom: pd.DataFrame, ragas: pd.DataFrame | None,
                     deepeval: pd.DataFrame | None) -> pd.DataFrame:
    keep = ["model", "id", "category", "accuracy", "semantic_sim", "relevance", "groundedness"]
    m = custom[custom["ok"].astype(bool)][keep].copy()
    if ragas is not None and len(ragas):
        m = m.merge(ragas, on=["model", "id"], how="left")
    if deepeval is not None and len(deepeval):
        m = m.merge(deepeval.drop(columns=["deepeval_error"], errors="ignore"), on=["model", "id"], how="left")
    return m


def available_metrics(merged: pd.DataFrame) -> dict[str, list[str]]:
    return {g: [c for c in cols if c in merged.columns and merged[c].notna().any()]
            for g, cols in GROUPS.items()}


def framework_means(merged: pd.DataFrame) -> pd.DataFrame:
    cols = [c for cs in available_metrics(merged).values() for c in cs]
    return merged.groupby("model", sort=False)[cols].mean().reset_index()


def agreement_table(merged: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for group, cols in available_metrics(merged).items():
        for i in range(len(cols)):
            for j in range(i + 1, len(cols)):
                a, b = cols[i], cols[j]
                pair = merged[[a, b]].dropna()
                ok = len(pair) >= 3 and pair[a].std() > 0 and pair[b].std() > 0
                rows.append({
                    "metric group": group, "A": a, "B": b, "n": len(pair),
                    "pearson": pair[a].corr(pair[b]) if ok else np.nan,
                    "spearman": pair[a].rank().corr(pair[b].rank()) if ok else np.nan,
                    "mean abs diff": (pair[a] - pair[b]).abs().mean() if len(pair) else np.nan,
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
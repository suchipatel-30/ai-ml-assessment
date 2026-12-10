"""Custom evaluation pipeline: identical prompt + parameters for every model.

Step 1 (generate): each model answers every golden question (sequentially, so one model stays hot in memory).
Step 2 (score):    the custom matrix - accuracy, relevance, latency, cost, failure - is computed per answer.
"""
from __future__ import annotations

from typing import Callable

import numpy as np
import pandas as pd

from .config import Settings
from .dataset import Item
from .metrics import accuracy_scores, clip01, cosine, lexical_cosine, token_cost
from .ollama_client import OllamaClient

SYSTEM_PROMPT = (
    "You are a careful assistant. Answer the question using ONLY the provided context. "
    "Be concise (one to three sentences) and follow any formatting instruction in the question exactly. "
    "If the context does not contain the answer, say that you don't know."
)

ProgressCb = Callable[[str, str, int, int], None]  # (stage, model, done, total)

STAGE_GENERATE = "1 · Generating answers"
STAGE_SCORE = "2 · Custom scoring"


def build_messages(item: Item) -> list[dict]:
    """Identical chat messages for every evaluated model."""
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": f"Context:\n{item.context}\n\nQuestion: {item.question}\nAnswer:"},
    ]


def generate_answers(items: list[Item], model: str, settings: Settings, client: OllamaClient,
                     progress: ProgressCb | None = None) -> list[dict]:
    if settings.warmup:  # load the model into memory; result is discarded and not timed
        client.chat(model, [{"role": "user", "content": "OK"}], temperature=0,
                    seed=settings.seed, num_predict=16, max_retries=0)
    rows = []
    for n, item in enumerate(items, 1):
        res = client.chat(model, build_messages(item), temperature=settings.temperature,
                          seed=settings.seed, num_predict=settings.num_predict,
                          max_retries=settings.max_retries)
        rows.append({
            "model": model, "id": item.id, "category": item.category, "difficulty": item.difficulty,
            "question": item.question, "reference": item.reference, "answer": res.text,
            "ok": bool(res.ok), "error": res.error, "attempts": res.attempts,
            "latency_s": res.latency_s, "tokens_per_s": res.tokens_per_s,
            "prompt_tokens": res.prompt_tokens, "completion_tokens": res.completion_tokens,
            "cost_usd": token_cost(res.prompt_tokens, res.completion_tokens,
                                   settings.cost_in_per_1m, settings.cost_out_per_1m),
        })
        if progress:
            progress(STAGE_GENERATE, model, n, len(items))
    return rows


def _embed_all(texts: list[str], settings: Settings, client: OllamaClient) -> dict[str, list[float]] | None:
    """Embed unique texts in batches of 64. Returns None if the embedding model is unavailable."""
    uniq = list(dict.fromkeys(t for t in texts if t))
    if not uniq:
        return {}
    out: dict[str, list[float]] = {}
    try:
        for i in range(0, len(uniq), 64):
            batch = uniq[i:i + 64]
            for t, e in zip(batch, client.embed(settings.embed_model, batch)):
                out[t] = e
        return out
    except Exception:
        return None


def score_rows(rows: list[dict], items: list[Item], settings: Settings, client: OllamaClient,
               progress: ProgressCb | None = None) -> pd.DataFrame:
    by_id = {i.id: i for i in items}
    ok_rows = [r for r in rows if r["ok"]]
    texts = [r["question"] for r in ok_rows] + [r["answer"] for r in ok_rows]
    emb = _embed_all(texts, settings, client) if ok_rows else {}
    method = "embedding" if emb is not None else "lexical"

    scored = []
    for n, r in enumerate(rows, 1):
        item = by_id[r["id"]]
        r = dict(r)
        if r["ok"]:
            r.update(accuracy_scores(r["answer"], item.keywords, item.max_words))
            if emb is not None:
                r["relevance"] = clip01(cosine(emb[r["question"]], emb[r["answer"]]))
            else:
                r["relevance"] = clip01(lexical_cosine(r["question"], r["answer"]))
        else:  # a failed request counts as wrong; relevance stays NaN (there is no answer to judge)
            r.update({"within_limit": False, "accuracy": 0.0, "correct": 0, "relevance": np.nan})
        r["failed"] = int(not r["ok"])
        r["relevance_method"] = method
        scored.append(r)
        if progress and (n % 10 == 0 or n == len(rows)):
            progress(STAGE_SCORE, "all models", n, len(rows))
    return pd.DataFrame(scored)


def run_pipeline(items: list[Item], models: list[str], settings: Settings, client: OllamaClient,
                 progress: ProgressCb | None = None) -> pd.DataFrame:
    rows: list[dict] = []
    for model in models:
        rows.extend(generate_answers(items, model, settings, client, progress))
    return score_rows(rows, items, settings, client, progress)

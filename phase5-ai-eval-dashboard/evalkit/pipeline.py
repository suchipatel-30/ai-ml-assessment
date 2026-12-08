"""Evaluation pipeline: identical prompt + parameters for every model.

Stage 1 (generate): Run each model sequentially so Ollama keeps one model hot in memory.
Stage 2 (score):    Compute accuracy, relevance (embedding or lexical fallback), latency, and failure rate.
"""
from __future__ import annotations

from typing import Callable

import numpy as np
import pandas as pd

from .config import Settings
from .dataset import Item
from .metrics import accuracy_scores, clip01, cosine, groundedness, lexical_cosine, token_f1
from .ollama_client import OllamaClient

SYSTEM_PROMPT = (
    "You are a careful assistant. Answer the question using ONLY the provided context. "
    "Be concise (one to three sentences) and follow any formatting instruction in the question exactly. "
    "If the context does not contain the answer, say that you don't know."
)

ProgressCb = Callable[[str, str, int, int], None]  # (stage, model, done, total)


def build_messages(item: Item) -> list[dict]:
    """Build identical chat messages for every evaluated model."""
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
            "latency_s": res.latency_s, "load_s": res.load_s,
            "prompt_tokens": res.prompt_tokens, "completion_tokens": res.completion_tokens,
            "tokens_per_s": res.tokens_per_s,
        })
        if progress:
            progress("Generating answers", model, n, len(items))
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
    texts = ([r["question"] for r in ok_rows]
             + [r["reference"] for r in ok_rows]
             + [r["answer"] for r in ok_rows])
    emb = _embed_all(texts, settings, client) if ok_rows else {}
    method = "embedding" if emb is not None else "lexical"

    scored = []
    for n, r in enumerate(rows, 1):
        item = by_id[r["id"]]
        r = dict(r)
        if r["ok"]:
            r.update(accuracy_scores(r["answer"], item.keywords, item.max_words))
            r["f1"] = token_f1(r["answer"], item.reference)
            r["groundedness"] = groundedness(r["answer"], item.context, item.question)
            if emb is not None:
                r["relevance"] = clip01(cosine(emb[r["question"]], emb[r["answer"]]))
                r["semantic_sim"] = clip01(cosine(emb[r["answer"]], emb[r["reference"]]))
            else:
                r["relevance"] = clip01(lexical_cosine(r["question"], r["answer"]))
                r["semantic_sim"] = clip01(lexical_cosine(r["answer"], r["reference"]))
        else:  # a failed request counts as wrong in accuracy; text-dependent metrics remain NaN
            r.update({"keyword_score": 0.0, "within_limit": False, "accuracy": 0.0, "correct": 0,
                      "f1": 0.0, "groundedness": np.nan, "relevance": np.nan, "semantic_sim": np.nan})
        r["failed"] = int(not r["ok"])
        r["retried"] = int(r["attempts"] > 1)
        r["relevance_method"] = method
        scored.append(r)
        if progress and (n % 10 == 0 or n == len(rows)):
            progress("Scoring answers", "all models", n, len(rows))
    return pd.DataFrame(scored)


def run_pipeline(items: list[Item], models: list[str], settings: Settings, client: OllamaClient,
                 progress: ProgressCb | None = None) -> pd.DataFrame:
    rows: list[dict] = []
    for model in models:                 # sequential execution keeps one model loaded at a time
        rows.extend(generate_answers(items, model, settings, client, progress))
    return score_rows(rows, items, settings, client, progress)

"""RAGAS runner (local Ollama judge LLM + local embeddings). Two metrics, 0-1, higher is better:

  ragas_factual_correctness  claim-level F1 of the answer against the reference answer   (compare with custom accuracy)
  ragas_answer_relevancy     how directly the answer addresses the question               (compare with custom relevance)

Speed: answer relevancy generates 1 question instead of RAGAS's default 3 (about 5 judge calls per answer instead
of about 7), judge calls run in parallel (JUDGE_WORKERS) and scores are cached on disk.
"""
from __future__ import annotations

import pandas as pd

from .judge_cache import JudgeCache

STAGE = "3 · RAGAS"
_COLS = {
    "factual_correctness": "ragas_factual_correctness",
    "answer_relevancy": "ragas_answer_relevancy",
}


def _pick(pdf: pd.DataFrame, prefix: str):
    for c in pdf.columns:
        if c.startswith(prefix):
            return pdf[c].to_numpy()
    return [float("nan")] * len(pdf)


def build_ragas_models(settings, judge_model: str, embed_model: str):
    """Build RAGAS-wrapped Ollama judge LLM and embeddings."""
    try:
        from langchain_ollama import ChatOllama, OllamaEmbeddings
        from ragas.embeddings import LangchainEmbeddingsWrapper
        from ragas.llms import LangchainLLMWrapper
    except ImportError as e:  # pragma: no cover
        import sys
        raise RuntimeError(
            f"Could not import RAGAS wrappers -> {type(e).__name__}: {e} [python: {sys.executable}]"
        ) from e

    # format="json" forces valid JSON output; num_ctx avoids prompt truncation;
    # keep_alive (seconds, int) keeps the models warm across the batch.
    llm = LangchainLLMWrapper(
        ChatOllama(model=judge_model, base_url=settings.ollama_host, temperature=0, format="json",
                   num_ctx=4096, num_predict=512, keep_alive=600,
                   client_kwargs={"timeout": settings.timeout_s})
    )
    emb = LangchainEmbeddingsWrapper(
        OllamaEmbeddings(model=embed_model, base_url=settings.ollama_host, keep_alive=600)
    )
    return llm, emb


def run_ragas(custom_df: pd.DataFrame, items_by_id: dict, settings, judge_model: str,
              embed_model: str, progress=None) -> pd.DataFrame:
    try:
        from ragas import EvaluationDataset, evaluate
        from ragas.metrics import FactualCorrectness, ResponseRelevancy
        from ragas.run_config import RunConfig
    except ImportError as e:  # pragma: no cover
        import sys
        raise RuntimeError(f"Could not import RAGAS -> {type(e).__name__}: {e} [python: {sys.executable}]") from e

    llm, emb = build_ragas_models(settings, judge_model, embed_model)
    metrics = [FactualCorrectness(), ResponseRelevancy(strictness=1)]
    run_cfg = RunConfig(timeout=settings.timeout_s, max_workers=max(1, settings.judge_workers), max_retries=1)
    cache = JudgeCache(settings.results_dir)
    cols = list(_COLS.values())

    ok_df = custom_df[custom_df["ok"].astype(bool)]
    models = list(dict.fromkeys(ok_df["model"]))
    parts = []
    for n, model in enumerate(models, 1):
        grp = ok_df[ok_df["model"] == model]
        part = pd.DataFrame({"model": model, "id": grp["id"].to_numpy()})
        for c in cols:
            part[c] = float("nan")
        todo = []   # rows without a cached score
        for i, r in enumerate(grp.itertuples()):
            hit = cache.get(JudgeCache.key("ragas", judge_model, r.question, r.answer, r.reference, embed_model))
            if hit:
                for c in cols:
                    part.loc[i, c] = hit[c]
            else:
                todo.append((i, r))
        if todo:
            samples = [{"user_input": r.question, "retrieved_contexts": [items_by_id[r.id].context],
                        "response": r.answer, "reference": r.reference} for _, r in todo]
            result = evaluate(EvaluationDataset.from_list(samples), metrics=metrics, llm=llm, embeddings=emb,
                              run_config=run_cfg, raise_exceptions=False, show_progress=False)
            pdf = result.to_pandas()
            for prefix, col in _COLS.items():
                vals = _pick(pdf, prefix)
                for (i, _), v in zip(todo, vals):
                    part.loc[i, col] = v
            for i, r in todo:
                scores = {c: part.loc[i, c] for c in cols}
                if all(pd.notna(v) for v in scores.values()):   # never cache a partly failed row
                    cache.put(JudgeCache.key("ragas", judge_model, r.question, r.answer, r.reference, embed_model),
                              {c: float(v) for c, v in scores.items()})
        parts.append(part)
        if progress:
            progress(STAGE, model, n, len(models))
    cache.save()
    return pd.concat(parts, ignore_index=True) if parts else pd.DataFrame(columns=["model", "id", *cols])

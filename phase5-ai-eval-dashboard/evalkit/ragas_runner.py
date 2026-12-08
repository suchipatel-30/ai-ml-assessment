"""RAGAS evaluation runner using local Ollama judge LLM and embeddings.

Metrics (0-1, higher is better):
  ragas_faithfulness         claims in the answer supported by the context
  ragas_answer_relevancy     how directly the answer addresses the question
  ragas_factual_correctness  claim-level F1 against the reference answer
  ragas_semantic_similarity  embedding similarity against the reference answer
"""
from __future__ import annotations

import pandas as pd

_COLS = {
    "faithfulness": "ragas_faithfulness",
    "answer_relevancy": "ragas_answer_relevancy",
    "factual_correctness": "ragas_factual_correctness",
    "semantic_similarity": "ragas_semantic_similarity",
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

    # format="json" constrains Ollama output to valid JSON; num_ctx=8192 avoids prompt truncation;
    # keep_alive=600 (seconds as int, required by OllamaEmbeddings) keeps models warm across the batch.
    llm = LangchainLLMWrapper(
        ChatOllama(
            model=judge_model,
            base_url=settings.ollama_host,
            temperature=0,
            format="json",
            num_ctx=8192,
            num_predict=1024,
            keep_alive=600,
            client_kwargs={"timeout": settings.timeout_s},
        )
    )
    emb = LangchainEmbeddingsWrapper(
        OllamaEmbeddings(model=embed_model, base_url=settings.ollama_host, keep_alive=600)
    )
    return llm, emb


def run_ragas(custom_df: pd.DataFrame, items_by_id: dict, settings, judge_model: str,
              embed_model: str, progress=None) -> pd.DataFrame:
    try:
        from ragas import EvaluationDataset, evaluate
        from ragas.metrics import FactualCorrectness, Faithfulness, ResponseRelevancy, SemanticSimilarity
        from ragas.run_config import RunConfig
    except ImportError as e:  # pragma: no cover
        import sys
        raise RuntimeError(
            f"Could not import RAGAS -> {type(e).__name__}: {e} [python: {sys.executable}]"
        ) from e

    llm, emb = build_ragas_models(settings, judge_model, embed_model)
    metrics = [Faithfulness(), ResponseRelevancy(), FactualCorrectness(), SemanticSimilarity()]
    run_cfg = RunConfig(timeout=settings.timeout_s, max_workers=1, max_retries=1)

    ok_df = custom_df[custom_df["ok"].astype(bool)]
    models = list(dict.fromkeys(ok_df["model"]))
    parts = []
    for n, model in enumerate(models, 1):
        grp = ok_df[ok_df["model"] == model]
        samples = [
            {
                "user_input": r.question,
                "retrieved_contexts": [items_by_id[r.id].context],
                "response": r.answer,
                "reference": r.reference,
            }
            for r in grp.itertuples()
        ]
        result = evaluate(
            EvaluationDataset.from_list(samples),
            metrics=metrics,
            llm=llm,
            embeddings=emb,
            run_config=run_cfg,
            raise_exceptions=False,
            show_progress=False,
        )
        pdf = result.to_pandas()
        part = pd.DataFrame({"model": model, "id": grp["id"].to_numpy()})
        for prefix, col in _COLS.items():
            part[col] = _pick(pdf, prefix)
        parts.append(part)
        if progress:
            progress("RAGAS", model, n, len(models))
    return (
        pd.concat(parts, ignore_index=True)
        if parts
        else pd.DataFrame(columns=["model", "id", *_COLS.values()])
    )

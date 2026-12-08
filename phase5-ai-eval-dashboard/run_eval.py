"""Command-line runner (same engine as the dashboard).

  python run_eval.py --check                       # is Ollama up? are the models pulled?
  python run_eval.py --limit 5                     # quick smoke test (5 questions)
  python run_eval.py                               # full run, custom metrics only
  python run_eval.py --ragas --deepeval            # also run RAGAS + DeepEval
  python run_eval.py --models qwen2.5:7b,llama3.2:latest
"""
import argparse
import sys

import pandas as pd

from evalkit import compare, storage
from evalkit.config import load_settings, split_csv
from evalkit.dataset import load_dataset, select
from evalkit.frameworks import run_frameworks
from evalkit.ollama_client import OllamaClient
from evalkit.pipeline import run_pipeline


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", help="comma separated; default = MODELS from .env")
    ap.add_argument("--limit", type=int, help="only the first N questions")
    ap.add_argument("--categories", help="comma separated categories")
    ap.add_argument("--ragas", action="store_true")
    ap.add_argument("--deepeval", action="store_true")
    ap.add_argument("--check", action="store_true", help="only check Ollama + models, then exit")
    a = ap.parse_args()

    s = load_settings()
    models = split_csv(a.models) if a.models else s.models
    client = OllamaClient(s.ollama_host, s.timeout_s)

    installed = client.list_models()
    print(f"Ollama at {s.ollama_host}: {'UP' if client.is_up() else 'NOT REACHABLE'}")
    needed = list(dict.fromkeys(models + ([s.judge_model] if (a.ragas or a.deepeval) else [])
                                + [s.embed_model]))
    missing = [m for m in needed if not client.is_installed(m, installed)]
    for m in needed:
        print(f"  {'OK     ' if m not in missing else 'MISSING'} {m}")
    if missing:
        print("\nPull the missing ones with:\n  " + "\n  ".join(f"ollama pull {m}" for m in missing))
    if a.check:
        import importlib, os, sys
        os.environ.setdefault("DEEPEVAL_TELEMETRY_OPT_OUT", "YES")   # same as the app
        print(f"\nPython: {sys.executable}")
        for mod in ("streamlit", "plotly", "ragas", "langchain_ollama", "deepeval"):
            try:
                m = importlib.import_module(mod)
                print(f"  OK      {mod} {getattr(m, '__version__', '')}")
            except Exception as e:
                print(f"  FAILED  {mod}: {type(e).__name__}: {e}")
        for stmt in ("from ragas import EvaluationDataset, evaluate",
                     "from ragas.metrics import Faithfulness, ResponseRelevancy, FactualCorrectness, SemanticSimilarity",
                     "from ragas.run_config import RunConfig",
                     "from ragas.llms import LangchainLLMWrapper",
                     "from ragas.embeddings import LangchainEmbeddingsWrapper",
                     "from langchain_ollama import ChatOllama, OllamaEmbeddings",
                     "from deepeval.metrics import AnswerRelevancyMetric, FaithfulnessMetric, GEval",
                     "from deepeval.test_case import LLMTestCase, SingleTurnParams"):
            try:
                exec(stmt)
                print(f"  OK      {stmt}")
            except Exception as e:
                print(f"  FAILED  {stmt}\n          -> {type(e).__name__}: {e}")
        return 0 if not missing else 1
    if not client.is_up():
        return 1

    items = select(load_dataset(s.dataset_path), split_csv(a.categories) if a.categories else None, a.limit)
    print(f"\nRunning {len(items)} questions on {models}\n")

    def progress(stage, model, done, total):
        print(f"\r{stage:<20} {model:<22} {done}/{total}", end="", flush=True)
        if done == total:
            print()

    df = run_pipeline(items, models, s, client, progress=progress)
    run_dir = storage.new_run_dir(s.results_dir)
    storage.save_frame(run_dir, "custom", df)
    storage.save_meta(run_dir, {"models": models, "judge_model": s.judge_model, "embed_model": s.embed_model,
                                "n_questions": len(items), "temperature": s.temperature, "seed": s.seed})

    if a.ragas or a.deepeval:
        out = run_frameworks(run_dir, df, items, s, s.judge_model, s.embed_model, a.ragas, a.deepeval, progress)
        for name, err in out["errors"].items():
            print(f"[{name}] FAILED: {err}")

    pd.set_option("display.width", 200, "display.max_columns", 30)
    if a.ragas or a.deepeval:
        data = storage.load_run(run_dir)
        merged = compare.merge_frameworks(df, data["ragas"], data["deepeval"])
        print("\n=== Judge coverage (how many answers got a score) ===")
        print(compare.coverage(merged).round(2).to_string(index=False))
    print("\n=== Leaderboard ===")
    print(compare.leaderboard(df).round(3).T.to_string(header=True))
    print(f"\nSaved to {run_dir}\nOpen the dashboard with:  streamlit run app.py")
    return 0


if __name__ == "__main__":
    sys.exit(main())
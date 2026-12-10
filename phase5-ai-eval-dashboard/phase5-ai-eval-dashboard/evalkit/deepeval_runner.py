"""DeepEval runner using a local Ollama judge. Two metrics, 0-1, higher is better:

  deepeval_correctness       G-Eval: factual agreement with the reference answer   (compare with custom accuracy)
  deepeval_answer_relevancy  share of answer statements relevant to the question   (compare with custom relevance)

Speed: G-Eval uses fixed evaluation steps (1 judge call instead of 2), answers are judged in parallel
(JUDGE_WORKERS) and scores are cached on disk.  About 3 judge calls per answer.
"""
from __future__ import annotations

import json
import os
import re
from concurrent.futures import ThreadPoolExecutor, as_completed

import pandas as pd
import requests

from .judge_cache import JudgeCache

os.environ.setdefault("DEEPEVAL_TELEMETRY_OPT_OUT", "YES")  # keep telemetry off

STAGE = "4 · DeepEval"
_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE)
COLS = ["deepeval_correctness", "deepeval_answer_relevancy"]

# Fixed G-Eval steps: skips the "generate evaluation steps" judge call that G-Eval would make for every answer.
CORRECTNESS_STEPS = [
    "Compare the facts stated in the actual output with the facts in the expected output.",
    "Penalise any fact in the actual output that contradicts the expected output, and any key fact from the "
    "expected output that is missing.",
    "Ignore differences in wording, length and style; only factual agreement matters.",
]


def _strip_json_fences(text: str) -> str:
    return _FENCE_RE.sub("", text.strip()).strip()


def _make_judge(model: str, host: str, timeout_s: int):
    from deepeval.models import DeepEvalBaseLLM

    class OllamaJudge(DeepEvalBaseLLM):
        def __init__(self):
            self.model_name = model
            self.host = host.rstrip("/")
            self.timeout_s = timeout_s
            self.calls = 0

        def load_model(self):
            return self

        def generate(self, prompt: str, schema=None):
            payload = {
                "model": self.model_name,
                "stream": False,
                "keep_alive": "10m",
                "messages": [{"role": "user", "content": prompt}],
                "options": {"temperature": 0, "num_ctx": 4096, "num_predict": 512},
            }
            if schema is not None:  # enforce the JSON schema directly in Ollama
                payload["format"] = schema.model_json_schema()
            r = requests.post(f"{self.host}/api/chat", json=payload, timeout=self.timeout_s)
            r.raise_for_status()
            self.calls += 1
            content = (r.json().get("message") or {}).get("content", "")
            if schema is None:
                return content
            cleaned = _strip_json_fences(content)
            try:
                return schema.model_validate_json(cleaned)
            except Exception:
                return schema(**json.loads(cleaned))

        async def a_generate(self, prompt: str, schema=None):
            return self.generate(prompt, schema)

        def get_model_name(self):
            return f"ollama/{self.model_name}"

    return OllamaJudge()


def _build(cls, **kw):
    try:
        return cls(**kw)
    except TypeError:  # compatibility with older DeepEval versions lacking async_mode
        kw.pop("async_mode", None)
        return cls(**kw)


def run_deepeval(custom_df: pd.DataFrame, items_by_id: dict, settings, judge_model: str,
                 progress=None) -> pd.DataFrame:
    try:
        from deepeval.metrics import AnswerRelevancyMetric, GEval
        from deepeval.test_case import LLMTestCase
        try:
            from deepeval.test_case import SingleTurnParams as TestParams
        except ImportError:
            from deepeval.test_case import LLMTestCaseParams as TestParams
    except ImportError as e:  # pragma: no cover
        import sys
        raise RuntimeError(
            f"Could not import DeepEval -> {type(e).__name__}: {e} [python: {sys.executable}]"
        ) from e

    judge = _make_judge(judge_model, settings.ollama_host, settings.timeout_s)
    cache = JudgeCache(settings.results_dir)
    ok_df = custom_df[custom_df["ok"].astype(bool)]
    records = list(ok_df.itertuples())
    total = len(records)

    def score_one(r) -> dict:
        key = JudgeCache.key("deepeval", judge_model, r.question, r.answer, r.reference)
        hit = cache.get(key)
        row = {"model": r.model, "id": r.id, "deepeval_error": ""}
        if hit:
            row.update(hit)
            return row
        case = LLMTestCase(input=r.question, actual_output=r.answer, expected_output=r.reference)
        makers = {
            "deepeval_correctness": lambda: _build(
                GEval, name="Correctness", model=judge, async_mode=False,
                evaluation_steps=CORRECTNESS_STEPS,
                evaluation_params=[TestParams.INPUT, TestParams.ACTUAL_OUTPUT, TestParams.EXPECTED_OUTPUT],
            ),
            "deepeval_answer_relevancy": lambda: _build(
                AnswerRelevancyMetric, threshold=0.5, model=judge, async_mode=False, include_reason=False),
        }
        scores = {}
        for col, make in makers.items():
            try:
                m = make()
                m.measure(case)
                scores[col] = float(m.score)
            except Exception as e:
                scores[col] = float("nan")
                row["deepeval_error"] += f"{col}: {str(e)[:120]}; "
        row.update(scores)
        if all(pd.notna(scores[c]) for c in COLS):   # never cache a partly failed row
            cache.put(key, scores)
        return row

    rows: dict[int, dict] = {}
    with ThreadPoolExecutor(max_workers=max(1, settings.judge_workers)) as pool:
        futures = {pool.submit(score_one, r): n for n, r in enumerate(records)}
        for done, fut in enumerate(as_completed(futures), 1):
            n = futures[fut]
            try:
                rows[n] = fut.result()
            except Exception as e:  # keep going; one broken row must not stop the run
                r = records[n]
                rows[n] = {"model": r.model, "id": r.id, "deepeval_error": f"row failed: {str(e)[:120]}",
                           **{c: float("nan") for c in COLS}}
            if progress:
                progress(STAGE, records[n].model, done, total)
    cache.save()
    return pd.DataFrame([rows[n] for n in range(total)], columns=["model", "id", *COLS, "deepeval_error"])

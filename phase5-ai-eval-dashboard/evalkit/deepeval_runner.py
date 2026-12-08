"""DeepEval evaluation runner using a connection-pooled local Ollama judge.

Metrics (0-1, higher is better):
  deepeval_answer_relevancy  share of answer statements relevant to the question
  deepeval_faithfulness      share of answer claims supported by the context
  deepeval_correctness       G-Eval factual agreement with the reference answer
"""
from __future__ import annotations

import json
import os
import re

import pandas as pd
import requests

os.environ.setdefault("DEEPEVAL_TELEMETRY_OPT_OUT", "YES")  # keep telemetry off

_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE)


def _strip_json_fences(text: str) -> str:
    return _FENCE_RE.sub("", text.strip()).strip()


def _make_judge(model: str, host: str, timeout_s: int):
    from deepeval.models import DeepEvalBaseLLM

    class OllamaJudge(DeepEvalBaseLLM):
        def __init__(self):
            self.model_name = model
            self.host = host.rstrip("/")
            self.timeout_s = timeout_s
            self._session = requests.Session()

        def load_model(self):
            return self

        def generate(self, prompt: str, schema=None):
            payload = {
                "model": self.model_name,
                "stream": False,
                "keep_alive": "10m",
                "messages": [{"role": "user", "content": prompt}],
                "options": {"temperature": 0, "num_ctx": 8192, "num_predict": 1024},
            }
            if schema is not None:  # enforce structured JSON schema directly in Ollama
                payload["format"] = schema.model_json_schema()
            r = self._session.post(f"{self.host}/api/chat", json=payload, timeout=self.timeout_s)
            r.raise_for_status()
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
        from deepeval.metrics import AnswerRelevancyMetric, FaithfulnessMetric, GEval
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
    common = dict(model=judge, async_mode=False, include_reason=False)
    ok_df = custom_df[custom_df["ok"].astype(bool)]
    total, rows = len(ok_df), []

    for n, r in enumerate(ok_df.itertuples(), 1):
        item = items_by_id[r.id]
        case = LLMTestCase(
            input=r.question,
            actual_output=r.answer,
            expected_output=r.reference,
            context=[item.context],
            retrieval_context=[item.context],
        )
        metric_defs = {
            "deepeval_answer_relevancy": lambda: _build(AnswerRelevancyMetric, threshold=0.5, **common),
            "deepeval_faithfulness": lambda: _build(FaithfulnessMetric, threshold=0.5, **common),
            "deepeval_correctness": lambda: _build(
                GEval,
                name="Correctness",
                model=judge,
                async_mode=False,
                criteria=(
                    "Judge whether the actual output is factually correct and consistent with the "
                    "expected output. Penalise wrong or missing facts, ignore wording differences."
                ),
                evaluation_params=[
                    TestParams.INPUT,
                    TestParams.ACTUAL_OUTPUT,
                    TestParams.EXPECTED_OUTPUT,
                ],
            ),
        }
        row = {"model": r.model, "id": r.id, "deepeval_error": ""}
        for col, make in metric_defs.items():
            try:
                m = make()
                m.measure(case)
                row[col] = float(m.score)
            except Exception as e:
                row[col] = float("nan")
                row["deepeval_error"] += f"{col}: {str(e)[:120]}; "
        rows.append(row)
        if progress:
            progress("DeepEval", r.model, n, total)

    cols = [
        "model",
        "id",
        "deepeval_answer_relevancy",
        "deepeval_faithfulness",
        "deepeval_correctness",
        "deepeval_error",
    ]
    return pd.DataFrame(rows, columns=cols)

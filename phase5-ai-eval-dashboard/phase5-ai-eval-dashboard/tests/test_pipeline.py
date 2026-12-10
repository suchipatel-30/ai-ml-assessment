"""Run with:  python -m unittest discover -s tests -v      (no Ollama needed - uses a mock server)"""
import os
import sys
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import mock_ollama  # noqa: E402
from evalkit import compare, storage  # noqa: E402
from evalkit.config import load_settings  # noqa: E402
from evalkit.dataset import load_dataset, select  # noqa: E402
from evalkit.metrics import accuracy_scores, token_cost  # noqa: E402
from evalkit.ollama_client import OllamaClient  # noqa: E402
from evalkit.pipeline import run_pipeline  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


class MetricTests(unittest.TestCase):
    def test_numbers_match_whole_only(self):
        self.assertEqual(accuracy_scores("It is 230.", ["230"])["correct"], 1)
        self.assertEqual(accuracy_scores("It is 2300.", ["230"])["correct"], 0)
        self.assertEqual(accuracy_scores("68,000 rupees", ["68000"])["correct"], 1)

    def test_alternatives_and_all_groups_required(self):
        self.assertEqual(accuracy_scores("noon", ["12:00|noon"])["correct"], 1)
        r = accuracy_scores("red and green", ["red", "green", "blue"])
        self.assertAlmostEqual(r["accuracy"], 2 / 3)
        self.assertEqual(r["correct"], 0)

    def test_word_limit(self):
        self.assertEqual(accuracy_scores("Yes", ["yes"], 5)["correct"], 1)
        self.assertEqual(accuracy_scores("Yes it can definitely be returned today", ["yes"], 5)["correct"], 0)

    def test_cost(self):
        self.assertEqual(token_cost(1000, 1000, 0, 0), 0)
        self.assertAlmostEqual(token_cost(1_000_000, 500_000, 0.15, 0.60), 0.45)


class CacheTests(unittest.TestCase):
    def test_judge_cache_roundtrip_and_key_changes(self):
        from evalkit.judge_cache import JudgeCache
        with tempfile.TemporaryDirectory() as d:
            c = JudgeCache(Path(d))
            k = JudgeCache.key("ragas", "judge", "q", "a", "r")
            self.assertIsNone(c.get(k))
            c.put(k, {"x": 1.0}); c.save()
            self.assertEqual(JudgeCache(Path(d)).get(k), {"x": 1.0})
            self.assertNotEqual(k, JudgeCache.key("ragas", "other-judge", "q", "a", "r"))
            self.assertNotEqual(k, JudgeCache.key("deepeval", "judge", "q", "a", "r"))


class DatasetTests(unittest.TestCase):
    def test_golden_dataset(self):
        items = load_dataset(load_settings().dataset_path)
        self.assertTrue(30 <= len(items) <= 50)
        self.assertEqual(len({i.id for i in items}), len(items))
        self.assertGreaterEqual(len({i.category for i in items}), 5)


class EndToEnd(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv, cls.host = mock_ollama.start()
        cls.settings = replace(load_settings(), ollama_host=cls.host, embed_model="mock-embed",
                               max_retries=1, warmup=True, cost_in_per_1m=1.0, cost_out_per_1m=2.0)
        cls.client = OllamaClient(cls.host)
        cls.items = load_dataset(cls.settings.dataset_path)
        cls.df = run_pipeline(cls.items, ["mock-good", "mock-ok", "mock-slow", "mock-flaky"],
                              cls.settings, cls.client)

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    def test_identical_inputs_for_every_model(self):
        counts = self.df.groupby("model")["id"].apply(lambda s: tuple(s))
        self.assertEqual(len(set(counts)), 1)
        self.assertEqual(len(self.df), 4 * len(self.items))

    def test_custom_matrix_columns(self):
        for col in ("accuracy", "relevance", "latency_s", "cost_usd", "failed"):
            self.assertIn(col, self.df.columns)
        b = compare.leaderboard(self.df).set_index("model")
        self.assertEqual(b.loc["mock-good", "accuracy"], 1.0)
        self.assertEqual(b.loc["mock-good", "failure_rate"], 0.0)
        self.assertLess(b.loc["mock-ok", "accuracy"], b.loc["mock-good", "accuracy"])
        self.assertGreater(b.loc["mock-flaky", "failure_rate"], 0.0)
        self.assertGreater(b.loc["mock-slow", "latency_mean_s"], b.loc["mock-good", "latency_mean_s"])
        self.assertTrue((b["relevance"].dropna().between(0, 1)).all())

    def test_cost_is_calculated_from_tokens(self):
        ok = self.df[self.df["ok"]]
        expected = (ok["prompt_tokens"] * 1.0 + ok["completion_tokens"] * 2.0) / 1e6
        np.testing.assert_allclose(ok["cost_usd"].to_numpy(), expected.to_numpy())
        self.assertGreater(compare.leaderboard(self.df)["cost_total_usd"].sum(), 0)

    def test_failed_rows_count_as_wrong(self):
        failed = self.df[self.df["failed"] == 1]
        self.assertTrue(len(failed) > 0)
        self.assertTrue((failed["accuracy"] == 0).all())
        self.assertTrue(failed["relevance"].isna().all())

    def test_unknown_model_is_a_failure_not_a_crash(self):
        df = run_pipeline(self.items[:3], ["does-not-exist"], self.settings, self.client)
        self.assertEqual(df["failed"].sum(), 3)
        self.assertIn("404", df["error"].iloc[0])

    def test_storage_roundtrip(self):
        with tempfile.TemporaryDirectory() as t:
            d = storage.new_run_dir(Path(t))
            storage.save_frame(d, "custom", self.df)
            storage.save_meta(d, {"models": ["a"]})
            loaded = storage.load_run(d)
            self.assertEqual(len(loaded["custom"]), len(self.df))
            self.assertEqual(storage.list_runs(Path(t)), [d.name])

    def _synthetic_frameworks(self):
        rng = np.random.default_rng(0)
        ok = self.df[self.df["ok"]][["model", "id"]].copy()
        ragas, deep = ok.copy(), ok.copy()
        base = self.df[self.df["ok"]]["accuracy"].to_numpy()
        ragas["ragas_factual_correctness"] = np.clip(base + rng.normal(0, .1, len(ok)), 0, 1)
        ragas["ragas_answer_relevancy"] = rng.uniform(0.5, 1, len(ok))
        deep["deepeval_correctness"] = np.clip(base + rng.normal(0, .1, len(ok)), 0, 1)
        deep["deepeval_answer_relevancy"] = rng.uniform(0.5, 1, len(ok))
        deep["deepeval_error"] = ""
        return ragas, deep

    def test_framework_comparison_with_synthetic_scores(self):
        ragas, deep = self._synthetic_frameworks()
        merged = compare.merge_frameworks(self.df, ragas, deep)
        means = compare.framework_means(merged)
        self.assertEqual(set(means.columns) - {"model"},
                         {"accuracy", "ragas_factual_correctness", "deepeval_correctness",
                          "relevance", "ragas_answer_relevancy", "deepeval_answer_relevancy"})
        agree = compare.agreement_table(merged)
        row = agree[(agree["custom metric"] == "accuracy")
                    & (agree["compared with"] == "ragas_factual_correctness")].iloc[0]
        self.assertGreater(row["correlation"], 0.7)
        self.assertEqual(len(compare.rank_table(merged)), 4)
        self.assertEqual(compare.available_metrics(compare.merge_frameworks(self.df, None, None))["Correctness"],
                         ["accuracy"])

    def test_dashboard_renders_with_and_without_a_run(self):
        from streamlit.testing.v1 import AppTest

        app_path = str(ROOT / "app.py")
        old_env = {k: os.environ.get(k) for k in ("RESULTS_DIR", "OLLAMA_HOST")}
        os.environ["OLLAMA_HOST"] = self.host
        try:
            with tempfile.TemporaryDirectory() as t:
                os.environ["RESULTS_DIR"] = t
                at = AppTest.from_file(app_path, default_timeout=30)   # no saved runs yet
                at.run()
                self.assertFalse(at.exception)
                self.assertEqual(len(at.tabs), 5)

                d = storage.new_run_dir(Path(t))
                storage.save_frame(d, "custom", self.df)
                storage.save_meta(d, {"models": ["mock-good"], "n_questions": len(self.items)})
                ragas, deep = self._synthetic_frameworks()
                storage.save_frame(d, "ragas", ragas)
                storage.save_frame(d, "deepeval", deep)
                at = AppTest.from_file(app_path, default_timeout=30)
                at.run()
                self.assertFalse(at.exception)
                self.assertEqual(len(at.tabs), 5)
                html_blobs = " ".join(m.value for m in at.markdown)
                self.assertIn("Step 2 · Custom matrix", html_blobs)
                self.assertIn("Step 3 · RAGAS", html_blobs)
                self.assertIn("Step 4 · DeepEval", html_blobs)
        finally:
            for k, v in old_env.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v

    def test_how_it_works_is_shipped(self):
        self.assertTrue((ROOT / "HOW_IT_WORKS.md").read_text(encoding="utf-8").startswith("# How this dashboard works"))

    def test_ragas_wrappers_construct_without_validation_error(self):
        from evalkit.ragas_runner import build_ragas_models

        llm, emb = build_ragas_models(self.settings, "qwen3:8b", "mock-embed")
        self.assertIsNotNone(llm)
        self.assertIsNotNone(emb)

    def test_selecting_subset(self):
        sub = select(self.items, ["factual"], 3)
        self.assertEqual(len(sub), 3)
        self.assertTrue(all(i.category == "factual" for i in sub))


if __name__ == "__main__":
    unittest.main()

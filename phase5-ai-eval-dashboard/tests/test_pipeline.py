"""Run with:  python -m unittest discover -s tests -v      (no Ollama needed - uses a mock server)"""
import sys
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import mock_ollama  # noqa: E402
from evalkit import compare, storage  # noqa: E402
from evalkit.config import load_settings  # noqa: E402
from evalkit.dataset import load_dataset, select  # noqa: E402
from evalkit.metrics import accuracy_scores  # noqa: E402
from evalkit.ollama_client import OllamaClient  # noqa: E402
from evalkit.pipeline import run_pipeline  # noqa: E402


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
                               max_retries=1, warmup=True)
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

    def test_leaderboard_values(self):
        b = compare.leaderboard(self.df).set_index("model")
        self.assertEqual(b.loc["mock-good", "accuracy"], 1.0)
        self.assertEqual(b.loc["mock-good", "failure_rate"], 0.0)
        self.assertLess(b.loc["mock-ok", "accuracy"], b.loc["mock-good", "accuracy"])
        self.assertGreater(b.loc["mock-flaky", "failure_rate"], 0.0)
        self.assertGreater(b.loc["mock-flaky", "retry_rate"], 0.0)
        self.assertGreater(b.loc["mock-slow", "latency_mean_s"], b.loc["mock-good", "latency_mean_s"])
        self.assertNotIn("cost_total_usd", b.columns)
        self.assertTrue((b["relevance"].dropna().between(0, 1)).all())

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

    def test_framework_comparison_with_synthetic_scores(self):
        rng = np.random.default_rng(0)
        ok = self.df[self.df["ok"]][["model", "id"]].copy()
        ragas = ok.copy()
        deep = ok.copy()
        base = self.df[self.df["ok"]]["accuracy"].to_numpy()
        ragas["ragas_factual_correctness"] = np.clip(base + rng.normal(0, .1, len(ok)), 0, 1)
        ragas["ragas_answer_relevancy"] = rng.uniform(0.5, 1, len(ok))
        ragas["ragas_faithfulness"] = rng.uniform(0.5, 1, len(ok))
        ragas["ragas_semantic_similarity"] = rng.uniform(0.5, 1, len(ok))
        deep["deepeval_correctness"] = np.clip(base + rng.normal(0, .1, len(ok)), 0, 1)
        deep["deepeval_answer_relevancy"] = rng.uniform(0.5, 1, len(ok))
        deep["deepeval_faithfulness"] = rng.uniform(0.5, 1, len(ok))
        deep["deepeval_error"] = ""
        merged = compare.merge_frameworks(self.df, ragas, deep)
        means = compare.framework_means(merged)
        self.assertIn("ragas_factual_correctness", means.columns)
        agree = compare.agreement_table(merged)
        row = agree[(agree.A == "accuracy") & (agree.B == "ragas_factual_correctness")].iloc[0]
        self.assertGreater(row["pearson"], 0.7)        # synthetic scores track the custom accuracy
        self.assertEqual(len(compare.rank_table(merged)), 4)
        # custom-only still works
        self.assertEqual(compare.available_metrics(compare.merge_frameworks(self.df, None, None))["Correctness"],
                         ["accuracy"])
        scores = compare.overview_scores(compare.leaderboard(self.df))
        self.assertEqual(list(scores.columns), ["model", "Accuracy", "Relevance", "Reliability", "Speed"])
        self.assertTrue(scores.drop(columns="model").stack().between(0, 1).all())

    def test_streamlit_dashboard_renders(self):
        from streamlit.testing.v1 import AppTest

        app_path = Path(__file__).resolve().parent.parent / "app.py"
        at = AppTest.from_file(str(app_path), default_timeout=20)
        at.run()
        self.assertFalse(at.exception)
        self.assertEqual(len(at.tabs), 4)

    def test_ragas_wrappers_construct_without_validation_error(self):
        from evalkit.ragas_runner import build_ragas_models

        llm, emb = build_ragas_models(self.settings, "qwen2.5:7b", "mock-embed")
        self.assertIsNotNone(llm)
        self.assertIsNotNone(emb)

    def test_selecting_subset(self):
        sub = select(self.items, ["factual"], 3)
        self.assertEqual(len(sub), 3)
        self.assertTrue(all(i.category == "factual" for i in sub))


if __name__ == "__main__":
    unittest.main()

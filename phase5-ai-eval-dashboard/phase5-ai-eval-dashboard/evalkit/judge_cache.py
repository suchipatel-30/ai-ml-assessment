"""Tiny on-disk cache for judge scores, so identical (question, answer, reference) pairs are never judged twice.

With TEMPERATURE=0 and a fixed SEED the models give the same answers on a re-run, so a repeat run (or
"score this run" after a failed attempt) reuses the earlier RAGAS / DeepEval scores instead of calling the judge again.
"""
from __future__ import annotations

import hashlib
import json
import threading
from pathlib import Path


class JudgeCache:
    def __init__(self, results_dir: Path):
        self.path = Path(results_dir) / ".judge_cache.json"
        self._lock = threading.Lock()
        try:
            self._data = json.loads(self.path.read_text(encoding="utf-8"))
        except Exception:
            self._data = {}

    @staticmethod
    def key(kind: str, judge: str, question: str, answer: str, reference: str, extra: str = "") -> str:
        raw = "\x1f".join([kind, judge, extra, question, answer, reference])
        return hashlib.sha1(raw.encode("utf-8")).hexdigest()

    def get(self, key: str):
        with self._lock:
            return self._data.get(key)

    def put(self, key: str, scores: dict) -> None:
        with self._lock:
            self._data[key] = scores

    def save(self) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self._lock:
                self.path.write_text(json.dumps(self._data), encoding="utf-8")
        except Exception:
            pass  # the cache is only an optimisation

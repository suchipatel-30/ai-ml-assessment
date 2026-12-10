"""From-scratch custom metrics (no evaluation library).

accuracy   share of required facts (keyword groups) found in the answer; 0 if the word limit is broken
correct    1 when accuracy == 1.0 (strict pass / fail)
relevance  cosine(embedding(question), embedding(answer)) - does the answer address the question?
Latency, cost and failure rate are measured in pipeline.py from the actual Ollama calls.
"""
from __future__ import annotations

import re
from collections import Counter

import numpy as np

_STOP = set(
    "a an the is are was were be been being of in on at to for and or but with by from as that this it its "
    "into than then so such not no do does did has have had can could will would should may might about "
    "which who whom whose what when where why how there their they them he she his her you your we our i me my "
    "also only more most any each other between during after before over under up down out off if per "
    "context passage text information provided mention mentioned say says said state states stated know "
    "answer question".split()
)


def normalize(text: str) -> str:
    t = (text or "").lower()
    t = t.replace("\u2019", "'").replace("\u2018", "'").replace("\u201c", '"').replace("\u201d", '"')
    t = re.sub(r"(?<=\d),(?=\d{3}\b)", "", t)          # 68,000 -> 68000
    t = re.sub(r"[^a-z0-9:.'\s]", " ", t)               # keep letters, digits, : . '
    return re.sub(r"\s+", " ", t).strip()


def _alt_pattern(alt: str) -> str:
    a = re.escape(normalize(alt))
    if re.search(r"\d", a):   # numbers must match as whole numbers (230 must not match 2300 or 1.230)
        return rf"(?<![a-z0-9])(?<!\d\.){a}(?![a-z0-9]|\.\d)"
    return rf"(?<![a-z0-9]){a}"   # words may carry suffixes (cushion -> cushions)


def keyword_hit(answer_norm: str, group: str) -> bool:
    return any(re.search(_alt_pattern(alt), answer_norm) for alt in group.split("|") if alt.strip())


def accuracy_scores(answer: str, keywords: list[str], max_words: int | None = None) -> dict:
    ans = normalize(answer)
    hits = [keyword_hit(ans, g) for g in keywords]
    kw_score = sum(hits) / len(hits) if hits else 0.0
    within_limit = True if not max_words else len(answer.split()) <= max_words
    acc = kw_score if within_limit else 0.0
    return {"within_limit": within_limit, "accuracy": acc, "correct": int(acc == 1.0)}


def cosine(a, b) -> float:
    a, b = np.asarray(a, dtype=float), np.asarray(b, dtype=float)
    d = np.linalg.norm(a) * np.linalg.norm(b)
    return float(np.dot(a, b) / d) if d else 0.0


def _content(text: str) -> list[str]:
    toks = [t.strip(".:'") for t in normalize(text).split()]
    return [t for t in toks if t and t not in _STOP and len(t) > 1]


def lexical_cosine(a: str, b: str) -> float:
    """Fallback relevance when the embedding model is not available (word-overlap cosine)."""
    ca, cb = Counter(_content(a)), Counter(_content(b))
    if not ca or not cb:
        return 0.0
    dot = sum(ca[t] * cb[t] for t in ca)
    return dot / (np.sqrt(sum(v * v for v in ca.values())) * np.sqrt(sum(v * v for v in cb.values())))


def clip01(x: float) -> float:
    return float(min(1.0, max(0.0, x)))


def token_cost(prompt_tokens: int, completion_tokens: int, in_per_1m: float, out_per_1m: float) -> float:
    """Estimated USD cost of one request. 0 for local models unless prices are set in .env."""
    return (prompt_tokens * in_per_1m + completion_tokens * out_per_1m) / 1_000_000

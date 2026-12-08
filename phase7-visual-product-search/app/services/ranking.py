"""Pure relevance + ranking maths (numpy only) so it can be unit-tested and reasoned about in isolation.

Nothing here uses fixed 'score cut-offs'. Relevance is decided by
  * a noise floor learned from the catalogue itself (see calibration.py), and
  * a robust outlier test against the query's own background distribution over the whole catalogue.
The number of results is therefore whatever is genuinely relevant - 3 or 300.
"""
from __future__ import annotations

import math

import numpy as np


def sigmoid(x: float) -> float:
    if x >= 0:
        return 1.0 / (1.0 + math.exp(-x))
    e = math.exp(x)
    return e / (1.0 + e)


def match_prob(cos: float, scale: float, bias: float) -> float:
    """SigLIP is trained with a sigmoid loss: sigmoid(scale*cos+bias) is a calibrated 'these match' probability."""
    return sigmoid(scale * cos + bias)


def rrf(rank_lists: list[list[int]], k: int = 60) -> list[tuple[int, float]]:
    """Reciprocal Rank Fusion: merge ranked lists (look, meaning, behaviour, keywords ...) without hand-tuned weights.
    A signal with no data simply contributes nothing, so the blend adapts by itself."""
    scores: dict[int, float] = {}
    for lst in rank_lists:
        for rank, pid in enumerate(lst):
            scores[pid] = scores.get(pid, 0.0) + 1.0 / (k + rank + 1)
    return sorted(scores.items(), key=lambda kv: kv[1], reverse=True)


def mmr(relevance: np.ndarray, sim: np.ndarray, k: int, lam: float = 0.75) -> list[int]:
    """Maximal Marginal Relevance: choose items that are relevant AND not redundant with those already chosen.
    Variety comes from embedding distance, never from category labels."""
    n = len(relevance)
    if n == 0:
        return []
    rel = (relevance - relevance.min()) / max(float(np.ptp(relevance)), 1e-9)
    chosen: list[int] = []
    remaining = list(range(n))
    while remaining and len(chosen) < k:
        if not chosen:
            best = max(remaining, key=lambda i: rel[i])
        else:
            best = max(remaining, key=lambda i: lam * rel[i] - (1 - lam) * max(sim[i][j] for j in chosen))
        chosen.append(best)
        remaining.remove(best)
    return chosen


def outliers(values: dict[int, float], floor: float, z_min: float) -> set[int]:
    """Ids whose score is above the noise floor AND a robust outlier (median/MAD z-score) among all scores."""
    if not values:
        return set()
    arr = np.array(list(values.values()))
    med = float(np.median(arr))
    mad = float(np.median(np.abs(arr - med))) * 1.4826
    return {pid for pid, c in values.items() if c >= floor and (c - med) / max(mad, 1e-6) >= z_min}


def adaptive_text_hits(
    sem_cos: dict[int, float],      # product_id -> cosine(query, product text meaning)       (sentence model)
    img_cos: dict[int, float],      # product_id -> cosine(query, best product image)          (SigLIP text->image)
    lexical_ids: set[int],          # products whose name/description/category contain every keyword
    *, floor_sem: float, floor_img: float, z_min: float,
) -> list[tuple[int, float]]:
    """Every product that is relevant by meaning, by look, or by keyword - ranked by agreement between the signals."""
    sem_ok = outliers(sem_cos, floor_sem, z_min)
    img_ok = outliers(img_cos, floor_img, z_min)
    lex = sorted(lexical_ids, key=lambda p: -sem_cos.get(p, 0.0))
    lists = [sorted(sem_ok, key=lambda p: -sem_cos[p]), sorted(img_ok, key=lambda p: -img_cos[p]), lex]
    return rrf(lists)


def thresholds_from_embeddings(E: np.ndarray, sub_group: np.ndarray, cat_group: np.ndarray, neg_percentile: float = 95.0):
    """Learn image-search thresholds from the catalogue.
    tau_related = what only (100-p)% of UNRELATED pairs (different category) reach;
    tau_match   = typical similarity between products of the SAME sub-category."""
    E = E / np.clip(np.linalg.norm(E, axis=1, keepdims=True), 1e-12, None)
    S = E @ E.T
    upper = np.triu(np.ones_like(S, dtype=bool), k=1)
    same = S[upper & (sub_group[:, None] == sub_group[None, :])]
    diff = S[upper & (cat_group[:, None] != cat_group[None, :])]
    if len(same) < 10 or len(diff) < 10:
        return None
    tau_related = float(np.percentile(diff, neg_percentile))
    return tau_related, max(float(np.median(same)), tau_related)


def adaptive_image_hits(
    img_cos: dict[int, float], txt_cos: dict[int, float], scale: float, bias: float, *,
    tau_related: float, tau_match: float, i2t_min: float, z_min: float = 3.0,
) -> list[tuple[int, float, str]]:
    """Relevant = above the calibrated 'unrelated' level AND a statistical outlier vs the catalogue background.
    Tier 'match' = as similar as same-type products usually are; 'related' = relevant but looser."""
    out: dict[int, tuple[float, str]] = {}
    ok = outliers(img_cos, tau_related, z_min)
    for pid in ok:
        out[pid] = (img_cos[pid], "match" if img_cos[pid] >= tau_match else "related")
    for pid, c in txt_cos.items():          # the photo also matches the product's name/description
        p = match_prob(c, scale, bias)
        if p >= i2t_min and pid not in out:
            out[pid] = (p, "related")
    ranked = sorted(out.items(), key=lambda kv: (kv[1][1] != "match", -kv[1][0]))
    return [(pid, s, t) for pid, (s, t) in ranked]

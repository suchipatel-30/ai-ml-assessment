"""Pure helpers for the gift advisor (no DB / network) - unit-tested.

Pipeline:  LLM#1 understand (JSON)  ->  retrieve candidates (hybrid search + rank fusion + budget)
           ->  LLM#2 pick best 5 with reasons (JSON)  ->  validate against candidates  ->  fill/diversify.
The LLM never invents products: only ids from the retrieved candidate list are accepted.
"""
from __future__ import annotations

INTENT_SCHEMA = {
    "type": "object",
    "properties": {
        "ready": {"type": "boolean"},
        "question": {"type": "string"},
        "recipient": {"type": "string"},
        "occasion": {"type": "string"},
        "interests": {"type": "array", "items": {"type": "string"}},
        "budget_min": {"type": "number"},
        "budget_max": {"type": "number"},
        "currency": {"type": "string", "enum": ["USD", "INR", "unknown"]},
        "queries": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["ready", "question", "recipient", "interests", "currency", "queries"],
}

PICKS_SCHEMA = {
    "type": "object",
    "properties": {
        "message": {"type": "string"},
        "picks": {"type": "array", "maxItems": 5, "items": {
            "type": "object",
            "properties": {"id": {"type": "integer"}, "reason": {"type": "string"}},
            "required": ["id", "reason"]}},
    },
    "required": ["message", "picks"],
}


def _clean_list(v, limit: int, max_len: int = 60) -> list[str]:
    if not isinstance(v, list):
        return []
    out = []
    for x in v:
        if isinstance(x, str) and x.strip() and x.strip().lower() not in (y.lower() for y in out):
            out.append(x.strip()[:max_len])
    return out[:limit]


def to_usd(amount, currency: str, inr_per_usd: float) -> float | None:
    try:
        a = float(amount)
    except (TypeError, ValueError):
        return None
    if a <= 0:
        return None  # 0 means "not given"
    return a / inr_per_usd if currency == "INR" else a


def normalize_intent(raw: dict, user_turns: int, last_user_text: str, inr_per_usd: float = 85.0) -> dict:
    """Sanitise the LLM output and enforce guard rails (never loop on questions)."""
    raw = raw if isinstance(raw, dict) else {}
    interests = _clean_list(raw.get("interests"), 6)
    queries = _clean_list(raw.get("queries"), 6, 80)
    question = str(raw.get("question") or "").strip()[:300]
    currency = raw.get("currency") if raw.get("currency") in ("USD", "INR") else "unknown"
    bmin = to_usd(raw.get("budget_min"), currency, inr_per_usd)
    bmax = to_usd(raw.get("budget_max"), currency, inr_per_usd)
    if bmin and bmax and bmin > bmax:
        bmin, bmax = bmax, bmin

    ready = bool(raw.get("ready"))
    if not ready and (not question or user_turns >= 2):
        ready = True                      # at most one clarifying round
    if ready and not queries:
        queries = interests or [last_user_text.strip()[:80]]
    return {"ready": ready, "question": question or "Who is the gift for, and what do they enjoy?",
            "recipient": str(raw.get("recipient") or "").strip()[:60], "occasion": str(raw.get("occasion") or "").strip()[:60],
            "interests": interests, "queries": queries, "budget_min": bmin, "budget_max": bmax}


from app.services.ranking import rrf as fuse_rankings  # noqa: E402  (Reciprocal Rank Fusion)


def within_budget(price, bmin: float | None, bmax: float | None) -> bool:
    if price is None:
        return True
    p = float(price)
    if bmax is not None and p > bmax * 1.05:
        return False
    if bmin is not None and p < bmin * 0.5:
        return False
    return True


def validate_picks(raw: dict, candidate_ids: set[int], limit: int = 5) -> list[tuple[int, str]]:
    picks, seen = [], set()
    items = raw.get("picks") if isinstance(raw, dict) else None
    for it in items if isinstance(items, list) else []:
        try:
            pid = int(it.get("id"))
        except (TypeError, ValueError, AttributeError):
            continue
        if pid in candidate_ids and pid not in seen:
            seen.add(pid)
            picks.append((pid, str(it.get("reason") or "").strip()[:200]))
    return picks[:limit]


def fill_picks(picks: list[tuple[int, str]], fused_order: list[int], category_of: dict[int, int],
               limit: int = 5, per_category: int = 2) -> list[tuple[int, str]]:
    """Top up to `limit` from the fused ranking, keeping the basket varied (max `per_category` per category)."""
    out = list(picks)
    chosen = {pid for pid, _ in out}
    counts: dict[int, int] = {}
    for pid, _ in out:
        counts[category_of.get(pid, -1)] = counts.get(category_of.get(pid, -1), 0) + 1
    for pid in fused_order:
        if len(out) >= limit:
            break
        c = category_of.get(pid, -1)
        if pid in chosen or counts.get(c, 0) >= per_category:
            continue
        out.append((pid, ""))
        chosen.add(pid)
        counts[c] = counts.get(c, 0) + 1
    return out[:limit]

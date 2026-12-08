from app.services import gift_logic as gl


def test_normalize_intent_converts_inr_and_cleans():
    raw = {"ready": True, "question": "", "recipient": "mother", "interests": ["cooking", "Cooking", "gardening"],
           "budget_min": 0, "budget_max": 8500, "currency": "INR", "queries": ["kitchen set", "", "plant pot"]}
    it = gl.normalize_intent(raw, 1, "gift for mom", inr_per_usd=85)
    assert it["budget_max"] == 100 and it["budget_min"] is None
    assert it["interests"] == ["cooking", "gardening"] and it["queries"] == ["kitchen set", "plant pot"]


def test_asks_once_then_proceeds():
    raw = {"ready": False, "question": "What does she like?", "recipient": "mother", "interests": [], "currency": "unknown", "queries": []}
    assert gl.normalize_intent(raw, 1, "gift for mom")["ready"] is False
    second = gl.normalize_intent(raw, 2, "she likes tea")          # never loop on questions
    assert second["ready"] is True and second["queries"] == ["she likes tea"]


def test_garbage_llm_output_is_safe():
    it = gl.normalize_intent("nonsense", 1, "birthday gift")
    assert it["ready"] is True and it["queries"] == ["birthday gift"]


def test_rrf_prefers_items_found_by_several_signals():
    fused = gl.fuse_rankings([[1, 2, 3], [3, 4], [3, 1]])
    assert fused[0][0] == 3


def test_budget_filter():
    assert gl.within_budget(None, None, 50) and gl.within_budget(40, None, 50)
    assert not gl.within_budget(80, None, 50) and not gl.within_budget(5, 100, None)


def test_picks_cannot_hallucinate_ids_and_are_topped_up_with_variety():
    out = {"picks": [{"id": 1, "reason": "nice"}, {"id": 999, "reason": "fake"}, {"id": 1, "reason": "dup"}, {"id": "2", "reason": "ok"}]}
    picks = gl.validate_picks(out, {1, 2, 3, 4, 5, 6, 7})
    assert [p for p, _ in picks] == [1, 2]
    cat = {1: 10, 2: 10, 3: 10, 4: 11, 5: 12, 6: 13, 7: 10}
    filled = gl.fill_picks(picks, [1, 2, 3, 4, 5, 6, 7], cat)
    ids = [p for p, _ in filled]
    assert len(ids) == 5 and ids.count(3) == 0 and sum(cat[i] == 10 for i in ids) <= 2

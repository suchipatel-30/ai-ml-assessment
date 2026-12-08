import numpy as np

from app.services.ranking import (adaptive_image_hits, adaptive_text_hits, match_prob, mmr, outliers, rrf, sigmoid,
                                  thresholds_from_embeddings)

SCALE, BIAS = 110.0, -13.0   # typical SigLIP values
rng = np.random.default_rng(0)


def _background(n=100, mean=0.10, sd=0.02, start=1000):
    return {start + i: float(mean + sd * rng.standard_normal()) for i in range(n)}


def test_sigmoid_and_probability():
    assert sigmoid(100) > 0.999 and sigmoid(-100) < 1e-6
    assert match_prob(0.2, SCALE, BIAS) > 0.9 > match_prob(0.05, SCALE, BIAS)


def test_outliers_need_floor_and_statistical_surprise():
    vals = _background()
    vals[1], vals[2] = 0.55, 0.50
    assert outliers(vals, floor=0.30, z_min=3) == {1, 2}
    assert outliers(vals, floor=0.52, z_min=3) == {1}          # noise floor removes the weaker one
    assert outliers({i: 0.2 + 0.001 * i for i in range(50)}, floor=0.30, z_min=3) == set()


def test_text_search_returns_every_relevant_item_no_fixed_cap():
    sem = _background(200)
    relevant = {i: 0.55 + 0.001 * i for i in range(60)}         # 60 relevant products
    sem.update(relevant)
    out = adaptive_text_hits(sem, {}, set(), floor_sem=0.30, floor_img=0.20, z_min=3)
    assert len(out) == 60 and {p for p, _ in out} == set(relevant)


def test_gibberish_query_returns_nothing():
    sem, img = _background(150, 0.08), _background(150, 0.05)
    sem[1] = 0.22                                                 # best a meaningless query reaches < learned noise floor
    assert adaptive_text_hits(sem, img, set(), floor_sem=0.30, floor_img=0.20, z_min=3) == []


def test_text_search_combines_meaning_look_and_keywords():
    sem, img = _background(150), _background(150, 0.05)
    sem[1] = 0.6                                                  # found by meaning
    img[2] = 0.35                                                 # found by look only
    out = adaptive_text_hits(sem, img, {3}, floor_sem=0.30, floor_img=0.20, z_min=3)
    assert {p for p, _ in out} == {1, 2, 3}


def test_agreement_between_signals_ranks_higher():
    sem, img = _background(150), _background(150, 0.05)
    sem[1] = sem[2] = 0.6
    img[1] = 0.4
    ids = [p for p, _ in adaptive_text_hits(sem, img, set(), floor_sem=0.30, floor_img=0.20, z_min=3)]
    assert ids[0] == 1


def test_mmr_avoids_redundant_items_without_using_categories():
    rel = np.array([1.0, 0.95, 0.6, 0.1])
    sim = np.array([[1, .99, .2, .1], [.99, 1, .2, .1], [.2, .2, 1, .1], [.1, .1, .1, 1]])
    assert mmr(rel, sim, 2, 0.6) == [0, 2]
    assert mmr(rel, sim, 2, 1.0) == [0, 1]
    assert mmr(np.array([]), np.zeros((0, 0)), 3) == []


def test_rrf_blend_adapts_when_a_signal_is_missing():
    assert [p for p, _ in rrf([[1, 2, 3], [3, 1, 2], [4, 1]])][0] == 1
    assert [p for p, _ in rrf([[1, 2], []])] == [1, 2]


def test_thresholds_learned_from_catalogue():
    centers = rng.normal(size=(6, 32))
    E = np.vstack([c + 0.25 * rng.normal(size=(12, 32)) for c in centers])
    rel, match = thresholds_from_embeddings(E, np.repeat(np.arange(6), 12), np.repeat(np.arange(3), 24), 95)
    assert match >= rel and rel < 0.6 < match


def test_adaptive_image_hits_tiers_and_rejects_noise():
    img = {i: 0.30 + 0.01 * (i % 5) for i in range(100, 160)}
    img.update({1: 0.92, 2: 0.72})
    out = adaptive_image_hits(img, {}, SCALE, BIAS, tau_related=0.60, tau_match=0.80, i2t_min=0.6)
    assert [(p, t) for p, _, t in out] == [(1, "match"), (2, "related")]
    assert adaptive_image_hits({i: 0.3 + 0.002 * i for i in range(50)}, {}, SCALE, BIAS, tau_related=0.60, tau_match=0.80, i2t_min=0.6) == []


def test_image_search_has_no_result_cap():
    img = _background(100, 0.2, 0.02)
    img.update({i: 0.9 for i in range(40)})
    assert len(adaptive_image_hits(img, {}, SCALE, BIAS, tau_related=0.6, tau_match=0.8, i2t_min=0.6)) == 40

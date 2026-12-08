"""Behaviour-based recommender (no category rules, no hand-tuned weights).

Signals
  * look      - nearest products by SigLIP image embedding        (content)
  * meaning   - nearest products by sentence embedding of the text (content)
  * behaviour - item-item co-occurrence: what OTHER users who touched these products also touched, normalised by
                popularity (collaborative filtering). Empty while there is little data, then it simply contributes nothing.
The ranked lists are merged with Reciprocal Rank Fusion (parameter-free), then re-ranked with MMR so the final row is
relevant yet not redundant. Categories are never used to filter or boost: variety comes from embedding distance.

User profile = time-decayed weighted mean of the vectors of products they OPENED (1.0) and the top hits of their SEARCHES (0.5).
"""
from __future__ import annotations

import datetime as dt
import math
from dataclasses import dataclass

import numpy as np
from sqlalchemy import func, select
from sqlalchemy.orm import Session, aliased, selectinload

from app.config import settings
from app.models import Product, SearchLog, User, UserCategoryScore, UserInteraction
from app.services.ranking import mmr, rrf

KIND_WEIGHT = {"view": 1.0, "search": 0.5}
_LOAD = (selectinload(Product.images), selectinload(Product.category), selectinload(Product.subcategory))


# ---------------------------------------------------------------- onboarding preferences (cold start only)
def set_preferences(db: Session, user: User, category_ids: list[int]) -> None:
    from app.models import Category
    valid = set(db.execute(select(Category.id).where(Category.id.in_(category_ids))).scalars()) if category_ids else set()
    rows = {r.category_id: r for r in db.execute(select(UserCategoryScore).where(UserCategoryScore.user_id == user.id)).scalars()}
    for cid in valid:
        if cid in rows:
            rows[cid].selected = True
        else:
            db.add(UserCategoryScore(user_id=user.id, category_id=cid, score=1.0, selected=True))
    for cid, row in rows.items():
        if cid not in valid:
            row.selected = False
    user.onboarding_completed = True
    db.commit()


# ---------------------------------------------------------------- behaviour log
def record(db: Session, user: User, product_ids: list[int], kind: str) -> None:
    ids = list(dict.fromkeys(product_ids))
    if not ids:
        return
    for pid in ids:
        db.add(UserInteraction(user_id=user.id, product_id=pid, kind=kind, weight=KIND_WEIGHT[kind]))
    db.commit()


# ---------------------------------------------------------------- candidate generation
def _content_lists(db: Session, cover, sem, exclude: set[int], n: int) -> list[list[int]]:
    lists = []
    for col, vec in ((Product.cover_embedding, cover), (Product.semantic_embedding, sem)):
        if vec is None:
            continue
        stmt = select(Product.id).where(Product.is_active.is_(True), col.is_not(None))
        if exclude:
            stmt = stmt.where(Product.id.not_in(list(exclude)))
        lists.append(list(db.execute(stmt.order_by(col.cosine_distance(vec)).limit(n)).scalars()))
    return lists


def _cooccurrence(db: Session, anchors: set[int], exclude: set[int], n: int, skip_user: int | None = None) -> list[int]:
    """Items that other users interacted with alongside the anchors, normalised by item popularity."""
    if not anchors:
        return []
    ui1, ui2 = aliased(UserInteraction), aliased(UserInteraction)
    co = func.count(func.distinct(ui2.user_id))
    stmt = (select(ui2.product_id, co).join(ui1, ui1.user_id == ui2.user_id)
            .where(ui1.product_id.in_(list(anchors)), ui2.product_id.not_in(list(anchors | exclude))).group_by(ui2.product_id))
    if skip_user:
        stmt = stmt.where(ui2.user_id != skip_user)
    rows = db.execute(stmt.order_by(co.desc()).limit(n * 2)).all()
    if not rows:
        return []
    ids = [pid for pid, _ in rows]
    pop = dict(db.execute(select(UserInteraction.product_id, func.count(func.distinct(UserInteraction.user_id)))
                          .where(UserInteraction.product_id.in_(ids)).group_by(UserInteraction.product_id)).all())
    scored = sorted(((pid, c / math.sqrt(max(pop.get(pid, 1), 1))) for pid, c in rows), key=lambda x: -x[1])
    return [pid for pid, _ in scored][:n]


def _rank(db: Session, vecs: list[tuple], anchors: set[int], exclude: set[int], limit: int, skip_user: int | None = None) -> list[Product]:
    """vecs = [(image_vector, text_vector), ...] - one pair per profile (e.g. short-term and long-term taste)."""
    skip = set(exclude) | set(anchors)
    lists = [lst for cover, sem in vecs for lst in _content_lists(db, cover, sem, skip, n=max(60, limit * 6))]
    cf = _cooccurrence(db, set(anchors), skip, n=max(40, limit * 4), skip_user=skip_user)
    if cf:
        lists.append(cf)
    fused = rrf(lists)[: limit * 5]
    if not fused:
        return []
    emb = {pid: e for pid, e in db.execute(select(Product.id, Product.cover_embedding).where(
        Product.id.in_([i for i, _ in fused]), Product.is_active.is_(True))).all()}
    fused = [(i, s) for i, s in fused if i in emb]
    if not fused:
        return []
    M = np.stack([np.asarray(emb[i]) if emb[i] is not None else np.zeros(settings.embed_dim) for i, _ in fused]).astype(np.float32)
    M /= np.clip(np.linalg.norm(M, axis=1, keepdims=True), 1e-9, None)
    order = mmr(np.array([s for _, s in fused]), M @ M.T, limit, settings.rec_mmr_lambda)
    ids = [fused[i][0] for i in order]
    prods = {p.id: p for p in db.execute(select(Product).where(Product.id.in_(ids)).options(*_LOAD)).scalars()}
    return [prods[i] for i in ids if i in prods]


def similar_to(db: Session, product: Product, limit: int = 8, exclude: set[int] | None = None) -> list[Product]:
    """Products that look alike, read alike, or are interacted with together - across ALL categories."""
    return _rank(db, [(product.cover_embedding, product.semantic_embedding)], {product.id}, set(exclude or ()), limit)


# ---------------------------------------------------------------- user profile
@dataclass
class Profile:
    cover: np.ndarray | None
    sem: np.ndarray | None
    seen: set[int]


def _norm(v: np.ndarray | None):
    if v is None:
        return None
    n = np.linalg.norm(v)
    return (v / n).astype(np.float32) if n > 1e-9 else None


def build_profile(db: Session, user: User, limit: int = 80, half_life: float | None = None) -> Profile | None:
    """Time-decayed weighted mean of the vectors of what the user opened/searched. half_life=None -> no decay."""
    rows = db.execute(select(UserInteraction.product_id, UserInteraction.weight, UserInteraction.created_at)
                      .where(UserInteraction.user_id == user.id)
                      .order_by(UserInteraction.created_at.desc()).limit(limit)).all()
    if not rows:
        return None
    now = dt.datetime.now(dt.timezone.utc)
    weights: dict[int, float] = {}
    for pid, w, ts in rows:
        age_h = max((now - ts).total_seconds() / 3600.0, 0.0)
        weights[pid] = weights.get(pid, 0.0) + w * (0.5 ** (age_h / half_life) if half_life else 1.0)
    cover_sum = sem_sum = None
    for pid, cov, sem in db.execute(select(Product.id, Product.cover_embedding, Product.semantic_embedding)
                                    .where(Product.id.in_(list(weights)), Product.is_active.is_(True))).all():
        if cov is not None:
            cover_sum = weights[pid] * np.asarray(cov) if cover_sum is None else cover_sum + weights[pid] * np.asarray(cov)
        if sem is not None:
            sem_sum = weights[pid] * np.asarray(sem) if sem_sum is None else sem_sum + weights[pid] * np.asarray(sem)
    return Profile(_norm(cover_sum), _norm(sem_sum), set(weights))


# ---------------------------------------------------------------- home feed
def _last_viewed(db: Session, user: User, n: int) -> list[Product]:
    ids = db.execute(select(UserInteraction.product_id).where(UserInteraction.user_id == user.id, UserInteraction.kind == "view")
                     .group_by(UserInteraction.product_id).order_by(func.max(UserInteraction.created_at).desc()).limit(n)).scalars().all()
    if not ids:
        return []
    by_id = {p.id: p for p in db.execute(select(Product).where(Product.id.in_(ids), Product.is_active.is_(True)).options(*_LOAD)).scalars()}
    return [by_id[i] for i in ids if i in by_id]


def _trending(db: Session, exclude: set[int], limit: int) -> list[Product]:
    since = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=14)
    ids = db.execute(select(UserInteraction.product_id).where(UserInteraction.created_at >= since)
                     .group_by(UserInteraction.product_id).order_by(func.count().desc()).limit(limit * 2)).scalars().all()
    ids = [i for i in ids if i not in exclude][:limit]
    if not ids:
        return []
    by_id = {p.id: p for p in db.execute(select(Product).where(Product.id.in_(ids), Product.is_active.is_(True)).options(*_LOAD)).scalars()}
    return [by_id[i] for i in ids if i in by_id]


def _new_arrivals(db: Session, limit: int, category_id: int | None = None) -> list[Product]:
    stmt = select(Product).where(Product.is_active.is_(True)).options(*_LOAD)
    if category_id:
        stmt = stmt.where(Product.category_id == category_id)
    return list(db.execute(stmt.order_by(Product.created_at.desc(), Product.id.desc()).limit(limit)).scalars())


def home_feed(db: Session, user: User, per_row: int = 8) -> list[dict]:
    rows: list[dict] = []
    shown: set[int] = set()

    def add(key: str, title: str, products: list[Product]) -> None:
        products = [p for p in products if p.id not in shown][:per_row]
        if products:
            rows.append({"key": key, "title": title, "products": products})
            shown.update(p.id for p in products)

    profile = build_profile(db, user, 80, settings.rec_half_life_hours)       # long-term taste (decays slowly)
    if profile:
        session = build_profile(db, user, settings.rec_session_size)           # what you are looking at right now
        vecs = [(profile.cover, profile.sem)] + ([(session.cover, session.sem)] if session else [])
        add("activity", "Recommended based on your activity",
            _rank(db, vecs, set(profile.seen), set(profile.seen), per_row, skip_user=user.id))

        for anchor in _last_viewed(db, user, 2):
            add(f"viewed-{anchor.id}", f"Because you viewed {anchor.name}", similar_to(db, anchor, per_row + 4, exclude=profile.seen))

        last = db.execute(select(SearchLog).where(SearchLog.user_id == user.id, SearchLog.result_count > 0)
                          .order_by(SearchLog.id.desc()).limit(1)).scalar_one_or_none()
        hit = db.execute(select(UserInteraction.product_id).where(UserInteraction.user_id == user.id, UserInteraction.kind == "search")
                         .order_by(UserInteraction.created_at.desc()).limit(1)).scalar_one_or_none()
        if last and hit:
            anchor = db.execute(select(Product).where(Product.id == hit).options(*_LOAD)).scalar_one_or_none()
            if anchor:
                label = f"“{last.query_text}”" if last.query_text else "a photo"
                add("searched", f"Because you searched {label}", similar_to(db, anchor, per_row + 4, exclude=profile.seen))

        add("trending", "Trending now", _trending(db, profile.seen, per_row))

    if not rows:  # cold start: categories ticked at sign-up, otherwise newest products
        cats = db.execute(select(UserCategoryScore).where(UserCategoryScore.user_id == user.id, UserCategoryScore.selected.is_(True))
                          .options(selectinload(UserCategoryScore.category)).limit(3)).scalars().all()
        for c in cats:
            add(f"new-{c.category_id}", f"New in {c.category.name}", _new_arrivals(db, per_row, c.category_id))
        if not rows:
            add("new", "New arrivals", _new_arrivals(db, per_row * 2))
    return rows

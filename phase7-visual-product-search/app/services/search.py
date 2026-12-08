"""Hybrid search. Returns EVERY relevant product (no fixed result cap): relevance is decided by calibrated floors + outlier tests."""
import re

import numpy as np
from sqlalchemy import func, or_, select, text
from sqlalchemy.orm import Session, selectinload

from app.config import settings
from app.models import Category, Product, ProductImage, SubCategory
from app.services import calibration, ranking
from app.services.embedding import embedder
from app.services.semantic import semantic

STOP = {"a", "an", "the", "for", "of", "and", "or", "with", "in", "on", "to", "me", "my", "i", "is", "are", "some", "show", "want", "need"}


def _pool(db: Session) -> int:
    """Scan the whole catalogue (up to the pgvector HNSW limit) so the background statistics are meaningful."""
    n = db.scalar(select(func.count(ProductImage.id))) or 0
    return min(settings.search_pool_cap, max(n, 50))


def _tune_hnsw(db: Session, n: int) -> None:
    db.execute(text(f"SET LOCAL hnsw.ef_search = {min(max(n, 40), 1000)}"))


def _best_image_cosines(db: Session, vec: np.ndarray, limit: int) -> dict[int, float]:
    _tune_hnsw(db, limit)
    dist = ProductImage.embedding.cosine_distance(vec)
    stmt = (select(ProductImage.product_id, dist.label("d")).join(Product, Product.id == ProductImage.product_id)
            .where(Product.is_active.is_(True)).order_by(dist).limit(limit))
    best: dict[int, float] = {}
    for pid, d in db.execute(stmt).all():
        best[pid] = max(best.get(pid, -1.0), 1.0 - float(d))
    return best


def _siglip_text_cosines(db: Session, vec: np.ndarray, limit: int) -> dict[int, float]:
    _tune_hnsw(db, limit)
    dist = Product.text_embedding.cosine_distance(vec)
    stmt = select(Product.id, dist.label("d")).where(Product.is_active.is_(True), Product.text_embedding.is_not(None)).order_by(dist).limit(limit)
    return {pid: 1.0 - float(d) for pid, d in db.execute(stmt).all()}


def _semantic_cosines(db: Session, vec: np.ndarray, limit: int) -> dict[int, float]:
    _tune_hnsw(db, limit)
    dist = Product.semantic_embedding.cosine_distance(vec)
    stmt = select(Product.id, dist.label("d")).where(Product.is_active.is_(True), Product.semantic_embedding.is_not(None)).order_by(dist).limit(limit)
    return {pid: 1.0 - float(d) for pid, d in db.execute(stmt).all()}


def _stem(t: str) -> str:
    """Tiny plural stemmer: clothes->cloth, shoes->shoe, watches->watch, dresses->dress."""
    if t.endswith("ies") and len(t) > 4:
        return t[:-3] + "y"
    if t.endswith("es") and len(t) > 5:
        return t[:-2]
    if t.endswith("s") and len(t) > 3:
        return t[:-1]
    return t


def _lexical_ids(db: Session, query: str) -> set[int]:
    """Every keyword must appear (word-prefix match) in the product name, description, category or sub-category."""
    tokens = [t for t in re.findall(r"\w+", query.lower()) if len(t) > 1 and t not in STOP]
    if not tokens:
        return set()
    stmt = (select(Product.id).join(Category, Category.id == Product.category_id)
            .outerjoin(SubCategory, SubCategory.id == Product.subcategory_id).where(Product.is_active.is_(True)))
    for t in tokens:
        stem = _stem(t)
        pat = (r"\m" if len(stem) <= 3 else "") + re.escape(stem)
        stmt = stmt.where(or_(Product.name.op("~*")(pat), Product.description.op("~*")(pat),
                              Category.name.op("~*")(pat), SubCategory.name.op("~*")(pat)))
    return set(db.execute(stmt).scalars())


def _load(db: Session, ranked: list[tuple[int, float]]) -> list[tuple[Product, float]]:
    if not ranked:
        return []
    prods = {p.id: p for p in db.execute(select(Product).where(Product.id.in_([pid for pid, _ in ranked])).options(
        selectinload(Product.images), selectinload(Product.category), selectinload(Product.subcategory))).scalars()}
    return [(prods[pid], s) for pid, s in ranked if pid in prods]


# ---------------------------------------------------------------- text
def embed_query(q: str) -> tuple[np.ndarray, np.ndarray]:
    """(sentence-model vector for meaning, prompt-templated SigLIP vector for text->image)."""
    return semantic.embed([q])[0], embedder.embed_texts([settings.text_template.format(q)])[0]


def relevant_for_text(db: Session, query: str, v_sem: np.ndarray, v_img: np.ndarray) -> list[tuple[int, float]]:
    """All products relevant to a text query, best first. Also used by the gift advisor."""
    floors = calibration.text_floors(db)
    pool = _pool(db)
    return ranking.adaptive_text_hits(
        _semantic_cosines(db, v_sem, pool), _best_image_cosines(db, v_img, pool), _lexical_ids(db, query),
        floor_sem=floors.sem, floor_img=floors.img, z_min=settings.relevance_z_min)


def search_by_text(db: Session, query: str) -> list[tuple[Product, float]]:
    v_sem, v_img = embed_query(query)
    return _load(db, relevant_for_text(db, query, v_sem, v_img))


# ---------------------------------------------------------------- image
def search_by_image(db: Session, query_vec: np.ndarray):
    """-> ([(product, score)], {product_id: 'match'|'related'}). Confirmed matches also pull in their look-alikes (Rocchio)."""
    cal = calibration.get(db)
    pool = _pool(db)
    img = _best_image_cosines(db, query_vec, pool)
    hits = ranking.adaptive_image_hits(
        img, _siglip_text_cosines(db, query_vec, pool), embedder.logit_scale, embedder.logit_bias,
        tau_related=cal.tau_related, tau_match=cal.tau_match, i2t_min=settings.image_text_min_prob, z_min=settings.relevance_z_min)
    if hits:
        seeds = [pid for pid, _, t in hits if t == "match"][:3] or [pid for pid, _, _ in hits][:3]
        covers = [np.asarray(c) for (c,) in db.execute(select(Product.cover_embedding).where(Product.id.in_(seeds), Product.cover_embedding.is_not(None))).all()]
        if covers:
            q2 = query_vec + settings.rocchio_beta * np.mean(covers, axis=0)
            q2 = (q2 / max(np.linalg.norm(q2), 1e-12)).astype(np.float32)
            have = {pid for pid, _, _ in hits}
            hits += [(pid, c, "related") for pid, c in sorted(_best_image_cosines(db, q2, pool).items(), key=lambda x: -x[1])
                     if pid not in have and c >= cal.tau_match]
        hits.sort(key=lambda h: (h[2] != "match", -h[1]))
    return _load(db, [(pid, s) for pid, s, _ in hits]), {pid: t for pid, _, t in hits}


# ---------------------------------------------------------------- filters + diagnostics
def apply_filters(hits: list[tuple[Product, float]], category_id: int | None = None, subcategory_id: int | None = None,
                  min_price: float | None = None, max_price: float | None = None) -> list[tuple[Product, float]]:
    out = []
    for p, sc in hits:
        if category_id and p.category_id != category_id:
            continue
        if subcategory_id and p.subcategory_id != subcategory_id:
            continue
        if min_price is not None and (p.price is None or float(p.price) < min_price):
            continue
        if max_price is not None and (p.price is None or float(p.price) > max_price):
            continue
        out.append((p, sc))
    return out


def debug_text_search(db: Session, query: str, top: int = 20) -> dict:
    """Admin diagnostics: raw similarities and the learned floors behind a text query."""
    v_sem, v_img = embed_query(query)
    floors, pool = calibration.text_floors(db), _pool(db)
    sem, img, lex = _semantic_cosines(db, v_sem, pool), _best_image_cosines(db, v_img, pool), _lexical_ids(db, query)
    sem_ok, img_ok = ranking.outliers(sem, floors.sem, settings.relevance_z_min), ranking.outliers(img, floors.img, settings.relevance_z_min)
    ids = sem_ok | img_ok | lex
    names = {p.id: p.name for p in db.execute(select(Product).where(Product.id.in_(ids))).scalars()} if ids else {}
    rows = [{"id": i, "name": names.get(i), "sem_cos": round(sem.get(i, 0), 3), "img_cos": round(img.get(i, 0), 3),
             "by_meaning": i in sem_ok, "by_look": i in img_ok, "by_keyword": i in lex} for i in ids]
    rows.sort(key=lambda r: -(r["sem_cos"] + r["img_cos"]))
    return {"query": query, "relevant_count": len(ids), "floors": {"meaning": round(floors.sem, 3), "look": round(floors.img, 3), "source": floors.source},
            "top": rows[:top]}

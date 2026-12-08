"""Relevance thresholds learned from the catalogue itself (no hand-tuned scores).

* Image search: similarity between same-type products vs. unrelated products (see ranking.thresholds_from_embeddings).
* Text search: a NOISE FLOOR - what meaningless queries (random gibberish) can reach. A real query must beat it.
Both are recomputed automatically when the catalogue size changes noticeably, and warmed up in the background at start-up.
"""
import random
import threading
from dataclasses import dataclass

import numpy as np
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import settings
from app.models import Product, ProductImage
from app.services.ranking import thresholds_from_embeddings


@dataclass
class Calibration:
    tau_related: float
    tau_match: float
    n: int
    source: str   # "catalogue" | "default"


@dataclass
class TextFloors:
    sem: float
    img: float
    n: int
    source: str


_img_cache: Calibration | None = None
_txt_cache: TextFloors | None = None
_lock = threading.Lock()


def _count(db: Session) -> int:
    return db.scalar(select(func.count()).select_from(Product).where(Product.is_active.is_(True), Product.cover_embedding.is_not(None))) or 0


def _stale(cache, count: int) -> bool:
    return cache is None or abs(count - cache.n) > max(10, 0.1 * cache.n)


# ------------------------------------------------------------------ image thresholds
def get(db: Session, force: bool = False) -> Calibration:
    global _img_cache
    count = _count(db)
    with _lock:
        if force or _stale(_img_cache, count):
            _img_cache = _compute_image(db, count)
        return _img_cache


def _compute_image(db: Session, count: int) -> Calibration:
    default = Calibration(0.60, 0.75, count, "default")
    if count < 30:
        return default
    rows = db.execute(select(Product.cover_embedding, Product.subcategory_id, Product.category_id)
                      .where(Product.is_active.is_(True), Product.cover_embedding.is_not(None))).all()
    if len(rows) > 1500:
        idx = np.random.default_rng(7).choice(len(rows), 1500, replace=False)
        rows = [rows[i] for i in idx]
    E = np.stack([np.asarray(r[0]) for r in rows])
    sub = np.array([r[1] if r[1] is not None else -r[2] for r in rows])
    cat = np.array([r[2] for r in rows])
    res = thresholds_from_embeddings(E, sub, cat, settings.image_neg_percentile)
    return Calibration(res[0], res[1], count, "catalogue") if res else default


# ------------------------------------------------------------------ text noise floors
def _null_queries(n: int = 40, seed: int = 11) -> list[str]:
    rng = random.Random(seed)
    letters, syll = "abcdefghijklmnopqrstuvwxyz", ["zor", "vek", "plu", "mimb", "tra", "quo", "blex", "nir", "sav", "dul", "fy", "krom"]
    qs = ["".join(rng.choice(letters) for _ in range(rng.randint(5, 10))) for _ in range(n // 2)]
    qs += [" ".join("".join(rng.choice(syll) for _ in range(rng.randint(2, 3))) for _ in range(rng.randint(1, 2))) for _ in range(n - n // 2)]
    return qs


def text_floors(db: Session, force: bool = False) -> TextFloors:
    global _txt_cache
    count = _count(db)
    with _lock:
        if not force and not _stale(_txt_cache, count):
            return _txt_cache
    from app.services.embedding import embedder
    from app.services.semantic import semantic
    if count < 30:
        res = TextFloors(0.35, 0.10, count, "default")
    else:
        qs = _null_queries()
        v_sem = semantic.embed(qs)
        v_img = embedder.embed_texts([settings.text_template.format(q) for q in qs])
        best_sem, best_img = [], []
        for a, b in zip(v_sem, v_img):
            d = db.execute(select(Product.semantic_embedding.cosine_distance(a)).where(Product.is_active.is_(True), Product.semantic_embedding.is_not(None))
                           .order_by(Product.semantic_embedding.cosine_distance(a)).limit(1)).scalar()
            best_sem.append(1.0 - float(d) if d is not None else 0.0)
            d = db.execute(select(ProductImage.embedding.cosine_distance(b)).join(Product, Product.id == ProductImage.product_id)
                           .where(Product.is_active.is_(True)).order_by(ProductImage.embedding.cosine_distance(b)).limit(1)).scalar()
            best_img.append(1.0 - float(d) if d is not None else 0.0)
        res = TextFloors(float(np.percentile(best_sem, 95)), float(np.percentile(best_img, 95)), count, "catalogue")
    with _lock:
        _txt_cache = res
    return res


def warmup() -> None:
    """Called once in the background after the models are loaded."""
    from app.database import SessionLocal
    with SessionLocal() as db:
        get(db)
        text_floors(db)

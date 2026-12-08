"""Tidy the category tree of an existing database into the canonical taxonomy (scripts/taxonomy.py).

  python -m scripts.normalize_categories            # DRY RUN: prints the plan, changes nothing
  python -m scripts.normalize_categories --apply    # moves products, deletes emptied categories, re-embeds moved products

Rules first (known names); anything unknown is assigned by MEANING: the product's sentence embedding is compared with the
canonical category descriptions. Items with no clear match go to "Other" so you can review them in the admin UI.
Users' ticked interests on deleted categories are dropped (they simply see New arrivals again until they browse).
"""
import argparse
from collections import Counter

import numpy as np
from sqlalchemy import delete, func, select
from sqlalchemy.orm import selectinload

from app.database import SessionLocal, init_db
from app.models import Category, Product, SubCategory
from app.services.embedding import embedder, product_text
from app.services.semantic import semantic
from scripts.taxonomy import CANONICAL, OTHER, canonical

MIN_SEMANTIC = 0.20


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--no-reembed", action="store_true")
    a = ap.parse_args()
    init_db()
    with SessionLocal() as db:
        prods = db.execute(select(Product).options(selectinload(Product.category), selectinload(Product.subcategory))).scalars().all()
        print(f"{len(prods)} products, {db.scalar(select(func.count(Category.id)))} categories before.\n")

        names = list(CANONICAL)
        canon_vecs = semantic.embed([f"{n}: {d}" for n, d in CANONICAL.items()])
        plan: dict[int, tuple[str, str]] = {}
        by_semantic = Counter()
        for p in prods:
            t = canonical(p.category.name, p.subcategory.name if p.subcategory else None)
            if t is None:
                if p.semantic_embedding is not None:
                    sims = canon_vecs @ np.asarray(p.semantic_embedding)
                    j = int(np.argmax(sims))
                    t = (names[j], (p.subcategory.name if p.subcategory else "General")) if sims[j] >= MIN_SEMANTIC else OTHER
                    by_semantic[(p.category.name, t[0])] += 1
                else:
                    t = OTHER
            plan[p.id] = t

        after = Counter(t[0] for t in plan.values())
        print("Plan (products per canonical category):")
        for c, n in after.most_common():
            print(f"  {c:<26}{n}")
        if by_semantic:
            print("\nAssigned by meaning (check these):")
            for (old, new), n in by_semantic.most_common():
                print(f"  {old}  ->  {new}   ({n})")
        if not a.apply:
            print("\nDry run only. Re-run with --apply to make these changes.")
            return

        cats = {c.name: c for c in db.execute(select(Category)).scalars()}
        subs = {(s.category_id, s.name): s for s in db.execute(select(SubCategory)).scalars()}
        moved = []
        for p in prods:
            cn, sn = plan[p.id]
            cat = cats.get(cn)
            if not cat:
                cat = Category(name=cn, description=CANONICAL.get(cn))
                db.add(cat); db.flush(); cats[cn] = cat
            sub = subs.get((cat.id, sn))
            if not sub:
                sub = SubCategory(category_id=cat.id, name=sn)
                db.add(sub); db.flush(); subs[(cat.id, sn)] = sub
            if p.category_id != cat.id or p.subcategory_id != sub.id:
                p.category_id, p.subcategory_id = cat.id, sub.id
                moved.append(p)
        db.flush()

        used_sub = set(db.execute(select(Product.subcategory_id).where(Product.subcategory_id.is_not(None))).scalars())
        used_cat = set(db.execute(select(Product.category_id)).scalars())
        db.execute(delete(SubCategory).where(SubCategory.id.not_in(list(used_sub) or [-1])))
        db.execute(delete(Category).where(Category.id.not_in(list(used_cat) or [-1])))
        db.commit()
        print(f"\nMoved {len(moved)} products. Categories now: {db.scalar(select(func.count(Category.id)))}.")

        if moved and not a.no_reembed:   # the category name is part of each product's text embedding
            embedder.load()
            for i in range(0, len(moved), 32):
                batch = moved[i:i + 32]
                db.expire_all()
                texts = [product_text(p.name, p.description, p.category.name if p.category else "", p.subcategory.name if p.subcategory else "")
                         for p in (db.get(Product, q.id) for q in batch)]
                v1, v2 = embedder.embed_texts(texts), semantic.embed(texts)
                for q, a1, b1 in zip(batch, v1, v2):
                    row = db.get(Product, q.id)
                    row.text_embedding, row.semantic_embedding = a1, b1
                db.commit()
                print(f"  re-embedded {min(i + 32, len(moved))}/{len(moved)}")
        print("Done. Restart the server so the sidebar and calibration refresh.")


if __name__ == "__main__":
    main()

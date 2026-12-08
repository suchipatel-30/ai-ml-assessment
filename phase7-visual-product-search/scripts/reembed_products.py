"""Re-create every product's text vectors (SigLIP text + sentence model) from
"name. category, sub-category. description". Run once after upgrading:
    python -m scripts.reembed_products
"""
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.database import SessionLocal, init_db
from app.models import Product
from app.services.embedding import embedder, product_text
from app.services.semantic import semantic


def main() -> None:
    init_db()  # adds the semantic_embedding column on older databases
    embedder.load()
    semantic.load()
    with SessionLocal() as db:
        prods = db.execute(select(Product).options(selectinload(Product.category), selectinload(Product.subcategory))).scalars().all()
        for i in range(0, len(prods), 32):
            batch = prods[i:i + 32]
            texts = [product_text(p.name, p.description, p.category.name, p.subcategory.name if p.subcategory else "") for p in batch]
            v1, v2 = embedder.embed_texts(texts), semantic.embed(texts)
            for p, a, b in zip(batch, v1, v2):
                p.text_embedding, p.semantic_embedding = a, b
            db.commit()
            print(f"re-embedded {min(i + 32, len(prods))}/{len(prods)}")
    print("Done.")


if __name__ == "__main__":
    main()

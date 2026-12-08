from sqlalchemy import create_engine, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.config import settings

engine = create_engine(settings.database_url, pool_pre_ping=True, pool_size=10, max_overflow=20)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    """Enable pgvector and create tables + HNSW indexes (idempotent)."""
    from app import models  # noqa: F401

    with engine.begin() as conn:
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
    Base.metadata.create_all(engine)
    # lightweight migration for databases created before semantic_embedding existed
    with engine.begin() as conn:
        conn.execute(text(f"ALTER TABLE products ADD COLUMN IF NOT EXISTS semantic_embedding vector({settings.semantic_dim})"))
        conn.execute(text("CREATE INDEX IF NOT EXISTS ix_products_semantic_emb_hnsw ON products USING hnsw (semantic_embedding vector_cosine_ops)"))

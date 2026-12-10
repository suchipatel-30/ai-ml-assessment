from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # --- infrastructure ---
    database_url: str = "postgresql+psycopg2://postgres:postgres@localhost:5432/visualsearch"
    secret_key: str = "dev-secret-change-me"
    access_token_minutes: int = 720
    admin_email: str = "admin@example.com"
    admin_password: str = "Admin@12345"
    admin_name: str = "Store Admin"
    cors_origins: str = "*"
    upload_dir: str = "./data/uploads"
    max_images_per_product: int = 4
    max_upload_mb: int = 5

    # --- models ---
    embed_model: str = "google/siglip2-base-patch16-224"   # images + text<->image
    embed_dim: int = 768
    text_max_len: int = 64
    text_template: str = "this is a photo of {}."
    semantic_model: str = "sentence-transformers/all-MiniLM-L6-v2"   # text meaning
    semantic_dim: int = 384
    device: str = "auto"
    preload_model: bool = True

    # --- relevance (thresholds are learned from the catalogue; these are the only dials) ---
    relevance_z_min: float = 3.0         # a hit must be a robust outlier (3 MAD-sigmas) against the catalogue background
    image_neg_percentile: float = 95.0   # image search: must beat this percentile of unrelated product pairs
    image_text_min_prob: float = 0.60    # SigLIP probability that a photo matches a product's text
    rocchio_beta: float = 0.75           # pull of confirmed matches when widening an image query
    search_pool_cap: int = 1000          # max candidates scanned per query (pgvector HNSW limit)
    related_limit: int = 12              # "similar products" shown under search results

    # --- recommender ---
    rec_mmr_lambda: float = 0.75         # relevance vs variety (1 = pure relevance)
    rec_half_life_hours: float = 72.0    # how fast old activity fades from the long-term profile
    rec_session_size: int = 10           # most recent interactions that form the short-term profile

    # --- gift advisor (Ollama + Qwen) ---
    ollama_url: str = "http://192.168.1.195:11434"
    ollama_model: str = "qwen2.5:3b"
    ollama_timeout: int = 240
    chat_max_messages: int = 12
    chat_concurrency: int = 2
    inr_per_usd: float = 85.0
    gift_candidates: int = 20


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()

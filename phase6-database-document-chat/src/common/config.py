from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    database_url: str = "postgresql+psycopg://phase6_reader:change_me@localhost:5432/opencart_phase6"
    ollama_base_url: str = "http://localhost:11434"
    ollama_chat_model: str = "qwen2.5:7b"
    ollama_embed_model: str = "nomic-embed-text"
    chroma_dir: str = "./storage/chroma"
    chroma_collection: str = "phase6_documents"
    sql_max_rows: int = 100
    sql_timeout_ms: int = 4000
    rag_top_k: int = 5
    rag_max_distance: float = 0.55
    rag_min_context_chars: int = 80
    chunk_size: int = 1200
    chunk_overlap: int = 180
    max_upload_mb: int = 25
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

@lru_cache
def get_settings() -> Settings:
    return Settings()

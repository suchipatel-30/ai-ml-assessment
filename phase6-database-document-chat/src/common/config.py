from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    database_url: str = "postgresql+psycopg://phase6_app:change_me@localhost:5432/opencart_phase6"
    ollama_base_url: str = "http://localhost:11434"
    ollama_chat_model: str = "qwen2.5:7b"
    ollama_embed_model: str = "nomic-embed-text"
    ollama_keep_alive: str = "30m"       # keep models loaded in memory -> no cold start between questions
    rag_answer_provider: str = "ollama"
    groq_api_key: str = ""
    groq_model: str = "openai/gpt-oss-20b"
    groq_base_url: str = "https://api.groq.com/openai/v1"
    faiss_dir: str = "./storage/faiss"
    sql_max_rows: int = 100
    sql_timeout_ms: int = 4000
    sql_cache_ttl_s: int = 30            # how long identical query results are reused
    db_history_turns: int = 3            # previous Q&A turns sent to the SQL writer for follow-ups
    max_question_chars: int = 2000
    rag_top_k: int = 12
    rag_max_distance: float = 0.65
    rag_min_context_chars: int = 80
    chunk_size: int = 1200
    chunk_overlap: int = 180
    max_upload_mb: int = 25
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

@lru_cache
def get_settings() -> Settings:
    return Settings()

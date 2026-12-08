import requests
from typing import Iterable
from src.common.config import get_settings

class OllamaError(RuntimeError):
    pass

class OllamaClient:
    def __init__(self):
        self.settings = get_settings()
        self.base = self.settings.ollama_base_url.rstrip("/")

    def chat(self, messages: list[dict], temperature: float = 0.1) -> str:
        payload = {
            "model": self.settings.ollama_chat_model,
            "messages": messages,
            "stream": False,
            "options": {"temperature": temperature},
        }
        try:
            response = requests.post(f"{self.base}/api/chat", json=payload, timeout=(10, 180))
            response.raise_for_status()
            return response.json()["message"]["content"].strip()
        except (requests.RequestException, KeyError, ValueError) as exc:
            raise OllamaError(f"Ollama chat request failed: {exc}") from exc

    def embed_many(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        try:
            response = requests.post(
                f"{self.base}/api/embed",
                json={"model": self.settings.ollama_embed_model, "input": texts},
                timeout=(10, 180),
            )
            response.raise_for_status()
            vectors = response.json().get("embeddings")
            if not vectors or len(vectors) != len(texts):
                raise OllamaError("Ollama returned an unexpected embedding response.")
            return vectors
        except requests.RequestException as exc:
            raise OllamaError(f"Ollama embedding request failed: {exc}") from exc

    def health(self) -> tuple[bool, str]:
        try:
            r = requests.get(f"{self.base}/api/tags", timeout=5)
            r.raise_for_status()
            return True, "Ollama is reachable."
        except requests.RequestException as exc:
            return False, str(exc)

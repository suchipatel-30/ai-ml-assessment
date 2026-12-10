import json
import requests
from typing import Iterator
from src.common.config import get_settings

class OllamaError(RuntimeError):
    pass

class OllamaClient:
    def __init__(self):
        self.settings = get_settings()
        self.base = self.settings.ollama_base_url.rstrip("/")

    def _chat_payload(self, messages, temperature, max_tokens, stream) -> dict:
        options = {"temperature": temperature, "num_ctx": 8192}
        if max_tokens:
            options["num_predict"] = max_tokens   # hard cap on output length = faster, bounded replies
        return {
            "model": self.settings.ollama_chat_model,
            "messages": messages,
            "stream": stream,
            "keep_alive": self.settings.ollama_keep_alive,
            "options": options,
        }

    def chat(self, messages: list[dict], temperature: float = 0.1, max_tokens: int | None = None) -> str:
        payload = self._chat_payload(messages, temperature, max_tokens, stream=False)
        try:
            response = requests.post(f"{self.base}/api/chat", json=payload, timeout=(10, 180))
            response.raise_for_status()
            return response.json()["message"]["content"].strip()
        except (requests.RequestException, KeyError, ValueError) as exc:
            raise OllamaError(f"Ollama chat request failed: {exc}") from exc

    def chat_stream(self, messages: list[dict], temperature: float = 0.1,
                    max_tokens: int | None = None) -> Iterator[str]:
        """Yield the reply token-by-token so the UI can show text immediately."""
        payload = self._chat_payload(messages, temperature, max_tokens, stream=True)
        try:
            with requests.post(f"{self.base}/api/chat", json=payload, stream=True, timeout=(10, 180)) as response:
                response.raise_for_status()
                for line in response.iter_lines():
                    if not line:
                        continue
                    data = json.loads(line)
                    if data.get("error"):
                        raise OllamaError(f"Ollama error: {data['error']}")
                    piece = (data.get("message") or {}).get("content", "")
                    if piece:
                        yield piece
                    if data.get("done"):
                        break
        except (requests.RequestException, ValueError) as exc:
            raise OllamaError(f"Ollama streaming request failed: {exc}") from exc

    def embed_many(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        try:
            response = requests.post(
                f"{self.base}/api/embed",
                json={"model": self.settings.ollama_embed_model, "input": texts,
                      "keep_alive": self.settings.ollama_keep_alive},
                timeout=(10, 180),
            )
            response.raise_for_status()
            vectors = response.json().get("embeddings")
            if not vectors or len(vectors) != len(texts):
                raise OllamaError("Ollama returned an unexpected embedding response.")
            return vectors
        except requests.RequestException as exc:
            raise OllamaError(f"Ollama embedding request failed: {exc}") from exc

    def warmup(self) -> None:
        """Load both models into memory so the first real question is not slow."""
        try:
            requests.post(f"{self.base}/api/generate",
                          json={"model": self.settings.ollama_chat_model,
                                "keep_alive": self.settings.ollama_keep_alive},
                          timeout=(5, 120))
            requests.post(f"{self.base}/api/embed",
                          json={"model": self.settings.ollama_embed_model, "input": ["warmup"],
                                "keep_alive": self.settings.ollama_keep_alive},
                          timeout=(5, 120))
        except requests.RequestException:
            pass  # warm-up is best effort only

    def health(self) -> tuple[bool, str]:
        try:
            r = requests.get(f"{self.base}/api/tags", timeout=5)
            r.raise_for_status()
            return True, "Ollama is reachable."
        except requests.RequestException as exc:
            return False, str(exc)

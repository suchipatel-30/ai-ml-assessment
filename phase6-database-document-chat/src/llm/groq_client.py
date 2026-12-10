import json
from collections.abc import Iterator

import requests

from src.common.config import get_settings


class GroqError(RuntimeError):
    pass


class GroqClient:
    """Small requests-based client for Groq chat completions and SSE streaming."""

    def __init__(self):
        settings = get_settings()
        self.api_key = settings.groq_api_key.strip()
        self.model = settings.groq_model
        self.url = settings.groq_base_url.rstrip("/") + "/chat/completions"

    def _payload(self, messages: list[dict], temperature: float, max_tokens: int, stream: bool) -> dict:
        return {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
            "max_completion_tokens": max_tokens,
            "stream": stream,
        }

    def _headers(self) -> dict[str, str]:
        if not self.api_key:
            raise GroqError("GROQ_API_KEY is not configured. Add it to .env to use Groq for document answers.")
        return {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"}

    def chat(self, messages: list[dict], temperature: float = 0.1, max_tokens: int = 500) -> str:
        try:
            response = requests.post(
                self.url,
                headers=self._headers(),
                json=self._payload(messages, temperature, max_tokens, stream=False),
                timeout=(10, 120),
            )
            response.raise_for_status()
            choices = response.json().get("choices", [])
            return choices[0]["message"]["content"].strip() if choices else ""
        except GroqError:
            raise
        except (requests.RequestException, KeyError, IndexError, ValueError) as exc:
            raise GroqError(f"Groq chat request failed: {exc}") from exc

    def chat_stream(self, messages: list[dict], temperature: float = 0.1,
                    max_tokens: int = 500) -> Iterator[str]:
        try:
            with requests.post(
                self.url,
                headers=self._headers(),
                json=self._payload(messages, temperature, max_tokens, stream=True),
                stream=True,
                timeout=(10, 120),
            ) as response:
                response.raise_for_status()
                for line in response.iter_lines():
                    if not line:
                        continue
                    if isinstance(line, bytes):
                        line = line.decode("utf-8")
                    if not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if data == "[DONE]":
                        break
                    event = json.loads(data)
                    if event.get("error"):
                        raise GroqError(str(event["error"]))
                    choices = event.get("choices") or []
                    if not choices:
                        continue
                    piece = (choices[0].get("delta") or {}).get("content")
                    if piece:
                        yield piece
        except GroqError:
            raise
        except (requests.RequestException, ValueError) as exc:
            raise GroqError(f"Groq streaming request failed: {exc}") from exc

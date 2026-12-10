import json
from types import SimpleNamespace

import pytest

import src.llm.groq_client as groq_module
from src.llm.groq_client import GroqClient, GroqError


class _Response:
    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def raise_for_status(self):
        pass

    def iter_lines(self):
        events = [
            {"choices": [{"delta": {"content": "Grounded "}}]},
            {"choices": [{"delta": {"content": "answer."}}]},
        ]
        for event in events:
            yield ("data:" + json.dumps(event)).encode()
        yield b"data: [DONE]"


def test_groq_streaming_uses_configured_model_and_sse(monkeypatch):
    monkeypatch.setattr(groq_module, "get_settings", lambda: SimpleNamespace(
        groq_api_key="test-key", groq_model="openai/gpt-oss-20b",
        groq_base_url="https://api.groq.com/openai/v1",
    ))
    calls = []

    def fake_post(url, **kwargs):
        calls.append((url, kwargs))
        return _Response()

    monkeypatch.setattr(groq_module.requests, "post", fake_post)
    client = GroqClient()

    assert "".join(client.chat_stream([{"role": "user", "content": "Question"}])) == "Grounded answer."
    url, request = calls[0]
    assert url == "https://api.groq.com/openai/v1/chat/completions"
    assert request["headers"]["Authorization"] == "Bearer test-key"
    assert request["json"]["model"] == "openai/gpt-oss-20b"
    assert request["json"]["stream"] is True


def test_groq_requires_an_api_key(monkeypatch):
    monkeypatch.setattr(groq_module, "get_settings", lambda: SimpleNamespace(
        groq_api_key="", groq_model="openai/gpt-oss-20b",
        groq_base_url="https://api.groq.com/openai/v1",
    ))
    client = GroqClient()
    with pytest.raises(GroqError, match="GROQ_API_KEY"):
        client._headers()

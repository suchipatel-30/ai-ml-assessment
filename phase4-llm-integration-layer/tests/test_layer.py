import json

import httpx
import pytest
import yaml

from llm_layer import (CallLogger, LLMClient, LLMRequest, Message, Pricing, Usage,
                       calculate_cost, estimate_tokens, summarize)
from llm_layer.compare import run_comparison, score, to_markdown
from llm_layer.config import load_config
from llm_layer.errors import (AuthenticationError, ConfigError, ContextLengthExceeded,
                              ProviderUnavailable)
from llm_layer.factory import build_provider
from llm_layer.providers import GeminiProvider, OllamaProvider


# ---------- tokens & cost ----------
def test_token_estimate_positive():
    assert estimate_tokens("hello world") > 0
    assert estimate_tokens("") == 0


def test_cost_formula():
    c = calculate_cost(Usage(1_000_000, 500_000), Pricing(3.0, 15.0))
    assert c.input_usd == pytest.approx(3.0)
    assert c.output_usd == pytest.approx(7.5)
    assert c.total_usd == pytest.approx(10.5)


def test_local_compute_cost():
    c = calculate_cost(Usage(10, 10), Pricing(0, 0, hardware_cost_per_hour=3.6), latency_s=1.0)
    assert c.compute_usd == pytest.approx(0.001)


# ---------- providers with mocked HTTP ----------
def gemini_transport(body_override=None, status=200):
    def handler(req: httpx.Request):
        assert req.headers["x-goog-api-key"] == "k"
        assert req.url.path == "/v1beta/models/gemini-x:generateContent"
        body = json.loads(req.content)
        assert body["systemInstruction"]["parts"][0]["text"] == "sys"
        assert body["contents"][0]["role"] == "user"
        assert body["generationConfig"]["maxOutputTokens"] == 512
        return httpx.Response(status, json=body_override or {
            "candidates": [{"content": {"parts": [{"text": "Paris"}]}, "finishReason": "STOP"}],
            "usageMetadata": {"promptTokenCount": 12, "candidatesTokenCount": 3, "thoughtsTokenCount": 2}})
    return httpx.MockTransport(handler)


def test_gemini_provider(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    p = GeminiProvider("gemini", "gemini-x", transport=gemini_transport(),
                       pricing=Pricing(1, 5), context_window=100000)
    r = p.generate(LLMRequest([Message("user", "capital of France?")], system="sys"))
    assert r.text == "Paris" and r.usage.input_tokens == 12
    assert r.usage.output_tokens == 5          # candidates + thinking tokens
    assert r.cost.total_usd == pytest.approx(12e-6 + 25e-6)


def test_gemini_missing_key(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    p = GeminiProvider("g", "gemini-x", transport=gemini_transport())
    with pytest.raises(AuthenticationError):
        p.generate(LLMRequest([Message("user", "hi")]))


def test_gemini_bad_key(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    t = httpx.MockTransport(lambda r: httpx.Response(400, json={"error": {"message": "API key not valid."}}))
    with pytest.raises(AuthenticationError):
        GeminiProvider("g", "gemini-x", transport=t).generate(LLMRequest([Message("user", "hi")]))


def test_gemini_rate_limit_is_retryable(monkeypatch):
    from llm_layer.errors import RateLimitError
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    t = httpx.MockTransport(lambda r: httpx.Response(429, json={"error": "RESOURCE_EXHAUSTED"}))
    with pytest.raises(RateLimitError):
        GeminiProvider("g", "gemini-x", transport=t).generate(LLMRequest([Message("user", "hi")]))


def test_gemini_blocked_prompt(monkeypatch):
    from llm_layer.errors import ProviderError
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    t = httpx.MockTransport(lambda r: httpx.Response(200, json={"promptFeedback": {"blockReason": "SAFETY"}}))
    with pytest.raises(ProviderError):
        GeminiProvider("g", "gemini-x", transport=t).generate(LLMRequest([Message("user", "hi")]))


def test_gemini_throttle(monkeypatch):
    import time
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    p = GeminiProvider("g", "gemini-x", transport=gemini_transport(), min_interval_s=0.2)
    req = LLMRequest([Message("user", "q")], system="sys")
    t0 = time.monotonic(); p.generate(req); p.generate(req)
    assert time.monotonic() - t0 >= 0.2


def test_ollama_provider():
    def handler(req):
        body = json.loads(req.content)
        assert body["stream"] is False and body["messages"][0]["role"] == "system"
        return httpx.Response(200, json={"message": {"content": "Paris"},
                                         "prompt_eval_count": 20, "eval_count": 4})
    p = OllamaProvider("ollama", "llama3.2:3b", transport=httpx.MockTransport(handler),
                       pricing=Pricing(0, 0, 0.36))
    r = p.generate(LLMRequest([Message("user", "q")], system="s"))
    assert r.text == "Paris" and r.usage.total_tokens == 24 and r.cost.input_usd == 0


def test_ollama_down():
    def handler(req):
        raise httpx.ConnectError("refused")
    p = OllamaProvider("ollama", "m", transport=httpx.MockTransport(handler))
    with pytest.raises(ProviderUnavailable):
        p.generate(LLMRequest([Message("user", "q")]))


def test_context_guard():
    p = build_provider_mock(context_window=10)
    with pytest.raises(ContextLengthExceeded):
        p.generate(LLMRequest([Message("user", "word " * 200)], max_tokens=50))


# ---------- config-only switching ----------
def write_cfg(tmp_path, active):
    cfg = {"active_provider": active,
           "logging": {"path": str(tmp_path / "calls.jsonl")},
           "client": {"max_retries": 0},
           "providers": {
               "a": {"type": "mock", "model": "m-a", "responses": {"hi": "from A"},
                     "pricing": {"input_per_mtok": 1, "output_per_mtok": 1}},
               "b": {"type": "mock", "model": "m-b", "responses": {"hi": "from B"}}}}
    p = tmp_path / "config.yaml"
    p.write_text(yaml.safe_dump(cfg))
    return str(p)


def test_switch_by_config_only(tmp_path, monkeypatch):
    monkeypatch.delenv("LLM_PROVIDER", raising=False)
    assert LLMClient.from_config(write_cfg(tmp_path, "a")).chat("hi").text == "from A"
    assert LLMClient.from_config(write_cfg(tmp_path, "b")).chat("hi").text == "from B"


def test_switch_by_env(tmp_path, monkeypatch):
    path = write_cfg(tmp_path, "a")
    monkeypatch.setenv("LLM_PROVIDER", "b")
    assert LLMClient.from_config(path).chat("hi").text == "from B"


def test_unknown_provider(tmp_path):
    with pytest.raises(ConfigError):
        LLMClient.from_config(write_cfg(tmp_path, "a"), provider="zzz")


def test_unknown_type(tmp_path):
    cfg = load_config(write_cfg(tmp_path, "a"))
    cfg["providers"]["a"]["type"] = "nope"
    with pytest.raises(ConfigError):
        build_provider("a", cfg)


# ---------- logging ----------
def test_logging_tokens_latency_cost(tmp_path, monkeypatch):
    monkeypatch.delenv("LLM_PROVIDER", raising=False)
    c = LLMClient.from_config(write_cfg(tmp_path, "a"))
    c.chat("hi", tag="t1")
    c.chat("hi")
    recs = c.logger.read()
    assert len(recs) == 2
    r = recs[0]
    for k in ("provider", "model", "input_tokens", "output_tokens", "latency_ms", "cost_usd", "status", "tag"):
        assert k in r
    assert r["status"] == "ok" and r["tag"] == "t1" and r["cost_usd"] > 0
    s = summarize(recs)["a/m-a"]
    assert s["calls"] == 2


def test_retry_then_success(tmp_path):
    prov = build_provider_mock(fail_times=2)
    c = LLMClient(prov, CallLogger(str(tmp_path / "l.jsonl")), max_retries=3, backoff_seconds=0)
    assert c.chat("hello").text
    rec = c.logger.read()[0]
    assert rec["retries"] == 2


def test_retry_exhausted_logs_error(tmp_path):
    prov = build_provider_mock(fail_times=99)
    c = LLMClient(prov, CallLogger(str(tmp_path / "l.jsonl")), max_retries=1, backoff_seconds=0)
    with pytest.raises(ProviderUnavailable):
        c.chat("hello")
    assert c.logger.read()[0]["status"].startswith("error:")


# ---------- comparison ----------
def test_score():
    assert score("The capital is Canberra.", ["Canberra"])
    assert score("391", ["391"])
    assert not score("Sydney", ["Canberra"])
    assert not score("1391", ["391"])  # no partial-number match


def test_compare_report(tmp_path):
    cfg = {"logging": {"path": str(tmp_path / "l.jsonl")}, "providers": {
        "good": {"type": "mock", "model": "g", "responses": {"capital": "Canberra"},
                 "pricing": {"input_per_mtok": 1, "output_per_mtok": 1}},
        "bad": {"type": "mock", "model": "b"}}}
    (tmp_path / "c.yaml").write_text(yaml.safe_dump(cfg))
    ds = [{"id": "q1", "category": "f", "prompt": "capital of Australia?", "accepted": ["Canberra"]}]
    (tmp_path / "d.json").write_text(json.dumps(ds))
    rep = run_comparison(str(tmp_path / "c.yaml"), ["good", "bad"], str(tmp_path / "d.json"))
    assert rep["results"]["good"]["accuracy"] == 1.0
    assert rep["results"]["bad"]["accuracy"] == 0.0
    md = to_markdown(rep)
    assert "Accuracy" in md and "Winners" in md


def build_provider_mock(**kw):
    from llm_layer.providers import MockProvider
    return MockProvider("m", **kw)


# ---------- CLI & Streamlit dashboard ----------
def test_cli_excludes_chat_subcommand():
    from llm_layer.cli import main

    with pytest.raises(SystemExit) as exc:
        main(["chat", "hello"])
    assert exc.value.code == 2


def test_cli_tokens_and_stats(tmp_path, capsys):
    from llm_layer.cli import main

    assert main(["tokens", "hello world"]) == 0
    assert "tokens" in capsys.readouterr().out

    cfg_path = write_cfg(tmp_path, "a")
    LLMClient.from_config(cfg_path).chat("hi")
    assert main(["--config", cfg_path, "stats"]) == 0
    assert "a/m-a" in capsys.readouterr().out


def test_relative_log_path_resolves_from_config_dir(tmp_path, monkeypatch):
    monkeypatch.delenv("LLM_PROVIDER", raising=False)
    cfg = {
        "active_provider": "a",
        "logging": {"path": "logs/custom.jsonl"},
        "providers": {"a": {"type": "mock", "model": "m-a"}},
    }
    cfg_file = tmp_path / "config.yaml"
    cfg_file.write_text(yaml.safe_dump(cfg))
    client = LLMClient.from_config(str(cfg_file), model="m-override")
    resp = client.chat("hi")
    assert resp.model == "m-override"
    assert (tmp_path / "logs" / "custom.jsonl").exists()


def test_streamlit_app_renders_offline():
    from pathlib import Path
    from streamlit.testing.v1 import AppTest

    app_file = Path(__file__).resolve().parents[1] / "app.py"
    at = AppTest.from_file(str(app_file), default_timeout=15)
    at.run()
    assert not at.exception
    assert len(at.tabs) == 0
    assert len(at.multiselect) == 1
    assert at.multiselect[0].label == "Providers to compare"
    assert at.multiselect[0].options == ["Gemini", "Ollama"]

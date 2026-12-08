# Phase 4 — Multi-Provider LLM Integration

A reusable client and Streamlit dashboard for switching between hosted Gemini and local Ollama models, with token, latency, and cost logging.

## Requirements

- Python 3.10–3.12
- Ollama for the local provider
- A Gemini API key only if using the hosted provider

## Install

From this directory:

```bash
python -m venv .venv
source .venv/bin/activate       # Windows: .venv\Scripts\activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
cp .env.example .env
```

For Gemini, add `GEMINI_API_KEY` to `.env`. For Ollama, install and start Ollama, then download the configured model:

```bash
ollama pull llama3.2:3b
```

The active provider defaults to Gemini in `config.yaml`. Set `LLM_PROVIDER=ollama` in `.env` to use Ollama instead. Never commit `.env` or an API key.

## Run

Launch the comparison dashboard:

```bash
python -m streamlit run app.py
```

Run a benchmark for the configured provider with `python -m llm_layer compare --providers ollama` or `python -m llm_layer compare --providers gemini`. Reports are saved under `reports/`; call logs are written under `logs/`.

## Use the client

```python
from llm_layer import LLMClient

client = LLMClient.from_config()
response = client.chat("What is a token?", system="Be concise.", max_tokens=100)
print(response.text)
```

See `examples/` for provider examples and `docs/concepts.md` for the LLM concepts covered in this phase.

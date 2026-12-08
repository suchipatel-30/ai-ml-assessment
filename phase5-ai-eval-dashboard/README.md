# Phase 5 — LLM Evaluation Dashboard

Evaluates local Ollama models on a shared question set and reports answer quality, relevance, latency, and failures. Optional RAGAS and DeepEval runs use local judge and embedding models.

## Requirements

- Python 3.10–3.12
- Ollama installed and running

## Install and configure

From this directory:

```bash
python -m venv .venv
source .venv/bin/activate       # Windows: .venv\Scripts\activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
cp .env.example .env
```

The default `.env` lists the models used by the dashboard. Pull the ones you plan to use, including the judge and embedding models. For example:

```bash
ollama pull qwen2.5:7b
ollama pull llama3.2:latest
ollama pull gpt-oss:20b
ollama pull nomic-embed-text
```

The `gpt-oss:20b` model needs substantial disk space and memory. Edit `MODELS` and `JUDGE_MODEL` in `.env` if your machine cannot run it.

Check the configuration and installed models with:

```bash
python run_eval.py --check
```

## Run

```bash
streamlit run app.py
```

For a short CLI run, use `python run_eval.py --limit 5`. Add `--ragas` and/or `--deepeval` to score results with those frameworks. Runs are saved in `results/`.

## Project files

- `data/golden_dataset.json` contains the evaluation questions.
- `evalkit/` contains the Ollama client, pipeline, metrics, and result storage.
- `app.py` provides the dashboard; `run_eval.py` provides the CLI.

RAGAS and DeepEval make multiple local judge calls and can run slowly, especially on CPU. Custom fact scoring is rule-based, so review outputs before drawing conclusions.

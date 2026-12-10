# LLM Evaluation Dashboard

Compares local Ollama models on a 40-question golden dataset and scores every answer three ways:
**custom matrix** (accuracy, relevance, latency, cost, failure rate), **RAGAS** and **DeepEval**.
A white-theme Streamlit dashboard shows each model's answer with all three scores, and the in-app
**How It Works** tab renders `HOW_IT_WORKS.md`.

## Setup
```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```
`.env` already points to `OLLAMA_HOST=http://192.168.1.195:11434`. Pull these on that server if missing:
```bash
ollama pull gpt-oss:20b
ollama pull dlasher/Qwen3.5-4B:IQ4_NL
ollama pull qwen3:8b
ollama pull qwen3:8b          # judge model (JUDGE_MODEL in .env)
ollama pull nomic-embed-text
```
Check everything: `python run_eval.py --check`

## Run
```bash
streamlit run app.py
```
CLI alternative: `python run_eval.py --limit 5 --ragas --deepeval`
Tests (no Ollama needed): `python -m unittest discover -s tests`

## Files
- `app.py` dashboard · `run_eval.py` CLI · `HOW_IT_WORKS.md` workflow guide shown in the UI
- `data/golden_dataset.json` 40 questions · `.env` settings (models, judge, URL, cost prices)
- `evalkit/` pipeline, custom metrics, RAGAS runner, DeepEval runner, comparison logic

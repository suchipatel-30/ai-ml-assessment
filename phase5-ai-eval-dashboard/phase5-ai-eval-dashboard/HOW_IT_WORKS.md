# How this dashboard works

This dashboard answers one question: **which local model is best for my questions, and can I trust the score?**
It does this by giving every model the *same* questions, then scoring the answers three different ways and
comparing the three results.

## 1. The workflow

```
Golden dataset (40 questions + context + reference answer + required facts)
        │   identical prompt and settings for every model
        ▼
STEP 1  Generate      each Ollama model answers every question
        ▼
STEP 2  Custom matrix accuracy · relevance · latency · cost · failure rate      (our own code)
        ▼
STEP 3  RAGAS         factual correctness · answer relevancy                    (judge model)
        ▼
STEP 4  DeepEval      correctness (G-Eval) · answer relevancy                   (judge model)
        ▼
STEP 5  Compare       do custom, RAGAS and DeepEval rank the models the same way?
```

All models run on your Ollama server (the URL is set in `.env` as `OLLAMA_HOST` and can be changed in the sidebar).
No API keys and no cloud services are used.

| Setting | Value |
|---|---|
| Prompt | Same system prompt and same "Context + Question" text for every model |
| Temperature / seed | `0` / `42`, so repeated runs give the same answers |
| Models run | One after another, so only one model is loaded in memory at a time |
| Warm-up | One throw-away request per model first, so model loading time is **not** counted as latency |

## 2. The golden dataset

`data/golden_dataset.json` holds **40 questions** in six categories: factual, reasoning/math, extraction,
science/tech, unanswerable and instruction-following. Each question has:

- **context**: the passage the model must answer from
- **reference**: the ideal short answer
- **keywords (required facts)**: the facts that must appear in a correct answer. `a|b` means "a **or** b".
- **max_words** (optional): a length limit for instruction-following questions

The *unanswerable* questions have no answer in the context. The correct behaviour is to say "I don't know".

## 3. Step 2: the custom matrix (our own scoring)

These five metrics are calculated by code in this project, with no evaluation library. They are cheap, fast and
fully transparent.

| Metric | How it is calculated | Range / unit |
|---|---|---|
| **Accuracy** | Share of the required facts found in the answer. Numbers must match as whole numbers (`230` does not match `2300`). If the answer breaks the `max_words` limit, accuracy is `0`. | 0 to 1 |
| **Fully correct** | `1` only when accuracy is exactly `1.0`, otherwise `0`. | 0 or 1 |
| **Relevance** | Cosine similarity between the embedding of the *question* and the embedding of the *answer* (`nomic-embed-text`). If the embedding model is unavailable, a word-overlap cosine is used instead. | 0 to 1 |
| **Latency** | Wall-clock time of one answer request, measured on the client. | seconds |
| **Cost** | `prompt_tokens × input price + completion_tokens × output price`. Local models are free, so prices default to `0`. Set `COST_INPUT_PER_1M` / `COST_OUTPUT_PER_1M` in `.env` to estimate what a hosted API would charge. | USD |
| **Failure rate** | Share of requests that ended in an error, a timeout or an empty answer, after the configured retries. A failed answer counts as wrong (accuracy 0). | 0 to 1 |

Example: the question needs the facts `["1889"]`. The answer "It was completed in 1889." contains it, so accuracy = 1.0.
For `["red", "green", "blue"]`, the answer "red and green" scores 2/3 = 0.67.

**Strength:** objective and repeatable. **Weakness:** it only checks that the required words are present. It can
miss a correct answer that is phrased differently from the keywords, and it can accept a sentence that contains the
right word but is wrong overall. This is exactly why we compare it with the two frameworks below.

## 4. Step 3: RAGAS

[RAGAS](https://docs.ragas.io) scores answers with an **LLM judge** (a local Ollama model, the *judge model*) and
embeddings. We use two RAGAS metrics, both from 0 to 1 (higher is better):

| RAGAS metric | What it does | Compare with |
|---|---|---|
| **Factual correctness** | The judge breaks the answer and the reference answer into small claims, checks which claims are supported by the other text, and reports the F1 of claim precision and recall. | Custom accuracy |
| **Answer relevancy** | The judge writes a question that the answer *would* be a good reply to, and the score is how similar that question is to the real question (embedding similarity). Evasive answers such as "I don't know" score **0**. RAGAS normally generates 3 questions and averages them; to save time this project generates 1. | Custom relevance |

## 5. Step 4: DeepEval

[DeepEval](https://deepeval.com) is another LLM-judge framework. We use two DeepEval metrics, both from 0 to 1:

| DeepEval metric | What it does | Compare with |
|---|---|---|
| **Correctness (G-Eval)** | A custom G-Eval metric. The judge follows three fixed steps (compare facts with the reference, penalise contradicted or missing facts, ignore wording) and rates the answer against the reference. Fixed steps save one judge call per answer. | Custom accuracy |
| **Answer relevancy** | The judge splits the answer into statements and decides for each one whether it is relevant to the question. Score = relevant statements ÷ all statements. | Custom relevance |

RAGAS and DeepEval also offer other metrics (for example faithfulness and context precision/recall). They are not
used here because the task only needs correctness and relevance to compare against the custom matrix.

### Why RAGAS and DeepEval are slower, and what is done about it

They call the judge model several times per answer (about 5 for RAGAS and 3 for DeepEval with the settings used here).
To keep run time down:

- **Fewer calls:** one generated question for RAGAS relevancy and fixed G-Eval steps for DeepEval.
- **Parallel calls:** `JUDGE_WORKERS` judge calls run at the same time. This only helps if the Ollama server allows
  parallel requests (start it with `OLLAMA_NUM_PARALLEL=4`).
- **Cache:** a judged answer is saved in `results/.judge_cache.json`. Re-running the same models and questions, or
  scoring a run again, reuses the saved scores instead of calling the judge. Delete the file to force a fresh judge run.
- **Smaller context:** the judge uses a 4096-token window and short outputs.

## 6. Step 5: comparing the three systems

The **Custom vs RAGAS vs DeepEval** tab shows the same idea measured three ways:

| Idea | Custom | RAGAS | DeepEval |
|---|---|---|---|
| Correctness | accuracy | factual correctness | correctness (G-Eval) |
| Relevance | relevance | answer relevancy | answer relevancy |

How to read it:

- **Same ranking in every column** means the three systems agree on which model is best.
- **Correlation** (answer by answer) near 1 means the framework rates the same answers high and low as our metric.
  Near 0 means they disagree.
- **Mean abs diff** is the average gap between two scores. A small gap means the scores are on the same scale.
- **Where the systems disagree most** lists the answers with the biggest gap. Read them: they show whether the custom
  metric is too strict (right answer, different words), too lenient, or whether the judge model made a mistake.
- **Judge coverage** is the share of answers the judge managed to score. Low coverage means the judge model could
  not produce valid output for some answers.

### Why scores can legitimately differ

- **"I don't know" answers.** On unanswerable questions the correct reply is "I don't know". Custom accuracy rewards
  it, but RAGAS answer relevancy gives such answers `0` by design. This is a difference in definition, not a bug.
- **Different wording.** A right answer phrased unusually can miss a keyword (custom too strict) while the judges accept it.
- **Judge model quality.** RAGAS and DeepEval are only as good as the local judge. A small judge can be inconsistent.
  Also, if the judge model is one of the models being compared, it may favour its own style.
- **Relevance by embedding.** Custom relevance measures topical similarity between question and answer, not whether
  the answer is true. A confident wrong answer can still look relevant.

## 7. Using the dashboard

1. Open the sidebar. Check that Ollama shows **connected** and choose the models to compare.
2. Choose how many questions to use. Start with **Quick (5)**, then try Standard or Full.
3. Keep **RAGAS** and **DeepEval** ticked and press **Run evaluation**. Progress is shown per step.
4. **Answers & Scores**: read each model's answer with its custom, RAGAS and DeepEval scores side by side.
5. **Model Comparison**: leaderboard for accuracy, relevance, latency, cost and failure rate.
6. **Custom vs RAGAS vs DeepEval**: check whether the scoring systems agree.

Every run is saved in `results/run_<date>_<time>/` (`custom.csv`, `ragas.csv`, `deepeval.csv`, `meta.json`),
and can be reopened from **Saved runs** in the sidebar.

## 8. Configuration (`.env`)

| Variable | Meaning |
|---|---|
| `OLLAMA_HOST` | Ollama server URL |
| `MODELS` | Default models to compare (comma separated) |
| `JUDGE_MODEL` | Model that judges answers for RAGAS and DeepEval |
| `EMBED_MODEL` | Embedding model for custom relevance and RAGAS relevancy |
| `TEMPERATURE`, `SEED`, `NUM_PREDICT` | Generation settings, identical for all models |
| `REQUEST_TIMEOUT_S`, `MAX_RETRIES` | Timeout per request and retries before counting a failure |
| `WARMUP` | Load each model once before timing |
| `JUDGE_WORKERS` | Parallel judge calls for RAGAS and DeepEval (needs `OLLAMA_NUM_PARALLEL` on the server) |
| `COST_INPUT_PER_1M`, `COST_OUTPUT_PER_1M` | USD per million tokens, used for the cost metric |

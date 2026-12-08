# AI/ML Engineering Portfolio — Technical Presentation

---

## Slide 1: Executive Overview
### From Python Foundations to Multimodal AI Systems

- **Scope:** 7 progressive engineering phases + Phase 8 documentation & model research
- **Core Theme:** Build modular, measurable, safe AI applications that balance **accuracy, latency, privacy, and business cost**
- **Key Deliverables Built:**
  - Reusable Python & LLM integration libraries (`fileengine`, `llm_layer`)
  - Containerized API & UI benchmarks (5 web frameworks)
  - Classical ML pipelines & vector retrieval demos
  - Automated LLM evaluation dashboard (`Custom + RAGAS + DeepEval`)
  - Safe Enterprise Text-to-SQL + Document RAG app
  - Multimodal Visual Product Search & AI Gift Advisor (`Lookbook`)

---

## Slide 2: Portfolio Architecture Progression

```
Phases 1–2 (Engineering & Serving)
  fileengine (DI + Registry + Pydantic) ──► FastAPI / Flask / Django / Streamlit / Gradio + Docker

Phase 3 (Classical ML & Vectors)
  TF-IDF + LinearSVC (Triage) · K-Means (Segmentation) · TF-IDF vs Embeddings (Hybrid Search)

Phases 4–5 (LLM Layer & Evaluation)
  LLMClient (Gemini ↔ Ollama + Streamlit) ──► 40-Q Golden Set + Custom Metrics + RAGAS + DeepEval

Phases 6–7 (Production-Pattern AI Apps)
  Phase 6: Read-Only SQL + ChromaDB RAG  │  Phase 7: pgvector + SigLIP 2 + MiniLM + Qwen Gift Agent
```

---

## Slide 3: Phases 1 & 2 — Clean Engineering & Framework Selection

### Phase 1: `fileengine` (`phase1-python-starter/`)
- **Architecture:** `ReaderRegistry` → `Dataset` → `Transformers` → `JsonWriter` (dependency injection + Pydantic config)
- **Limitation:** Single-process, in-memory batch files on local disk
- **Trade-off:** Registry boilerplate pays off when adding formats with zero core edits

### Phase 2: 5-Framework Benchmark (`phase2_frameworks_and_deployment/`)
- **Comparison:** Same `analyzer.py` logic served via **FastAPI (:8000), Flask (:5000), Django (:8001), Streamlit (:8501), Gradio (:7860)** in Docker Compose
- **Takeaway:**
  - **FastAPI** → Best for typed REST/ML backends (chosen for Phase 7)
  - **Streamlit** → Fastest path for internal AI/data dashboards (chosen for Phases 4, 5, 6)

---

## Slide 4: Phase 3 — Classical ML Beats LLMs When Structure Fits

- **Email Priority (`02_email_priority/`):** TF-IDF (word + char n-grams) + metadata + `LinearSVC` → **0.936 macro-F1** on 720 held-out synthetic emails in <1 ms
  - *Trade-off:* 11.8% miss rate on `High` class (recall 0.88) → tune threshold if missed urgent mails are costly
- **Customer Segmentation (`03_customer_segmentation/`):** Log-RFM + K-Means
  - *Business Guard:* Pure stats picked `K=4` (1 segment = 81% revenue); business cap (`≤35%` customers/segment) chose **`K=5`** (stability 0.995) for 5 distinct marketing playbooks
- **Similarity Demo (`04_similarity_demo/`):**
  - TF-IDF = **0.00 Hit@1** on paraphrases, **1.00** on exact error codes (`ERR_5021`)
  - **Hybrid Search** solves both failure modes

---

## Slide 5: Phase 4 — Multi-Provider LLM Integration Layer

- **Problem:** Prevent vendor lock-in while enforcing token limits, retries, and cost/latency observability
- **Architecture:**
  - `LLMClient` → shared `LLMProvider` (context guard, timing, pricing) → `GeminiProvider` (hosted) / `OllamaProvider` (local) / `MockProvider` (offline tests)
  - **Streamlit Dashboard (`app.py`):** Multi-turn chat switching **Gemini ↔ Ollama**, live `logs/llm_calls.jsonl` analytics, 20-Q benchmark runner, and token/cost estimator
- **Limitations:** Synchronous HTTP calls (no streaming); Gemini free-tier RPM limits; heuristic `chars/4` pre-check without `tiktoken`
- **Business Trade-off:** Thin `httpx` adapters (~80 lines/provider) avoid heavy SDK lock-in while exposing a single audit log across vendors

---

## Slide 6: Phase 5 — Automated AI Evaluation & Validation

- **Workflow:** `40-Question Golden Dataset` → `Identical Prompts (temp=0)` → `Custom Metrics` → `RAGAS & DeepEval` → `4-Tab Streamlit Dashboard`
- **Metrics Measured:**
  - **Custom (Deterministic):** Required-fact accuracy, token F1, `nomic-embed-text` relevance, groundedness, latency (mean/p95), failure rate
  - **LLM Judges:** RAGAS (`Faithfulness`, `ResponseRelevancy`, `FactualCorrectness`, `SemanticSimilarity`) + DeepEval (`AnswerRelevancy`, `Faithfulness`, `G-Eval`) + Pearson/Spearman agreement
- **Limitations:** Local 7B judges add latency and can return malformed JSON; keyword accuracy penalizes unpredicted synonyms
- **Business Trade-off:** Fast deterministic metrics act as cheap CI gates; slower RAGAS/DeepEval judges catch semantic drift before release

---

## Slide 7: Phase 6 — Safe Database Chat & Document RAG

- **Architecture:**
  - **SQL Chat:** Question → `qwen2.5:7b` → **SQLGlot AST parser** (single `SELECT`, allowlist, forced `LIMIT`) → **PostgreSQL Read-Only Role** (`SET TRANSACTION READ ONLY`, `statement_timeout`)
  - **Doc RAG:** PDF/DOCX/TXT/MD → sentence-aware chunks → `nomic-embed-text` → **ChromaDB** → cosine distance cutoff (`RAG_MAX_DISTANCE`) → cited answer or `"I don't know"`
- **Limitations:** No OCR for scanned PDFs; fixed character chunking; distance threshold requires per-corpus calibration
- **Business Trade-off:** Enforcing DB-level read-only permissions + abstention prevents destructive queries and hallucinations, trading broad answers for enterprise trust

---

## Slide 8: Phase 7 — Lookbook: Visual Search & Recommendations

- **Architecture:** Browser SPA → **FastAPI** → **PostgreSQL 16 + pgvector (HNSW)** + **SigLIP 2 (768-d)** + **MiniLM (384-d)** + **Ollama Qwen (`qwen2.5:3b`)**
- **Key Innovations:**
  - **Self-Calibrating Relevance:** Startup noise floor + robust z-score (`≥ 3.0`) prevents returning junk on unrelated images/text
  - **Hybrid Recommendations:** Time-decayed long-term + session short-term vectors + item co-viewing fused with **RRF** and diversified via **MMR**
  - **Grounded Gift Advisor:** LLM extracts constraints → Search retrieves candidates → LLM selects top 5 → Backend validates real DB IDs
- **Limitations:** Single-user cold start on collaborative signals; CPU warm-up latency (20–60s); demo prices on imported items

---

## Slide 9: Model Research — Open-Source vs. Hosted Deployment

| Model | Type | Context | Cost / License | Best Fit |
|---|---|---|---|---|
| **Qwen 2.5 (7B)** | Open-Source | 128K | Apache 2.0 ($0/token) | Private SQL, RAG, JSON judging |
| **Llama 3.2 (3B)** | Open-Weight | 128K | Community License | Fast CPU chat, edge routing |
| **Gemma 3 (4B–27B)** | Open-Weight | 128K (4B+) | Gemma Terms | Efficient local multimodal/text |
| **Gemini Flash-Lite/Flash** | Hosted API | **1M** | Free tier / ~$0.10–$1.50 in | Long context, bursts, multimodal |
| **GPT-4o mini** | Hosted API | 128K | ~$0.15 in / ~$0.60 out | High-reliability JSON & tool calls |

- **Open-Source wins on:** Data privacy, zero marginal token cost at scale, offline control
- **Hosted wins on:** 1M+ context, frontier accuracy, elastic scale, zero GPU ops
- **Portfolio Recommendation:** **Hybrid routing** via Phase 4's `LLMClient`

---

## Slide 10: Cross-Project Limitations & Risk Register

1. **Evaluation & Data Grounding:** Phase 3 uses synthetic data; Phase 5 keyword accuracy needs domain-specific golden sets for production; Phase 6 thresholds (`0.55`) require corpus tuning.
2. **Latency vs. Hardware:** Running 7B LLMs and vision models (SigLIP 2) on CPU causes 20–60s cold starts; production requires GPU inference (`vLLM` / CUDA) or hosted fallback.
3. **Production Hardening Gaps:**
   - Phase 4 JSONL logging needs log rotation / PostgreSQL sink at scale.
   - Phase 6 lacks OCR and document-level ACLs.
   - Phase 7 uses `SEARCH_POOL_CAP=1000` and needs Alembic migrations + object storage for large catalogs.

---

## Slide 11: Business Trade-Offs Summary

| Engineering Choice | Cost / Effort | Business Payoff |
|---|---|---|
| **Classical ML (`LinearSVC`, K-Means) before LLMs** | Minimal CPU cost | Sub-millisecond triage & interpretable revenue segments |
| **Multi-Provider `LLMClient` Abstraction** | Thin HTTP adapters | Zero vendor lock-in; instant Gemini ↔ Ollama failover |
| **Custom Metrics + RAGAS/DeepEval** | Dual scoring setup | Fast CI regression checks + deep semantic validation |
| **Read-Only DB Role + ID-Validated Agents** | Strict guardrails | Eliminates SQL data loss & hallucinated catalog SKUs |
| **Calibrated Relevance (No Fixed Top-K)** | Startup calibration | Higher shopper trust ("No products found" vs. bad matches) |

---

## Slide 12: Next Steps & Production Roadmap

1. **Infrastructure:** Move Phase 7 & Phase 6 embeddings/LLMs onto GPU containers (`vLLM` + CUDA PyTorch) and add Alembic migrations.
2. **Observability:** Route Phase 4 JSONL telemetry and Phase 5 evaluation runs into a centralized Postgres/OpenTelemetry store.
3. **Retrieval Quality:** Add OCR (`tesseract`/layout parser) and cross-encoder reranking to Phase 6 Document RAG.
4. **Continuous Evaluation:** Wire Phase 5 (`run_eval.py`) into CI/CD to gate prompt or model upgrades before production rollout.

# Complete AI/ML Engineering Portfolio (Phases 1–7)

An end-to-end engineering progression from clean Python foundations and web serving to classical ML, multi-provider LLM abstraction, automated model evaluation, enterprise SQL/RAG assistants, and multimodal visual product discovery.

```
Phase 1: Python Foundations & Plugin Architecture (fileengine)
   │
   ▼
Phase 2: APIs, UI Frameworks & Docker (FastAPI · Flask · Django · Streamlit · Gradio)
   │
   ▼
Phase 3: Classical ML & Vector Geometry (TF-IDF · LinearSVC · K-Means · Similarity)
   │
   ▼
Phase 4: Multi-Provider LLM Layer (Gemini + Ollama · Telemetry · Streamlit UI)
   │
   ▼
Phase 5: AI Evaluation & Validation (40-Q Golden Set · Custom Metrics · RAGAS · DeepEval)
   │
   ▼
Phase 6: Safe SQL Chat + Document RAG (PostgreSQL Read-Only + SQLGlot + ChromaDB)
   │
   ▼
Phase 7: Multimodal Product Discovery (FastAPI + pgvector + SigLIP 2 + MiniLM + Qwen)
```

---

## Phase 1 — Universal File Processing Engine (`phase1-python-starter/`)

- **Goal:** Build a production-style `src/` Python package (`fileengine`) using OOP, dependency injection, Pydantic environment config (`dev`/`staging`/`prod`), structured logging, and a plugin registry.
- **Architecture:**
  ```
  Input File (.csv/.json/.txt) ─► ReaderRegistry ─► Dataset ─► Transformer Pipeline ─► JsonWriter ─► output/*.processed.json
  ```
- **Stack:** Python 3.10+, Pydantic & `pydantic-settings`, Hatchling (`pyproject.toml`), Pytest.
- **Limitations:**
  - In-memory `Dataset` processing limits single-file scale to available RAM.
  - Local filesystem only (no S3/GCS adapters) and synchronous single-process execution.
- **Business Trade-offs:**
  - **Registry + DI vs. monolithic script:** Slight upfront boilerplate (`interfaces.py`, `registry.py`, `bootstrap.py`), but new file formats or transforms drop in without modifying core code—ideal when data sources evolve frequently.

---

## Phase 2 — Frameworks & Deployment (`phase2_frameworks_and_deployment/`)

- **Goal:** Compare five Python web/UI frameworks (**FastAPI, Flask, Django, Streamlit, Gradio**) by implementing the exact same text-analysis logic (`analyzer.py`) and containerizing all five with Docker Compose.
- **Architecture:**
  ```
                     ┌──► FastAPI   (:8000) ─► OpenAPI (/docs) + REST + HTML
                     ├──► Flask     (:5000) ─► Jinja2 + /api/analyze
  analyzer.py ───────┼──► Django    (:8001) ─► Templates + /api/analyze
                     ├──► Streamlit (:8501) ─► Interactive data UI
                     └──► Gradio    (:7860) ─► Quick ML demo UI
  ```
- **Stack:** FastAPI/Uvicorn, Flask, Django, Streamlit, Gradio, Docker & Docker Compose.
- **Limitations:**
  - Lexicon-based sentiment is rule-based (misses negation/sarcasm), chosen purely to isolate framework ergonomics.
  - No database persistence, user authentication, or production WSGI/reverse-proxy tuning in the POCs.
- **Business Trade-offs:**
  - **API-first (FastAPI) vs. UI-first (Streamlit/Gradio) vs. Full-stack (Django):** FastAPI gives high throughput and strict Pydantic contracts for external clients; Streamlit/Gradio ship internal dashboards and demos in ~15–20 lines with zero frontend code; Django pays off only when built-in ORM/admin/auth are needed.

---

## Phase 3 — Vectors, Embeddings & Classical ML (`phase3_ml_vector_projects/`)

- **Goal:** Master vector geometry and text representations (`01_foundations`), ship an **Email Priority Classifier** (`02_email_priority`), build a **Customer Segmentation Playbook** (`03_customer_segmentation`), and demonstrate **TF-IDF vs. Embeddings** (`04_similarity_demo`).
- **Architecture:**
  ```
  01_foundations (Cosine/Euclidean, TF-IDF, Word2Vec)
      ├──► 02_email_priority       (TF-IDF word+char n-grams + metadata ─► LinearSVC ─► macro-F1 0.936)
      ├──► 03_customer_segmentation(log1p RFM + StandardScaler ─► K-Means K=5 ─► segment_playbook.md)
      └──► 04_similarity_demo      (28 docs, 14 queries ─► TF-IDF vs Word2Vec vs Hybrid Hit@1/MRR)
  ```
- **Stack:** NumPy, Pandas, scikit-learn, SciPy, Gensim, Matplotlib/Seaborn, Joblib.
- **Limitations:**
  - Trained on generated synthetic datasets (`generate_data.py`), so metrics validate pipeline design rather than production mail/CRM accuracy.
  - `LinearSVC` misses 11.8% of `High`-priority emails (recall 0.88) on the synthetic test split; K-Means assumes spherical clusters; `04_similarity_demo` uses 14 queries and seeded offline Word2Vec unless `sentence-transformers` is enabled.
- **Business Trade-offs:**
  - **Classical ML vs. LLM inference:** `LinearSVC` + TF-IDF runs in sub-millisecond latency on CPU at negligible cost compared to calling an LLM for routine triage.
  - **Statistical optimum vs. business actionability:** Pure silhouette favored `K=4` (putting 39% of customers and 81% of revenue in one bucket), so applying a business guard (`≤35%` per segment) selected `K=5` for targeted retention/VIP actions.

---

## Phase 4 — Multi-Provider LLM Integration Layer (`phase4-llm-integration-layer/`)

- **Goal:** Build a reusable Python `LLMClient` interface supporting **hosted (Google Gemini)** and **local (Ollama)** models, switchable via config/UI with retries, context guards, JSONL telemetry, benchmarking, and a **Streamlit Conversation & Dashboard** (`app.py`).
- **Architecture:**
  ```
  Streamlit Dashboard (app.py: Chat Gemini/Ollama · Logs · Benchmark · Tokens)
         │
         ▼
     LLMClient (retries, backoff, logs/llm_calls.jsonl)
         │
         ▼
    LLMProvider (context guard, timing, cost calc) ◄── register_provider()
    ├── GeminiProvider (hosted HTTPS via httpx)
    ├── OllamaProvider (local REST /api/chat)
    └── MockProvider   (offline pytest suite)
  ```
- **Stack:** Python, `httpx`, PyYAML, Streamlit, Pandas, Pytest (26 offline unit + `AppTest` checks).
- **Limitations:**
  - Synchronous blocking calls (no token streaming or async batching).
  - Pre-call token guard uses `chars/4` unless `tiktoken` is installed.
  - Gemini free tier imposes rate/daily caps (`min_interval_s: 5.0`); local JSONL logs lack rotation or concurrent DB locking.
- **Business Trade-offs:**
  - **Provider abstraction (`LLMProvider`) vs. direct vendor SDKs:** Eliminates vendor lock-in and centralizes retries, cost visibility, and compliance logging in one place, at the cost of exposing lowest-common-denominator features instead of vendor-specific extensions.

---

## Phase 5 — AI Evaluation & Validation Dashboard (`phase5-ai-eval-dashboard/`)

- **Goal:** Compare local Ollama models on a **40-question golden dataset** using identical prompts, measure **accuracy, relevance, latency, and failure rate** from scratch, and compare custom scores against **RAGAS** and **DeepEval** in a 4-tab Streamlit dashboard.
- **Architecture:**
  ```
  40-Q Golden Dataset ─► Sequential Ollama Runner (temp=0, seed=42)
                              ├──► Custom Metrics (fact match, F1, nomic-embed-text relevance, groundedness, latency)
                              ├──► RAGAS (Faithfulness, ResponseRelevancy, FactualCorrectness, SemanticSimilarity)
                              └──► DeepEval (AnswerRelevancy, Faithfulness, G-Eval Correctness)
                                       │
                                       ▼
                            results/run_*/ ─► 4-Tab Streamlit Dashboard (Leaderboard, Frameworks, Inspector, Dataset)
  ```
- **Stack:** Streamlit, Plotly, Pandas, Requests, `ragas==0.2.15`, `deepeval>=2.5,<4`, `langchain-ollama`.
- **Limitations:**
  - Small local LLM judges run slowly on CPU and occasionally produce malformed JSON (`NaN` / partial coverage).
  - Rule-based `accuracy` checks keyword groups and word limits, so it under-scores valid paraphrases without expected terms.
  - Sequential single-host execution avoids VRAM contention but limits evaluation speed.
- **Business Trade-offs:**
  - **Custom deterministic metrics vs. LLM-as-a-Judge (RAGAS/DeepEval):** Deterministic metrics run in milliseconds, cost zero judge tokens, and are 100% reproducible for CI regression gates; LLM judges capture semantic nuance and faithfulness at 10–100x higher latency. Running both exposes blind spots in either approach.

---

## Phase 6 — Database Chat & Documentation RAG (`phase6-database-document-chat/`)

- **Goal:** Build a dual-mode enterprise chatbot in Streamlit: (1) **Natural-language-to-SQL** over an OpenCart-inspired PostgreSQL schema and (2) **Document RAG** over uploaded PDF/DOCX/TXT/Markdown files.
- **Architecture:**
  ```
  Streamlit UI (app.py)
   ├── Database Chat: Question ─► Qwen 2.5 7B (SQL) ─► SQLGlot AST Validator ─► PostgreSQL READ-ONLY role
   └── Document Chat: Docs ─► Chunker ─► nomic-embed-text ─► ChromaDB ─► Top-K (max distance) ─► Qwen (cited)
  ```
- **Stack:** Streamlit, PostgreSQL 14+, SQLAlchemy + `psycopg`, SQLGlot, ChromaDB, PyMuPDF, `python-docx`, Ollama (`qwen2.5:7b`, `nomic-embed-text`).
- **Limitations:**
  - No OCR for scanned PDFs; fixed character/sentence chunking without table-specific parsing or reranking.
  - `RAG_MAX_DISTANCE` (0.55) is corpus-dependent and requires calibration per domain.
  - SQL chat returns raw SQL + result tables rather than full narrative BI reports; compact teaching schema rather than full production OpenCart.
- **Business Trade-offs:**
  - **Defense-in-depth read-only SQL vs. unconstrained LLM SQL:** Restricting SQLGlot to single `SELECT` queries + enforcing a PostgreSQL `SELECT`-only role with `statement_timeout` prevents destructive mutations, trading multi-step analytical writes for strict data safety.
  - **Strict distance threshold ("I don't know"):** Prevents hallucinated answers on out-of-scope questions, at the risk of higher abstention if threshold tuning is too tight.

---

## Phase 7 — Lookbook: Visual Product Search & Recommendations (`phase7-visual-product-search/`)

- **Goal:** Build a full-stack AI e-commerce discovery platform supporting **text & image search**, **activity-driven recommendations**, a **2-stage AI Gift Advisor**, and an **Admin CMS**—running 100% locally.
- **Architecture:**
  ```
  Browser SPA (frontend/) ◄──JSON──► FastAPI (app/routers/, app/services/)
                                       ├──► PostgreSQL 16 + pgvector (HNSW cosine indexes)
                                       ├──► SigLIP 2 (768-d image & text↔image)
                                       ├──► MiniLM   (384-d text semantic)
                                       └──► Ollama · Qwen (2-stage Gift Advisor)
  ```
- **Stack:** FastAPI, SQLAlchemy, PostgreSQL + `pgvector`, PyTorch, Transformers (`google/siglip2-base-patch16-224`), SentenceTransformers (`all-MiniLM-L6-v2`), Ollama (`qwen2.5:3b`), JWT + bcrypt, Docker Compose.
- **Limitations:**
  - Collaborative co-viewing signals need multi-user traffic; single-user setups rely on visual/semantic similarity and onboarding interests.
  - Blurry catalogue images weaken visual search accuracy; imported datasets carry synthetic demo prices.
  - CPU execution incurs 20–60s cold-start/first-reply latency; candidate pool cap (`SEARCH_POOL_CAP=1000`) targets small-to-medium catalogues.
- **Business Trade-offs:**
  - **Data-driven relevance calibration (noise floor + robust z-score) vs. fixed Top-K:** Prevents returning irrelevant junk when a user uploads an unrelated photo or types gibberish ("No products found"), improving user trust over forcing `K=10` results.
  - **Grounded 2-stage Gift Advisor (LLM → Search Engine → LLM → ID Validation):** Eliminates hallucinated products and prices by constraining final picks strictly to retrieved database IDs, trading creative open-ended chat for 100% catalogue accuracy.

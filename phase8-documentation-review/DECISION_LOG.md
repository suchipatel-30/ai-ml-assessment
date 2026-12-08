# Technology & Model Decision Log

Chronological record of key architecture, framework, database, and model choices across **Phases 1–7**.

## Summary Index

| ID | Phase | Decision | Chosen Option | Key Alternative(s) |
|---|---|---|---|---|
| DEC-01 | 1 | Package & config validation | `src/` layout + Pydantic Settings + Registry | Flat scripts + `os.getenv` |
| DEC-02 | 2 | Service vs. UI framework split | FastAPI for APIs; Streamlit/Gradio for AI UIs | Flask/Django for everything |
| DEC-03 | 3 | Email triage model | TF-IDF (word+char) + `LinearSVC` | Fine-tuned BERT / LLM API |
| DEC-04 | 3 | Customer segmentation count | K-Means with business guard (`K=5`) | Pure statistical optimum (`K=4`) |
| DEC-05 | 3 | Search strategy | Hybrid (TF-IDF + semantic embeddings) | Pure keyword or pure dense vector |
| DEC-06 | 4 | Multi-provider LLM pattern | Template Method (`LLMProvider`) + `httpx` | Vendor SDKs (`google-genai`, `openai`) |
| DEC-07 | 4 | Interactive LLM chat UI | Streamlit multi-turn dashboard (`app.py`) | CLI `chat` subcommand |
| DEC-08 | 5 | Evaluation dual-layer | Custom deterministic metrics + RAGAS/DeepEval | LLM-judge only or regex only |
| DEC-09 | 5 | Local judge & embedding stack | `qwen2.5:7b` + `nomic-embed-text` (Ollama) | Hosted OpenAI judge (`gpt-4o`) |
| DEC-10 | 6 | Text-to-SQL safety boundary | PostgreSQL read-only role + SQLGlot AST check | Regex keyword blocking |
| DEC-11 | 6 | Local RAG vector store | ChromaDB persistent local collection | Managed Pinecone / Weaviate |
| DEC-12 | 7 | Multimodal & vector DB stack | SigLIP 2 + MiniLM + `pgvector` HNSW | CLIP + separate Qdrant service |
| DEC-13 | 7 | Relevance & recommender tuning | Calibrated noise floor + RRF + MMR | Fixed `top_k=10` + raw cosine |

---

## Detailed Decisions

### DEC-01 — `src/` Package Layout, Pydantic Config & Auto-Discovered Registries (Phase 1)
- **Context:** Needed a reusable foundation supporting dev/staging/prod environments and extensible file readers/writers.
- **Decision:** Adopted `pyproject.toml` (`hatchling`), Pydantic `BaseSettings`, dependency injection in `FileProcessor`, and decorator-based registries (`@reader_registry.register()`).
- **Alternatives:** Ad-hoc CLI scripts with `argparse` + manual `if/elif` extension checks.
- **Trade-off:** Higher initial file count, but adding a new format (e.g., XML) requires one standalone file with zero edits to core code.

### DEC-02 — Framework Specialization: FastAPI vs. Streamlit/Gradio/Flask/Django (Phase 2)
- **Context:** Implemented the same text analyzer in all five frameworks to evaluate developer ergonomics and deployment fit.
- **Decision:** Standardize on **FastAPI** for production REST/JSON backends (used again in Phase 7) and **Streamlit** for internal data/AI dashboards and RAG prototypes (used in Phases 4, 5, and 6).
- **Alternatives:** Django (heavyweight when ORM/admin aren't required) or Flask (requires manual Pydantic/OpenAPI wiring).
- **Trade-off:** FastAPI lacks a rich built-in dashboard UI; Streamlit lacks production REST API routing—pairing each to its strength keeps codebases concise.

### DEC-03 — TF-IDF + `LinearSVC` for Email Priority Classification (Phase 3)
- **Context:** Classify support/work emails into High / Medium / Low with class imbalance (21% / 35% / 44%).
- **Decision:** Combined word (1–2) + char (3–5) TF-IDF features with metadata features using `LinearSVC`, evaluated via macro-F1 (0.936 on held-out synthetic split).
- **Alternatives:** Zero-shot LLM classification or fine-tuned DistilBERT.
- **Trade-off:** Misses deep contextual nuance compared to transformers, but trains in seconds, runs in <1 ms on CPU, and yields interpretable top features (`top_features.txt`).

### DEC-04 — K-Means `K=5` via Business Guardrails over Pure Silhouette `K=4` (Phase 3)
- **Context:** RFM customer segmentation showed highest statistical silhouette at `K=4` (0.467), which merged Loyal Regulars into Champions (39% of customers, 81% of revenue).
- **Decision:** Enforced business guards (max 35% customers per cluster, ARI stability ≥ 0.90) to select `K=5` (silhouette 0.41, stability 0.995).
- **Alternatives:** Unconstrained `K=4` or DBSCAN (sensitive to density tuning across log-RFM).
- **Trade-off:** Slightly lower silhouette score in exchange for five actionable marketing playbooks.

### DEC-05 — Hybrid Retrieval over Pure TF-IDF or Pure Embeddings (Phase 3 & Phase 7)
- **Context:** `04_similarity_demo` showed TF-IDF scores 0.00 Hit@1 on paraphrased semantic queries while dense vectors miss exact identifiers (`ERR_5021`).
- **Decision:** Combine lexical matching with dense embeddings (50/50 hybrid in Phase 3; Reciprocal Rank Fusion of MiniLM + SigLIP + keyword match in Phase 7).
- **Alternatives:** BM25/TF-IDF alone or vector search alone.
- **Trade-off:** Slightly more complex scoring pipeline, but avoids blind spots on both paraphrased intent and exact product codes/skus.

### DEC-06 — Lightweight `LLMProvider` Template Method + `httpx` (Phase 4)
- **Context:** Needed one application interface (`LLMClient`) across hosted Gemini and local Ollama without heavy framework lock-in.
- **Decision:** Built a pure-Python abstract `LLMProvider` using `httpx` directly against Gemini REST and Ollama `/api/chat`, with shared context-window checks, retries, and JSONL call logging.
- **Alternatives:** LangChain `BaseChatModel` or LiteLLM.
- **Trade-off:** Requires maintaining thin HTTP adapters per provider (~60–100 lines each), but eliminates dependency bloat, opaque abstractions, and breaking SDK churn.

### DEC-07 — Streamlit Multi-Turn UI over CLI Conversation (Phase 4)
- **Context:** Interactive multi-turn chat and telemetry inspection are easier to evaluate visually than one-off CLI commands.
- **Decision:** Removed CLI `chat` and built `app.py` with a live Gemini/Ollama switcher, session metrics, call-log analytics, and benchmark runner, keeping CLI only for batch `compare`, `stats`, and `tokens`.
- **Alternatives:** Interactive terminal REPL.
- **Trade-off:** Requires running a local web server (`streamlit run app.py`), but unifies conversation testing and observability in one place.

### DEC-08 — Custom Deterministic Metrics Paired with RAGAS & DeepEval (Phase 5)
- **Context:** Pure LLM judges are slow and non-deterministic locally; pure keyword matching misses valid paraphrasing.
- **Decision:** Run fast deterministic metrics (`accuracy`, token F1, `nomic-embed-text` relevance, groundedness, latency, failure rate) on every run, with optional RAGAS and DeepEval scoring + Pearson/Spearman agreement analysis on top.
- **Alternatives:** Hosted G-Eval only or regex checks only.
- **Trade-off:** Two scoring layers add code (`metrics.py` + `ragas_runner.py` + `deepeval_runner.py`), but deliver instant CI speed plus deep semantic validation.

### DEC-09 — Local `qwen2.5:7b` Judge & `nomic-embed-text` for Evaluation (Phase 5 & Phase 6)
- **Context:** Needed reproducible, zero-API-cost evaluation and RAG without sending private data to external clouds.
- **Decision:** Standardized on `qwen2.5:7b` (with JSON schema / `format="json"` and `num_ctx=8192`) and `nomic-embed-text` via connection-pooled Ollama.
- **Alternatives:** OpenAI `gpt-4o` judge or smaller 3B judges.
- **Trade-off:** Slower than cloud APIs and occasional malformed judge JSON on complex prompts, but 100% private and free to iterate offline.

### DEC-10 — PostgreSQL Read-Only Role + SQLGlot AST Validation (Phase 6)
- **Context:** Natural-language-to-SQL carries prompt-injection and destructive-query risk (`DROP`, `DELETE`, `UPDATE`).
- **Decision:** Parse generated SQL with `sqlglot` (PostgreSQL dialect, single `SELECT`, table/schema allowlist, forced `LIMIT`) **and** execute via a dedicated PostgreSQL login with `SELECT`-only grants inside `SET TRANSACTION READ ONLY` and `statement_timeout`.
- **Alternatives:** Prompt-only instructions or regex blacklists.
- **Trade-off:** Blocks multi-statement CTE/write workflows, but guarantees database integrity even if the LLM misbehaves.

### DEC-11 — ChromaDB Local Persistence for Document RAG (Phase 6)
- **Context:** Document chat needed zero-ops persistent vector storage for uploaded PDF/DOCX/TXT/Markdown files.
- **Decision:** Embedded `chromadb` persisted to `./storage/chroma` with cosine distance filtering (`RAG_MAX_DISTANCE=0.55`).
- **Alternatives:** Setting up a second PostgreSQL vector schema or hosted vector DB.
- **Trade-off:** Single-node file-backed persistence suits single-team/local workloads; multi-replica production would migrate to `pgvector` or a dedicated vector service.

### DEC-12 — Unified PostgreSQL + `pgvector` (HNSW) + SigLIP 2 + MiniLM (Phase 7)
- **Context:** Visual product search required storing relational catalog/user/interaction tables alongside 768-d image vectors and 384-d text vectors.
- **Decision:** Used PostgreSQL 16 with `pgvector` HNSW indexes, pairing `google/siglip2-base-patch16-224` (shared text↔image space) with `all-MiniLM-L6-v2` (fine-grained text semantics) and `qwen2.5:3b` (gift advisor).
- **Alternatives:** Separate relational DB + Qdrant/Milvus + OpenAI Vision/Embeddings.
- **Trade-off:** Single database simplifies transactions and Docker deployment, while local PyTorch models require ~4–8 GB RAM and CPU warm-up time.

### DEC-13 — Statistical Calibration, RRF & MMR over Fixed Top-K (Phase 7)
- **Context:** Fixed `top_k` returns garbage on nonsense queries and near-duplicate items in recommendation rows.
- **Decision:** Learn noise floors at startup + apply robust z-score filtering (`RELEVANCE_Z_MIN=3.0`), fuse multi-signal rankings with Reciprocal Rank Fusion (RRF), and diversify with Maximal Marginal Relevance (`REC_MMR_LAMBDA=0.75`).
- **Alternatives:** Hardcoded cosine cutoffs (e.g., `> 0.30`) and weighted score sums.
- **Trade-off:** Calibration adds startup computation (~40 gibberish probes), but adapts automatically as the catalog grows without manual score tuning.

# AI/ML Assessment Portfolio

Eight standalone projects covering Python engineering, web frameworks, classical ML, LLM integration, evaluation, database and document chat, product search, and technical documentation.

## Projects

| Phase | Project | Main tools | Setup guide |
|---|---|---|---|
| 1 | File processing engine | Python, Pydantic | [Phase 1](phase1-python-starter/README.md) |
| 2 | Web framework comparison | FastAPI, Flask, Django, Streamlit, Gradio | [Phase 2](phase2_frameworks_and_deployment/README.md) |
| 3 | Vectors and ML projects | scikit-learn, SciPy, Gensim | [Phase 3](phase3_ml_vector_projects/README.md) |
| 4 | Multi-provider LLM layer | Gemini, Ollama, Streamlit | [Phase 4](phase4-llm-integration-layer/README.md) |
| 5 | LLM evaluation dashboard | Ollama, RAGAS, DeepEval, Streamlit | [Phase 5](phase5-ai-eval-dashboard/README.md) |
| 6 | Database and document chat | PostgreSQL, Ollama, ChromaDB, Streamlit | [Phase 6](phase6-database-document-chat/README.md) |
| 7 | Visual product search | FastAPI, PostgreSQL, pgvector, Ollama | [Phase 7](phase7-visual-product-search/README.md) |
| 8 | Portfolio review and research | Markdown documentation | [Phase 8](phase8-documentation-review/README.md) |

## General setup

- Use Python 3.10 or newer. Check each phase README for version-specific requirements.
- Create a separate virtual environment for each Python project; phases are not installed as one combined application.
- Phase 4 supports Gemini or Ollama; Phases 5–7 use local Ollama models. Phase 2 optionally supports Docker, while Phases 6 and 7 need PostgreSQL (Phase 7 also offers Docker Compose).
- Copy `.env.example` to `.env` where provided and add your own settings. Never commit `.env` files or API keys.

Start with the README linked above for the phase you want to run. Phase 8 contains the [portfolio](phase8-documentation-review/PORTFOLIO.md), [decision log](phase8-documentation-review/DECISION_LOG.md), [model research](phase8-documentation-review/MODEL_RESEARCH.md), and [presentation](phase8-documentation-review/PRESENTATION.md).

# Phase 6 — Database and Document Chat

A Streamlit app with natural-language database reads and writes plus document question-answering using local Ollama models and a persistent FAISS index.

## Fastest way: Docker (one command)

Install Docker Desktop, then from this folder run:

```bash
docker compose up --build
```

This starts PostgreSQL (with all 13 tables, sample data and the app role) and the app. The app uses
the Ollama server at `http://192.168.1.195:11434`; make sure `gpt-oss:20b` and `nomic-embed-text`
are available there. When it finishes, open **http://localhost:8501**.

- Stop: `Ctrl+C`, or `docker compose down`
- Start again later: `docker compose up`
- Reset the database and app document index: `docker compose down -v`
- To point at a different Ollama server, change `OLLAMA_BASE_URL` in `docker-compose.yml`.
- Dev passwords (`postgres` / `admin123`) are for local use only; change them before exposing anything.

## What's in the app

- **🗄️ Database** — ask in plain English to query, join, insert, update or delete records. SQL is validated against
  the app tables and the configured role has matching database permissions. Browse every table, inspect columns,
  page through live rows and download a page as CSV. `gpt-oss:20b` writes SQL only; query results are formatted directly from
  returned database values without a second LLM response call.
- **📚 Document Chat** — upload PDF/DOCX/TXT/MD and ask grounded questions with citations. FAISS stores normalized
  embeddings for cosine-similarity search; source/page/heading metadata is persisted beside the index. Choose Ollama
  or Groq for streamed answer generation; embeddings stay on Ollama.
- **ℹ️ How it works** — chunking, why `nomic-embed-text`, which model embeds document queries, which model writes SQL, and
  the full database-chat workflow (also in `docs/how_it_works.md`).

## Manual setup (without Docker)

### Requirements

- Python 3.10 or newer
- PostgreSQL 14 or newer
- Ollama installed and running

Download the configured models:

```bash
ollama pull gpt-oss:20b
ollama pull nomic-embed-text
```

### Set up PostgreSQL

Create the database and load the sample schema and data from this directory:

```bash
psql -U postgres -c "CREATE DATABASE opencart_phase6;"
psql -U postgres -d opencart_phase6 -f database/schema.sql
psql -U postgres -d opencart_phase6 -f database/sample_data.sql
```

As a PostgreSQL administrator, change the example password in `database/create_app_role.sql` (and in `DATABASE_URL`), then run:

```bash
psql -U postgres -d opencart_phase6 -f database/create_app_role.sql
```

Use the same role, password, host, and database in `DATABASE_URL`. Do not run the app with the PostgreSQL superuser.

### Install and run

From this directory:

```bash
python -m venv .venv
source .venv/bin/activate       # Windows: .venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
cp .env.example .env            # Windows: Copy-Item .env.example .env
```

Edit `.env` so `DATABASE_URL` matches the `phase6_app` role, then launch the app:

```bash
streamlit run app.py
```

Upload PDF, DOCX, TXT, or Markdown files in the Document Chat tab. The database chat uses the sample ecommerce schema. Scanned PDFs need OCR, which is not included.

The document index is stored under `FAISS_DIR` (default `./storage/faiss`). Existing Chroma data is not migrated;
upload and ingest those source files again to build the FAISS index.

To use Groq for Document Chat answers, create a Groq API key, put it in `GROQ_API_KEY` in `.env`, restart the app,
then select **Groq API** in the Document Chat tab. `GROQ_MODEL` defaults to `openai/gpt-oss-20b`; model access and
free-plan rate limits depend on your Groq account. Database SQL generation and document embeddings continue to use Ollama.

> Upgrading an existing database from the older 8-table version? The schema gained 5 tables and 2 columns, so drop and
> recreate `opencart_phase6` with the three `psql` commands above (or `docker compose down -v`).

## Tests

```bash
python -m pytest
```

# Phase 6 — Database and Document Chat

A Streamlit app with read-only natural-language database queries and document question-answering using local Ollama models and ChromaDB.

## Requirements

- Python 3.10 or newer
- PostgreSQL 14 or newer
- Ollama installed and running

Download the configured models:

```bash
ollama pull qwen2.5:7b
ollama pull nomic-embed-text
```

## Set up PostgreSQL

Create the database and load the sample schema and data from this directory:

```bash
psql -U postgres -c "CREATE DATABASE opencart_phase6;"
psql -U postgres -d opencart_phase6 -f database/schema.sql
psql -U postgres -d opencart_phase6 -f database/sample_data.sql
```

As a PostgreSQL administrator, change the example password in `database/create_readonly_role.sql`, then run:

```bash
psql -U postgres -d opencart_phase6 -f database/create_readonly_role.sql
```

Use the same role, password, host, and database in `DATABASE_URL`. Do not run the app with the PostgreSQL superuser.

## Install and run

From this directory:

```bash
python -m venv .venv
source .venv/bin/activate       # Windows: .venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
cp .env.example .env            # Windows: Copy-Item .env.example .env
```

Edit `.env` so `DATABASE_URL` matches the read-only PostgreSQL role, then launch the app:

```bash
streamlit run app.py
```

Upload PDF, DOCX, TXT, or Markdown files in the Document Chat tab. The database chat uses the sample ecommerce schema. Scanned PDFs need OCR, which is not included.

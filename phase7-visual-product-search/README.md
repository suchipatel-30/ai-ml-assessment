# Phase 7 — Lookbook Product Search

A FastAPI application for visual and text product search, activity-based recommendations, and an Ollama gift assistant. The frontend is served by the API.

## Requirements

- Python 3.10–3.12
- PostgreSQL 14 or newer with the `pgvector` extension, or Docker Compose
- Ollama for the gift assistant
- About 4–8 GB of RAM for the embedding models; first startup downloads model weights

## Local setup

Create a PostgreSQL database and enable pgvector:

```bash
psql -U postgres -c "CREATE DATABASE visualsearch;"
psql -U postgres -d visualsearch -c "CREATE EXTENSION IF NOT EXISTS vector;"
```

From this directory, install Python dependencies and configure the app:

```bash
python -m venv .venv
source .venv/bin/activate       # Windows: .venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install torch --index-url https://download.pytorch.org/whl/cpu
python -m pip install -r requirements.txt
cp .env.example .env            # Windows: Copy-Item .env.example .env
```

Edit `.env`: set `DATABASE_URL` for your PostgreSQL password, and change `SECRET_KEY`, `ADMIN_EMAIL`, and `ADMIN_PASSWORD` before the first run. Keep `UPLOAD_DIR=./data/uploads` for local use.

Install and start Ollama, then pull the configured chat model:

```bash
ollama pull qwen2.5:3b
```

Start the app:

```bash
python -m uvicorn app.main:app --reload
```

Open `http://localhost:8000`; API docs are at `http://localhost:8000/docs`. The first start downloads the image and text embedding models. The admin account is created once using the values in `.env`; changing them later does not update an existing account.

To add demo products, open a second terminal with the environment active and run `python -m scripts.import_catalog --source dummyjson`. The importer uses `admin@example.com` and `Admin@12345` by default; if you changed the admin credentials, pass them with `--email` and `--password`.

## Docker setup

Docker Compose starts PostgreSQL with pgvector, Ollama, and the API. From this directory:

```bash
cp .env.example .env
```

Set a strong `SECRET_KEY` and admin credentials in `.env`, then run:

```bash
docker compose up --build -d
docker compose exec ollama ollama pull qwen2.5:3b
```

Open `http://localhost:8000`. Stop the containers with `docker compose down`; persistent database and uploaded data are stored in Docker volumes.

## More information

See [project documentation](docs/PROJECT_DOCUMENTATION.md) for architecture and [scripts/](scripts/) for optional catalogue import and maintenance tools. Imported third-party catalogues may use demo prices rather than current retail prices.

# Phase 2 — Web Framework Comparison

Five small applications implement the same text analyzer using FastAPI, Flask, Django, Streamlit, and Gradio. Each reports character and word counts plus a simple lexicon-based sentiment score.

## Requirements

- Python 3.10 or newer, or Docker with the Compose plugin

## Run one application locally

From this directory, create and activate an environment:

```bash
python -m venv .venv
source .venv/bin/activate       # Windows: .venv\Scripts\activate
python -m pip install --upgrade pip
```

Install the selected app's requirements and run it:

| App | Commands | URL |
|---|---|---|
| FastAPI | `python -m pip install -r poc_fastapi/requirements.txt`<br>`python -m uvicorn main:app --reload --app-dir poc_fastapi` | `http://localhost:8000` |
| Flask | `python -m pip install -r poc_flask/requirements.txt`<br>`python poc_flask/app.py` | `http://localhost:5000` |
| Django | `python -m pip install -r poc_django/requirements.txt`<br>`python poc_django/manage.py runserver 8001` | `http://localhost:8001` |
| Streamlit | `python -m pip install -r poc_streamlit/requirements.txt`<br>`python -m streamlit run poc_streamlit/app.py` | `http://localhost:8501` |
| Gradio | `python -m pip install -r poc_gradio/requirements.txt`<br>`python poc_gradio/app.py` | `http://localhost:7860` |

Run one app per terminal. FastAPI's interactive API docs are at `http://localhost:8000/docs`.

## Run all apps with Docker

From this directory:

```bash
docker compose up --build
```

Stop the services with `Ctrl+C`. See [docs/03_Docker_Deployment.md](docs/03_Docker_Deployment.md) for deployment notes.

## Notes

The sentiment analyzer uses a small word list for demonstration; it is not a trained sentiment model. Framework guides are in `docs/`.

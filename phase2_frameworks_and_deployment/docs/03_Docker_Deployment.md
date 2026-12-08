# Docker Deployment Guide

Chosen POC for the main walkthrough: **FastAPI** (small image, health check, runs as non-root user).
Every other POC has its own `Dockerfile` and follows the same steps; `docker-compose.yml` runs all five together.

## Prerequisites
- Docker Desktop (Windows/macOS) or Docker Engine (Linux), verified with `docker --version`.

## Steps (FastAPI)

**1. Look at the Dockerfile** (`poc_fastapi/Dockerfile`)
```dockerfile
FROM python:3.12-slim                     # small official Python base image
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt   # dependencies first => cached layer
COPY . .
RUN useradd -m appuser && chown -R appuser /app
USER appuser                              # do not run as root
EXPOSE 8000
HEALTHCHECK CMD python -c "import urllib.request as u; u.urlopen('http://localhost:8000/health')" || exit 1
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
```
Why `--host 0.0.0.0`: inside a container, `127.0.0.1` is unreachable from your machine.

**2. Build the image**
```bash
cd poc_fastapi
docker build -t text-analyzer-fastapi .
```

**3. Run the container**
```bash
docker run -d --name analyzer -p 8000:8000 text-analyzer-fastapi
```
`-p HOST:CONTAINER` maps port 8000 to your machine.

**4. Verify**
```bash
curl http://localhost:8000/health
# {"status":"ok"}

curl -X POST http://localhost:8000/analyze \
     -H "Content-Type: application/json" \
     -d '{"text": "I love this great product"}'
# {"characters":25,"words":5,"positive_hits":2,"negative_hits":0,"sentiment_score":2,"sentiment":"positive"}
```
Browser analyzer: http://localhost:8000 or http://localhost:8000/analyze  
Interactive API docs: http://localhost:8000/docs

**5. Inspect and stop**
```bash
docker ps                    # running containers (STATUS shows "healthy" after the check passes)
docker logs analyzer         # application logs
docker stop analyzer && docker rm analyzer
```

## Run all five POCs at once
```bash
docker compose up --build        # from the project root
```
| POC | URL |
|---|---|
| FastAPI | http://localhost:8000 or /analyze (browser analyzer) · http://localhost:8000/docs (API docs) |
| Flask | http://localhost:5000 |
| Django | http://localhost:8001 |
| Streamlit | http://localhost:8501 |
| Gradio | http://localhost:7860 |

Stop with `docker compose down`.

## Troubleshooting
| Symptom | Fix |
|---|---|
| `port is already allocated` | Change the left side of `-p`, e.g. `-p 8080:8000` |
| Page unreachable from host | App must bind `0.0.0.0`, not `127.0.0.1` |
| Build is slow every time | Keep `COPY requirements.txt` + `pip install` before `COPY . .` |
| Django `DisallowedHost` | Set `DJANGO_ALLOWED_HOSTS` env var |

## Production notes
- Set a real `DJANGO_SECRET_KEY` and `DJANGO_DEBUG=0` for Django; never commit secrets.
- Put a reverse proxy (Nginx/Caddy/cloud load balancer) with HTTPS in front.
- Push to a registry (`docker tag` + `docker push`) to deploy on a cloud service (AWS ECS/App Runner, Google Cloud Run, Azure Container Apps, Render).

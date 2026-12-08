from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, field_validator

from analyzer import analyze

app = FastAPI(title="Text Analyzer (FastAPI POC)", version="1.0.0")

PAGE = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Text Analyzer — FastAPI</title>
  <style>
    body { font: 16px system-ui, sans-serif; max-width: 720px; margin: 3rem auto; padding: 0 1rem; }
    textarea { box-sizing: border-box; width: 100%; padding: .75rem; }
    button { margin-top: .75rem; padding: .55rem 1rem; cursor: pointer; }
    pre { padding: 1rem; background: #f3f4f6; overflow: auto; }
    #error { color: #b42318; }
  </style>
</head>
<body>
  <h1>Text Analyzer — FastAPI</h1>
  <p>Enter text to see its character and word counts and lexicon-based sentiment.</p>
  <form id="analyzer-form">
    <label for="text">Text</label>
    <textarea id="text" rows="6" placeholder="I love this great product" required></textarea>
    <button type="submit">Analyze</button>
  </form>
  <p id="error" role="alert"></p>
  <pre id="result" hidden></pre>
  <p><a href="/docs">Open the JSON API documentation</a></p>
  <script>
    const form = document.querySelector('#analyzer-form');
    form.addEventListener('submit', async (event) => {
      event.preventDefault();
      const error = document.querySelector('#error');
      const result = document.querySelector('#result');
      error.textContent = '';
      result.hidden = true;
      try {
        const response = await fetch('/analyze', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ text: document.querySelector('#text').value })
        });
        const data = await response.json();
        if (!response.ok) throw new Error(data.detail?.[0]?.msg || 'Unable to analyze text.');
        result.textContent = JSON.stringify(data, null, 2);
        result.hidden = false;
      } catch (err) {
        error.textContent = err.message;
      }
    });
  </script>
</body>
</html>"""


class TextIn(BaseModel):
    text: str

    @field_validator("text")
    @classmethod
    def text_must_not_be_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("text must contain at least one non-whitespace character")
        return value


@app.get("/", response_class=HTMLResponse)
def index():
    return PAGE


@app.get("/analyze", response_class=HTMLResponse, include_in_schema=False)
def analyzer_page():
    """Serve the browser UI when someone opens /analyze directly."""
    return PAGE


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/analyze")
def analyze_text(payload: TextIn):
    return analyze(payload.text)

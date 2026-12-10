"""A tiny fake Ollama server (same REST shape) so the pipeline can be tested without GPUs/models."""
from __future__ import annotations

import hashlib
import json
import re
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

DATA = json.loads((Path(__file__).resolve().parent.parent / "data" / "golden_dataset.json").read_text())
BY_Q = {d["question"]: d for d in DATA}
MODELS = ["mock-good", "mock-ok", "mock-slow", "mock-flaky"]


def _h(text: str) -> int:
    return int(hashlib.md5(text.encode()).hexdigest(), 16)


def _embed(text: str, dim: int = 64) -> list[float]:
    v = [0.0] * dim
    for tok in re.findall(r"[a-z0-9]+", text.lower()):
        v[_h(tok) % dim] += 1.0
    return v


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):  # silence
        pass

    def _send(self, code, obj):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/api/tags":
            self._send(200, {"models": [{"name": m} for m in MODELS]})
        else:
            self._send(404, {"error": "not found"})

    def do_POST(self):
        payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if self.path == "/api/embed":
            self._send(200, {"embeddings": [_embed(t) for t in payload["input"]]})
            return
        if self.path != "/api/chat":
            self._send(404, {"error": "not found"})
            return
        model = payload["model"]
        if model not in MODELS:
            self._send(404, {"error": f"model '{model}' not found"})
            return
        user = payload["messages"][-1]["content"]
        m = re.search(r"Question: (.*?)\nAnswer:", user, re.S)
        if not m:                                   # warm-up call
            self._send(200, {"message": {"content": "OK"}, "eval_count": 1, "eval_duration": 1_000_000,
                             "prompt_eval_count": 3, "load_duration": 500_000_000})
            return
        item = BY_Q[m.group(1).strip()]
        q_hash = _h(item["question"])
        if model == "mock-flaky" and q_hash % 5 == 0:
            self._send(500, {"error": "simulated crash"})
            return
        if model == "mock-slow":
            time.sleep(0.15)
        answer = item["reference"]
        if model == "mock-ok" and q_hash % 10 < 3:
            answer = "I am not sure about that."
        words = answer.split()
        self._send(200, {
            "message": {"role": "assistant", "content": answer},
            "prompt_eval_count": 120, "eval_count": len(words) * 2,
            "eval_duration": int(len(words) * 2 / 50 * 1e9),   # pretend 50 tokens/s
            "load_duration": 0,
        })


def start() -> tuple[HTTPServer, str]:
    srv = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_port}"

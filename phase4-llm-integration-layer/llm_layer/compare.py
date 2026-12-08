"""Benchmark providers on answer accuracy, latency, and token usage.

Accuracy: each dataset item lists acceptable answers; a response is correct if it
contains any of them (case-insensitive, whole-token match). Deterministic and
transparent, no LLM-judge bias. Extend `score()` for other metrics.
"""
from __future__ import annotations

import json
import re
import statistics
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List

from .client import LLMClient
from .config import load_config, resolve_log_path
from .call_logger import CallLogger
from .errors import LLMError
from .factory import build_provider

SYSTEM = "Answer with only the final answer, no explanation, no extra words."


def _norm(s: str) -> str:
    """Lowercase, drop thousands separators, split into word tokens (keeps e-mails, decimals, accents)."""
    s = re.sub(r"(?<=\d),(?=\d{3})", "", s.lower())
    return " ".join(re.findall(r"[\w@+\-]+(?:\.[\w@+\-]+)*", s))


def score(response: str, accepted: List[str]) -> bool:
    r = f" {_norm(response)} "
    return any(f" {_norm(a)} " in r or _norm(a) == _norm(response) for a in accepted)


def _pct(vals: List[float], p: float) -> float:
    if not vals:
        return 0.0
    vals = sorted(vals)
    return vals[min(len(vals) - 1, int(round(p * (len(vals) - 1))))]


def run_comparison(config_path: str, provider_names: List[str], dataset_path: str,
                   limit: int | None = None, log_path: str | None = None) -> Dict[str, Any]:
    cfg = load_config(config_path)
    items = json.loads(Path(dataset_path).read_text())[: limit or None]
    logger = CallLogger(log_path or resolve_log_path(cfg, config_path))
    results: Dict[str, Any] = {}

    for name in provider_names:
        prov = build_provider(name, cfg)
        cc = cfg.get("client", {})
        client = LLMClient(prov, logger, cc.get("max_retries", 3), max(cc.get("backoff_seconds", 1.0), 2.0))
        rows, lat, in_t, out_t, correct, errors = [], [], 0, 0, 0, 0
        for it in items:
            try:
                r = client.chat(it["prompt"], system=SYSTEM, max_tokens=256, tag=f"bench:{it['id']}")
            except LLMError as e:
                errors += 1
                rows.append({
                    "id": it["id"], "category": it.get("category", ""),
                    "prompt": it["prompt"], "accepted": it.get("accepted", []),
                    "error": str(e)[:200], "correct": False,
                })
                continue
            ok = score(r.text, it["accepted"])
            correct += ok
            lat.append(r.latency_s)
            in_t += r.usage.input_tokens
            out_t += r.usage.output_tokens
            rows.append({
                "id": it["id"], "category": it.get("category", ""),
                "prompt": it["prompt"], "accepted": it.get("accepted", []),
                "answer": r.text.strip(),
                "correct": ok, "latency_s": round(r.latency_s, 3),
            })
        n = len(items)
        results[name] = dict(
            model=prov.model, questions=n, errors=errors, correct=correct,
            accuracy=correct / n if n else 0.0,
            avg_latency_s=statistics.mean(lat) if lat else 0.0,
            p95_latency_s=_pct(lat, 0.95),
            input_tokens=in_t, output_tokens=out_t,
            rows=rows)
        prov.close()
    return {"generated_at": datetime.now().isoformat(timespec="seconds"),
            "dataset": dataset_path, "results": results}


def to_markdown(report: Dict[str, Any]) -> str:
    res = report["results"]
    names = list(res)
    dataset_by_id: Dict[str, Dict[str, Any]] = {}
    dataset_path = Path(report.get("dataset", ""))
    if dataset_path.is_file():
        try:
            dataset_by_id = {
                item["id"]: item for item in json.loads(dataset_path.read_text(encoding="utf-8"))
                if "id" in item
            }
        except (OSError, json.JSONDecodeError):
            dataset_by_id = {}
    L = [f"# Provider comparison\n", f"Generated: {report['generated_at']}  ",
         f"Dataset: `{report['dataset']}`\n",
         "| Metric | " + " | ".join(f"{n} (`{res[n]['model']}`)" for n in names) + " |",
         "|---|" + "---|" * len(names)]

    def row(label, fn):
        L.append(f"| {label} | " + " | ".join(fn(res[n]) for n in names) + " |")

    row("Accuracy", lambda r: f"{r['accuracy']*100:.1f}% ({r['correct']}/{r['questions']})")
    row("Errors", lambda r: str(r["errors"]))
    row("Avg latency", lambda r: f"{r['avg_latency_s']*1000:.0f} ms")
    row("P95 latency", lambda r: f"{r['p95_latency_s']*1000:.0f} ms")
    row("Tokens in / out", lambda r: f"{r['input_tokens']} / {r['output_tokens']}")
    ok = {n: r for n, r in res.items() if r["errors"] < r["questions"]}
    if len(ok) > 1:
        L.append("\n## Winners")
        L.append(f"- **Accuracy:** {max(ok, key=lambda n: ok[n]['accuracy'])}")
        L.append(f"- **Latency:** {min(ok, key=lambda n: ok[n]['avg_latency_s'])}")
    L.append("\n## Per-question results\n")
    L.append("| id | Question | Expected answer | " + " | ".join(names) + " |")
    L.append("|---|---|---|" + "---|" * len(names))
    reference_rows = res[names[0]]["rows"]
    for i, reference in enumerate(reference_rows):
        qid = reference["id"]
        dataset_item = dataset_by_id.get(qid, {})
        question = (reference.get("prompt") or dataset_item.get("prompt", "")).replace("|", "\\|").replace("\n", " ")
        accepted = reference.get("accepted") or dataset_item.get("accepted", [])
        expected = ", ".join(accepted).replace("|", "\\|")
        cells = []
        for n in names:
            r = res[n]["rows"][i]
            if "error" in r:
                cells.append(f"ERR: {r['error'][:120]}")
            else:
                answer = r.get("answer", "").replace("|", "\\|").replace("\n", " ")
                marker = "✅" if r["correct"] else "❌"
                cells.append(f"{marker} {answer}")
        L.append(f"| {qid} | {question} | {expected} | " + " | ".join(cells) + " |")
    return "\n".join(L) + "\n"

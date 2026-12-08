"""CLI:  python -m llm_layer <command>"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

from .call_logger import CallLogger, summarize
from .compare import run_comparison, to_markdown
from .config import load_config, resolve_log_path
from .errors import LLMError
from .tokens import estimate_tokens


def main(argv=None) -> int:
    p = argparse.ArgumentParser(
        prog="llm_layer",
        description="Multi-provider LLM integration layer (interactive conversation & dashboard: streamlit run app.py)",
    )
    p.add_argument("--config", default=None, help="path to config.yaml")
    sub = p.add_subparsers(dest="cmd", required=True)

    k = sub.add_parser("compare", help="benchmark providers on the eval dataset")
    k.add_argument("--providers", nargs="+", default=["gemini", "ollama"])
    k.add_argument("--dataset", default="datasets/eval_set.json")
    k.add_argument("--limit", type=int)
    k.add_argument("--out", default="reports")

    s = sub.add_parser("stats", help="summarise the call log (tokens, latency, cost)")

    t = sub.add_parser("tokens", help="estimate tokens + cost for a text")
    t.add_argument("text")

    a = p.parse_args(argv)
    try:
        if a.cmd == "compare":
            rep = run_comparison(a.config or "config.yaml", a.providers, a.dataset, a.limit)
            out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
            (out / f"comparison-{stamp}.json").write_text(json.dumps(rep, indent=2))
            md = to_markdown(rep)
            (out / f"comparison-{stamp}.md").write_text(md)
            print(md)
        elif a.cmd == "stats":
            cfg = load_config(a.config)
            recs = CallLogger(resolve_log_path(cfg, a.config)).read()
            for k_, v in summarize(recs).items():
                print(f"{k_}: calls={v['calls']} errors={v['errors']} in={v['input_tokens']} "
                      f"out={v['output_tokens']} avg_latency={v['avg_latency_ms']:.0f}ms "
                      f"cost=${v['cost_usd']:.6f}")
        elif a.cmd == "tokens":
            print(f"~{estimate_tokens(a.text)} tokens")
    except LLMError as e:
        print(f"Error ({type(e).__name__}): {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

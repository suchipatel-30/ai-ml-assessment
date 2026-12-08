"""Streamlit dashboard for comparing the Gemini and Ollama providers."""
from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List

import pandas as pd
import streamlit as st

from llm_layer.compare import run_comparison, to_markdown
from llm_layer.config import load_config, resolve_log_path

BASE_DIR = Path(__file__).resolve().parent
CONFIG_PATH = BASE_DIR / "config.yaml"
DATASET_PATH = BASE_DIR / "datasets" / "eval_set.json"
REPORTS_DIR = BASE_DIR / "reports"
PROVIDER_LABELS = {"gemini": "Gemini", "ollama": "Ollama"}


def list_saved_reports(reports_dir: Path) -> List[Path]:
    """Return comparison reports sorted newest-first."""
    if not reports_dir.exists():
        return []
    return sorted(reports_dir.glob("comparison-*.json"), reverse=True)


def _display_report(report: Dict[str, Any], report_name: str = "comparison.json") -> None:
    """Render a benchmark summary, comparison charts, and per-question results."""
    results = report.get("results", {})
    if not results:
        st.warning("This report has no provider results.")
        return

    st.caption(f"Generated: {report.get('generated_at', '')} · Dataset: {Path(report.get('dataset', '')).name}")
    rows = [
        {
            "Provider": PROVIDER_LABELS.get(name, name),
            "Model": result["model"],
            "Accuracy": f"{result['accuracy'] * 100:.1f}% ({result['correct']}/{result['questions']})",
            "Errors": result["errors"],
            "Average latency (ms)": round(result["avg_latency_s"] * 1000, 1),
            "P95 latency (ms)": round(result["p95_latency_s"] * 1000, 1),
            "Input tokens": result["input_tokens"],
            "Output tokens": result["output_tokens"],
        }
        for name, result in results.items()
    ]
    frame = pd.DataFrame(rows)
    st.dataframe(frame, hide_index=True, use_container_width=True)

    successful = {name: result for name, result in results.items() if result["errors"] < result["questions"]}
    if len(successful) > 1:
        accuracy_winner = max(successful, key=lambda name: successful[name]["accuracy"])
        latency_winner = min(successful, key=lambda name: successful[name]["avg_latency_s"])
        first, second = st.columns(2)
        first.metric("Accuracy leader", PROVIDER_LABELS.get(accuracy_winner, accuracy_winner))
        second.metric("Fastest", PROVIDER_LABELS.get(latency_winner, latency_winner))

    chart_frame = pd.DataFrame(
        [
            {
                "Provider": PROVIDER_LABELS.get(name, name),
                "Accuracy (%)": round(result["accuracy"] * 100, 1),
                "Average latency (ms)": round(result["avg_latency_s"] * 1000, 1),
                "P95 latency (ms)": round(result["p95_latency_s"] * 1000, 1),
            }
            for name, result in results.items()
        ]
    ).set_index("Provider")
    st.subheader("Comparison")
    st.bar_chart(chart_frame[["Accuracy (%)"]])
    st.bar_chart(chart_frame[["Average latency (ms)", "P95 latency (ms)"]])

    names = list(results)
    if names and results[names[0]].get("rows"):
        try:
            dataset_items = json.loads(DATASET_PATH.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            dataset_items = []
        question_by_id = {item["id"]: item for item in dataset_items if "id" in item}
        details = []
        for index, reference in enumerate(results[names[0]]["rows"]):
            question_id = reference.get("id", "")
            dataset_item = question_by_id.get(question_id, {})
            row = {
                "Question": reference.get("prompt") or dataset_item.get("prompt") or question_id,
                "Expected answer": ", ".join(dataset_item.get("accepted", [])),
                "Category": reference.get("category") or dataset_item.get("category", ""),
            }
            for name in names:
                answer = results[name]["rows"][index]
                if "error" in answer:
                    row[PROVIDER_LABELS.get(name, name)] = f"Error: {answer['error'][:120]}"
                else:
                    marker = "✓" if answer["correct"] else "✗"
                    row[PROVIDER_LABELS.get(name, name)] = f"{marker} {answer.get('answer', '')}"
            details.append(row)
        st.subheader("Results by question")
        st.dataframe(pd.DataFrame(details), hide_index=True, use_container_width=True)

    st.download_button(
        "Download comparison report (Markdown)",
        data=to_markdown(report),
        file_name=Path(report_name).with_suffix(".md").name,
        mime="text/markdown",
    )


def main() -> None:
    st.set_page_config(page_title="LLM Provider Comparison", page_icon="🤖", layout="wide")
    cfg = load_config(str(CONFIG_PATH))
    log_path = resolve_log_path(cfg, str(CONFIG_PATH))

    with st.sidebar:
        selected = st.multiselect(
            "Providers to compare",
            options=[name for name in ("gemini", "ollama") if name in cfg.get("providers", {})],
            default=[name for name in ("gemini", "ollama") if name in cfg.get("providers", {})],
            format_func=lambda name: PROVIDER_LABELS.get(name, name),
        )

    st.title("Gemini vs Ollama")
    st.caption("Compare answer quality, latency, and token usage on the same evaluation questions.")

    if "gemini" in selected:
        gemini = cfg.get("providers", {}).get("gemini", {})
        key_env = gemini.get("api_key_env", "GEMINI_API_KEY")
        if not os.environ.get(key_env):
            st.info("To include Gemini, set `GEMINI_API_KEY` in the local `.env` file, then restart the dashboard.")

    items = json.loads(DATASET_PATH.read_text(encoding="utf-8")) if DATASET_PATH.exists() else []
    max_questions = max(1, len(items))
    control, action = st.columns([1, 2])
    with control:
        limit = st.number_input(
            "Evaluation questions",
            min_value=1,
            max_value=max_questions,
            value=min(5, max_questions),
            step=1,
        )
    with action:
        st.write("")
        st.write("")
        run = st.button(
            "Run comparison",
            type="primary",
            disabled=not (selected and items),
            use_container_width=True,
        )

    if not selected:
        st.warning("Select Gemini, Ollama, or both from the sidebar to compare providers.")
    elif not items:
        st.error("The evaluation dataset is missing or empty.")

    with st.expander(f"View evaluation questions ({len(items)})"):
        if items:
            st.dataframe(
                pd.DataFrame(
                    [
                        {
                            "ID": item["id"],
                            "Category": item.get("category", ""),
                            "Question asked": item["prompt"],
                            "Expected answer": ", ".join(item.get("accepted", [])),
                        }
                        for item in items
                    ]
                ),
                hide_index=True,
                use_container_width=True,
            )

    if run:
        with st.spinner(f"Comparing {', '.join(PROVIDER_LABELS[name] for name in selected)}…"):
            report = run_comparison(
                str(CONFIG_PATH), selected, str(DATASET_PATH), limit=int(limit), log_path=log_path
            )
            REPORTS_DIR.mkdir(parents=True, exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
            report_path = REPORTS_DIR / f"comparison-{stamp}.json"
            report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
            st.session_state["latest_report"] = report_path.name
        st.success("Comparison complete.")

    saved = list_saved_reports(REPORTS_DIR)
    if saved:
        names = [path.name for path in saved]
        latest = st.session_state.get("latest_report")
        index = names.index(latest) if latest in names else 0
        chosen = st.selectbox("Comparison report", options=names, index=index)
        report = json.loads((REPORTS_DIR / chosen).read_text(encoding="utf-8"))
        _display_report(report, chosen)
    else:
        st.info("Choose providers and run a comparison to see the dashboard results here.")


if __name__ == "__main__":
    main()

"""Phase 5 — Model Comparison & AI Evaluation Dashboard (Streamlit)."""
from __future__ import annotations

from dataclasses import replace

import pandas as pd
import plotly.express as px
import streamlit as st

from evalkit import compare, storage
from evalkit.config import load_settings, split_csv
from evalkit.dataset import load_dataset, select
from evalkit.frameworks import run_frameworks
from evalkit.ollama_client import OllamaClient
from evalkit.pipeline import run_pipeline

st.set_page_config(page_title="Phase 5 | LLM Evaluation Dashboard", page_icon="🧪", layout="wide")
settings = load_settings()
all_items = load_dataset(settings.dataset_path)

if "pending_run" in st.session_state:
    st.session_state["run_picker"] = st.session_state.pop("pending_run")


@st.cache_data(ttl=15, show_spinner=False)
def installed_models(host: str) -> list[str]:
    return OllamaClient(host).list_models()


def unique(seq):
    return list(dict.fromkeys(x for x in seq if x))


# =====================================================================================
# SIDEBAR — CLEAR 3-STEP WORKFLOW
# =====================================================================================
runs = storage.list_runs(settings.results_dir)
with st.sidebar:
    st.title("⚙️ Evaluation Workflow")

    st.subheader("Saved runs")
    picked = st.selectbox("Inspect a saved run", runs, key="run_picker") if runs else None
    if not runs:
        st.caption("No saved runs yet — configure below and run.")

    st.divider()
    st.subheader("1 · Models & Ollama")
    host = st.text_input("Ollama host", settings.ollama_host)
    installed = installed_models(host)
    if installed:
        st.success(f"Ollama connected · {len(installed)} model(s)")
    else:
        st.error("Ollama unreachable — run `ollama serve`")

    extra = st.text_input("Extra Ollama tags (comma-separated)", "")
    options = unique(settings.models + split_csv(extra) + installed)
    models_sel = st.multiselect(
        "Models to evaluate",
        options,
        default=[m for m in settings.models if m in options],
    )
    client = OllamaClient(host, settings.timeout_s)
    for m in models_sel:
        if installed and not client.is_installed(m, installed):
            st.warning(f"`{m}` not pulled → `ollama pull {m}`")

    judge = st.selectbox("Judge model (RAGAS / DeepEval)", unique([settings.judge_model] + options))
    embed = st.text_input("Embedding model (relevance)", settings.embed_model)

    st.subheader("2 · Golden Dataset")
    preset = st.radio(
        "Evaluation scope",
        ["Quick (5)", "Standard (15)", f"Full ({len(all_items)})", "Custom"],
        index=0,
        horizontal=True,
    )
    cats = sorted({i.category for i in all_items})
    if preset == "Custom":
        cats_sel = st.multiselect("Categories", cats, default=cats)
        pool = select(all_items, cats_sel)
        n_q = st.slider("Number of questions", 1, max(len(pool), 1), min(10, max(len(pool), 1)))
    else:
        cats_sel = cats
        pool = all_items
        n_q = {"Quick (5)": 5, "Standard (15)": 15}.get(preset, len(all_items))
        n_q = min(n_q, len(pool))
    st.caption(f"Will run **{n_q}** identical question(s) per model.")

    st.subheader("3 · Frameworks & Run")
    use_ragas = st.checkbox("Run RAGAS", value=False, help="Faithfulness, Answer Relevancy, Factual Correctness, Semantic Similarity")
    use_deepeval = st.checkbox("Run DeepEval", value=False, help="Answer Relevancy, Faithfulness, G-Eval Correctness")

    run_clicked = st.button(
        "▶ Run Evaluation",
        type="primary",
        disabled=not models_sel or not pool,
        use_container_width=True,
    )

# =====================================================================================
# EXECUTION PIPELINE
# =====================================================================================
if run_clicked:
    run_settings = replace(settings, ollama_host=host, models=models_sel, judge_model=judge, embed_model=embed)
    items_run = select(all_items, cats_sel, int(n_q))
    errors = {}
    with st.status(f"Evaluating {len(models_sel)} model(s) on {len(items_run)} question(s)…", expanded=True) as status:
        bar = st.progress(0.0, text="Starting…")

        def cb(stage, model, done, total):
            bar.progress(min(done / max(total, 1), 1.0), text=f"{stage} · {model} · {done}/{total}")

        df_new = run_pipeline(items_run, models_sel, run_settings, client, cb)
        run_dir = storage.new_run_dir(settings.results_dir)
        storage.save_frame(run_dir, "custom", df_new)
        storage.save_meta(
            run_dir,
            {
                "models": models_sel,
                "judge_model": judge,
                "embed_model": embed,
                "n_questions": len(items_run),
                "categories": cats_sel,
                "temperature": settings.temperature,
                "seed": settings.seed,
            },
        )
        if use_ragas or use_deepeval:
            st.write("Scoring answers with RAGAS / DeepEval…")
            out = run_frameworks(run_dir, df_new, items_run, run_settings, judge, embed, use_ragas, use_deepeval, cb)
            errors = out["errors"]
        status.update(label="Evaluation complete", state="complete")

    st.session_state["pending_run"] = run_dir.name
    st.session_state["fw_errors"] = errors
    st.rerun()

# =====================================================================================
# MAIN DASHBOARD
# =====================================================================================
st.title("🧪 Phase 5 — AI Model Comparison & Evaluation Dashboard")
st.caption(
    "Workflow: **1. Identical Prompts** → **2. Custom Metrics** (Accuracy, Relevance, Latency, Failure Rate) "
    "→ **3. RAGAS & DeepEval Comparison**"
)

for name, err in st.session_state.pop("fw_errors", {}).items():
    st.error(f"{name} error: {err}")

if not picked:
    st.info("Select models and scope in the sidebar, then click **▶ Run Evaluation** to start.")
    st.stop()

run_dir = settings.results_dir / picked
data = storage.load_run(run_dir)
meta = data["meta"]
custom_all = data["custom"]
run_models = unique(custom_all["model"].tolist())

top1, top2 = st.columns([3, 2])
with top1:
    compare_sel = st.multiselect(
        "Models to compare",
        run_models,
        default=run_models,
        key=f"cmp_{picked}",
    )
with top2:
    st.markdown(
        f"**Run:** `{picked}`  \n"
        f"**Questions:** {meta.get('n_questions', '?')} · **Judge:** `{meta.get('judge_model', '?')}`"
    )

if not compare_sel:
    st.warning("Select at least one model to display results.")
    st.stop()

df = custom_all[custom_all["model"].isin(compare_sel)].copy()
ragas_df = data["ragas"][data["ragas"]["model"].isin(compare_sel)] if data["ragas"] is not None else None
deep_df = data["deepeval"][data["deepeval"]["model"].isin(compare_sel)] if data["deepeval"] is not None else None
board = compare.leaderboard(df)

# Top KPI summary (no cost metrics)
k1, k2, k3, k4 = st.columns(4)
k1.metric(
    "🎯 Most Accurate",
    board.loc[board["accuracy"].idxmax(), "model"],
    f"{board['accuracy'].max():.0%}",
)
k2.metric(
    "🔗 Most Relevant",
    board.loc[board["relevance"].idxmax(), "model"] if board["relevance"].notna().any() else "-",
    f"{board['relevance'].max():.2f}" if board["relevance"].notna().any() else "",
)
k3.metric(
    "⚡ Fastest (Mean)",
    board.loc[board["latency_mean_s"].idxmin(), "model"] if board["latency_mean_s"].notna().any() else "-",
    f"{board['latency_mean_s'].min():.2f}s" if board["latency_mean_s"].notna().any() else "",
)
k4.metric(
    "🛡 Most Reliable",
    board.loc[board["failure_rate"].idxmin(), "model"],
    f"{1 - board['failure_rate'].min():.0%} pass",
)

tabs = st.tabs(
    [
        "📊 Overview & Metrics",
        "🧪 RAGAS & DeepEval",
        "🔎 Per-Question Inspector",
        "📚 Golden Dataset & Guide",
    ]
)

# ---------------------------------------------------------------- Tab 1: Overview & Metrics
with tabs[0]:
    st.subheader("Model Leaderboard")
    show_cols = [
        "model",
        "questions",
        "accuracy",
        "correct_rate",
        "f1",
        "relevance",
        "semantic_sim",
        "groundedness",
        "latency_mean_s",
        "latency_p95_s",
        "tokens_per_s",
        "failure_rate",
    ]
    st.dataframe(board[show_cols].round(3), hide_index=True)

    c1, c2 = st.columns(2)
    with c1:
        q_long = board.melt(
            id_vars="model",
            value_vars=["accuracy", "f1", "relevance", "groundedness"],
            var_name="metric",
            value_name="score",
        )
        st.plotly_chart(
            px.bar(
                q_long,
                x="model",
                y="score",
                color="metric",
                barmode="group",
                text_auto=".2f",
                range_y=[0, 1.08],
                title="Accuracy, Relevance & Groundedness",
            )
        )
    with c2:
        cat_df = compare.by_category(df)
        st.plotly_chart(
            px.bar(
                cat_df,
                x="category",
                y="accuracy",
                color="model",
                barmode="group",
                text_auto=".2f",
                range_y=[0, 1.08],
                title="Accuracy by Category",
            )
        )

    c3, c4 = st.columns(2)
    with c3:
        lat_long = board.melt(
            id_vars="model",
            value_vars=["latency_mean_s", "latency_p95_s"],
            var_name="stat",
            value_name="seconds",
        )
        st.plotly_chart(
            px.bar(
                lat_long,
                x="model",
                y="seconds",
                color="stat",
                barmode="group",
                text_auto=".2f",
                title="Latency (Mean vs P95 Seconds)",
            )
        )
    with c4:
        fail_long = board.melt(
            id_vars="model",
            value_vars=["failure_rate", "retry_rate"],
            var_name="metric",
            value_name="rate",
        )
        st.plotly_chart(
            px.bar(
                fail_long,
                x="model",
                y="rate",
                color="metric",
                barmode="group",
                text_auto=".1%",
                range_y=[0, 1.05],
                title="Failure & Retry Rate",
            )
        )

    failed = df[df["failed"] == 1][["model", "id", "category", "error"]]
    if len(failed):
        with st.expander(f"Failed requests ({len(failed)})"):
            st.dataframe(failed, hide_index=True)

    d1, d2 = st.columns(2)
    d1.download_button(
        "⬇️ Download Results CSV",
        df.to_csv(index=False).encode("utf-8"),
        f"{picked}_custom.csv",
        "text/csv",
    )
    d2.download_button(
        "⬇️ Download Results JSON",
        df.to_json(orient="records", indent=2).encode("utf-8"),
        f"{picked}_custom.json",
        "application/json",
    )

# ---------------------------------------------------------------- Tab 2: RAGAS & DeepEval
with tabs[1]:
    st.subheader("Custom Scores vs RAGAS vs DeepEval")
    if ragas_df is None or deep_df is None:
        st.info("Add missing framework scores to this run using the selected judge & embedding models:")
        f_c1, f_c2 = st.columns(2)
        add_r = f_c1.checkbox("Run RAGAS", value=(ragas_df is None), disabled=(ragas_df is not None), key="add_r")
        add_d = f_c2.checkbox("Run DeepEval", value=(deep_df is None), disabled=(deep_df is not None), key="add_d")
        if st.button("▶ Score This Run with Selected Frameworks", disabled=not (add_r or add_d)):
            run_items = [i for i in all_items if i.id in set(custom_all["id"])]
            with st.status("Running frameworks…", expanded=True):
                bar = st.progress(0.0)
                out = run_frameworks(
                    run_dir,
                    custom_all,
                    run_items,
                    replace(settings, ollama_host=host),
                    judge,
                    embed,
                    add_r,
                    add_d,
                    lambda s, m, d, t: bar.progress(min(d / max(t, 1), 1.0), text=f"{s} · {m} · {d}/{t}"),
                )
            st.session_state["fw_errors"] = out["errors"]
            st.rerun()

    if ragas_df is not None or deep_df is not None:
        merged = compare.merge_frameworks(df, ragas_df, deep_df)
        cov = compare.coverage(merged)
        means = compare.framework_means(merged)

        m_left, m_right = st.columns([2, 1])
        with m_left:
            st.markdown("##### Average Scores (0–1 scale)")
            st.dataframe(means.round(3), hide_index=True)
        with m_right:
            st.markdown("##### Judge Coverage")
            st.dataframe(cov.round(2), hide_index=True)

        if (cov["coverage"] < 0.8).any():
            st.warning("Some framework metrics scored under 80% of answers — consider a stronger judge model.")

        avail = compare.available_metrics(merged)
        cols_grid = st.columns(2)
        idx = 0
        for group, cols in avail.items():
            if len(cols) >= 1:
                long = means.melt(id_vars="model", value_vars=cols, var_name="metric", value_name="score")
                with cols_grid[idx % 2]:
                    st.plotly_chart(
                        px.bar(
                            long,
                            x="model",
                            y="score",
                            color="metric",
                            barmode="group",
                            text_auto=".2f",
                            range_y=[0, 1.08],
                            title=group,
                        )
                    )
                idx += 1

        a_left, a_right = st.columns(2)
        with a_left:
            st.markdown("##### Metric Agreement (Custom vs Frameworks)")
            st.dataframe(compare.agreement_table(merged).round(3), hide_index=True)
        with a_right:
            st.markdown("##### Model Ranking (1 = best)")
            st.dataframe(compare.rank_table(merged), hide_index=True)

        if deep_df is not None and "deepeval_error" in deep_df and (deep_df["deepeval_error"].fillna("") != "").any():
            with st.expander("DeepEval per-row warnings"):
                st.dataframe(
                    deep_df[deep_df["deepeval_error"].fillna("") != ""][["model", "id", "deepeval_error"]],
                    hide_index=True,
                )

# ---------------------------------------------------------------- Tab 3: Per-Question Inspector
with tabs[2]:
    st.subheader("Per-Question Comparison")
    f1, f2, f3 = st.columns(3)
    cat_f = f1.multiselect("Filter category", sorted(df["category"].unique()), default=[])
    only_wrong = f2.checkbox("Only wrong / failed answers")
    qid = f3.selectbox("Inspect question", ["-"] + sorted(df["id"].unique()))

    view = df
    if cat_f:
        view = view[view["category"].isin(cat_f)]
    if only_wrong:
        view = view[view["correct"] == 0]

    st.dataframe(
        view[
            [
                "model",
                "id",
                "category",
                "correct",
                "accuracy",
                "relevance",
                "latency_s",
                "tokens_per_s",
                "failed",
                "answer",
            ]
        ].round(3),
        hide_index=True,
    )

    if qid != "-":
        sub = df[df["id"] == qid]
        item_match = next((i for i in all_items if i.id == qid), None)
        st.markdown(f"**Question:** {sub['question'].iloc[0]}")
        if item_match:
            with st.expander("Context"):
                st.write(item_match.context)
        st.markdown(f"**Reference:** {sub['reference'].iloc[0]}")
        for _, r in sub.iterrows():
            icon = "✅" if r["correct"] == 1 else ("⚠️" if r["failed"] == 1 else "❌")
            st.markdown(
                f"{icon} **{r['model']}** · accuracy `{r['accuracy']:.2f}` · "
                f"relevance `{r['relevance']:.2f}` · latency `{r['latency_s']:.2f}s`"
                if r["ok"]
                else f"⚠️ **{r['model']}** · failed"
            )
            st.write(r["answer"] if r["ok"] else f"*(error: {r['error']})*")

# ---------------------------------------------------------------- Tab 4: Golden Dataset & Guide
with tabs[3]:
    st.subheader(f"Golden Dataset ({len(all_items)} questions)")
    ds = pd.DataFrame(
        [
            {
                "id": i.id,
                "category": i.category,
                "difficulty": i.difficulty,
                "question": i.question,
                "reference": i.reference,
                "required_facts": " AND ".join(i.keywords),
                "max_words": i.max_words,
                "context": i.context,
            }
            for i in all_items
        ]
    )
    st.bar_chart(ds["category"].value_counts())
    st.dataframe(ds, hide_index=True)
    st.download_button(
        "⬇️ Download Golden Dataset (.json)",
        settings.dataset_path.read_bytes(),
        "golden_dataset.json",
        "application/json",
    )

    st.divider()
    st.markdown(
        """
### Metric Mapping
| Metric | Source | What it measures |
|---|---|---|
| `accuracy`, `correct_rate`, `f1` | Custom | Required facts matched (and token F1) vs reference answer |
| `relevance`, `semantic_sim` | Custom | Embedding cosine similarity (`nomic-embed-text`, lexical fallback) |
| `groundedness` | Custom | Share of answer content words supported by context |
| `latency_s`, `tokens_per_s`, `failure_rate` | Custom | Wall-clock speed, throughput, and request errors/timeouts |
| `ragas_faithfulness`, `ragas_answer_relevancy`, `ragas_factual_correctness`, `ragas_semantic_similarity` | RAGAS | LLM-judged & embedding scores across claims, relevance, and reference |
| `deepeval_answer_relevancy`, `deepeval_faithfulness`, `deepeval_correctness` | DeepEval | Statement relevancy, context faithfulness, and G-Eval correctness |
"""
    )

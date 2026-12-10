"""LLM Evaluation Dashboard (Streamlit, white theme).

Workflow:  1 Generate answers -> 2 Custom matrix -> 3 RAGAS -> 4 DeepEval -> 5 Compare
"""
from __future__ import annotations

import html
from dataclasses import replace
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

from evalkit import compare, storage
from evalkit.config import ROOT, load_settings, split_csv
from evalkit.dataset import load_dataset, select
from evalkit.frameworks import run_frameworks
from evalkit.ollama_client import OllamaClient
from evalkit.pipeline import run_pipeline

st.set_page_config(page_title="LLM Evaluation Dashboard", page_icon="🧪", layout="wide")
settings = load_settings()
all_items = load_dataset(settings.dataset_path)
HOW_IT_WORKS = ROOT / "HOW_IT_WORKS.md"

if "pending_run" in st.session_state:
    st.session_state["run_picker"] = st.session_state.pop("pending_run")

# ----------------------------------------------------------------------------- styling
st.markdown(
    """
<style>
.block-container {padding-top: 2rem; max-width: 1500px;}
.flow {display:flex; gap:8px; flex-wrap:wrap; margin:6px 0 18px 0;}
.flow .step {flex:1; min-width:170px; background:#F4F6FA; border:1px solid #E3E8F0; border-radius:12px; padding:10px 14px;}
.flow .step b {color:#2563EB; display:block; font-size:13px;}
.flow .step span {color:#4B5563; font-size:12.5px;}
.card {border:1px solid #E3E8F0; border-radius:14px; padding:16px; background:#fff; box-shadow:0 1px 3px rgba(16,24,40,.06); height:100%;}
.card-head {display:flex; justify-content:space-between; align-items:center; margin-bottom:10px;}
.card-head .model {font-weight:700; font-size:16px; color:#111827;}
.badge {font-size:12px; font-weight:600; padding:3px 10px; border-radius:999px;}
.badge.good {background:#DCFCE7; color:#166534;} .badge.bad {background:#FEE2E2; color:#991B1B;}
.badge.mid {background:#FEF3C7; color:#92400E;}
.answer {background:#F8FAFC; border-left:4px solid #2563EB; border-radius:8px; padding:10px 12px; font-size:14.5px; color:#1F2937; min-height:60px; margin-bottom:12px;}
.answer.err {border-left-color:#DC2626; background:#FEF2F2; color:#991B1B;}
.sec {margin-top:10px;}
.sec-title {font-size:12px; font-weight:700; letter-spacing:.04em; text-transform:uppercase; color:#6B7280; margin-bottom:5px;}
.pills {display:flex; flex-wrap:wrap; gap:6px;}
.pill {border-radius:8px; padding:4px 10px; font-size:12.5px; background:#F3F4F6; color:#374151; border:1px solid #E5E7EB;}
.pill b {font-weight:700;}
.pill.good {background:#ECFDF5; border-color:#A7F3D0; color:#065F46;}
.pill.mid {background:#FFFBEB; border-color:#FDE68A; color:#92400E;}
.pill.bad {background:#FEF2F2; border-color:#FECACA; color:#991B1B;}
.muted {color:#9CA3AF; font-size:12.5px;}
.refbox {background:#F4F6FA; border-radius:10px; padding:10px 14px; margin:6px 0 14px 0; font-size:14px;}
</style>
""",
    unsafe_allow_html=True,
)

SOURCE_COLORS = {"Custom": "#2563EB", "RAGAS": "#F59E0B", "DeepEval": "#10B981"}


@st.cache_data(ttl=15, show_spinner=False)
def installed_models(host: str) -> list[str]:
    return OllamaClient(host).list_models()


def unique(seq):
    return list(dict.fromkeys(x for x in seq if x))


# ----------------------------------------------------------------------------- html helpers
def esc(text) -> str:
    return html.escape(str(text)).replace("$", "&#36;").replace("\n", "<br>")


def level(v) -> str:
    if v is None or pd.isna(v):
        return ""
    return "good" if v >= 0.8 else ("mid" if v >= 0.5 else "bad")


def score_pill(label: str, v) -> str:
    if v is None or pd.isna(v):
        return f'<span class="pill">{label} <b>–</b></span>'
    return f'<span class="pill {level(v)}">{label} <b>{v:.2f}</b></span>'


def info_pill(label: str, text: str) -> str:
    return f'<span class="pill">{label} <b>{text}</b></span>'


def fmt_cost(v: float) -> str:
    return "$0 (local)" if not v else f"${v:.5f}"


def answer_card(r: pd.Series, fw: pd.Series | None, has_ragas: bool, has_deep: bool) -> str:
    if not r["ok"]:
        badge, body = '<span class="badge mid">⚠ Failed</span>', f'<div class="answer err">{esc(r["error"])}</div>'
    else:
        badge = ('<span class="badge good">✔ Correct</span>' if r["correct"] == 1
                 else '<span class="badge bad">✖ Not fully correct</span>')
        body = f'<div class="answer">{esc(r["answer"])}</div>'

    def g(col):
        return fw[col] if fw is not None and col in fw.index else float("nan")

    tokens = int(pd.to_numeric(r.get("prompt_tokens"), errors="coerce") or 0) + \
        int(pd.to_numeric(r.get("completion_tokens"), errors="coerce") or 0)
    custom = (score_pill("Accuracy", r["accuracy"]) + score_pill("Relevance", r["relevance"])
              + info_pill("Latency", f'{r["latency_s"]:.2f}s') + info_pill("Tokens", str(tokens))
              + info_pill("Cost", fmt_cost(r["cost_usd"])))
    ragas = (score_pill("Factual correctness", g("ragas_factual_correctness"))
             + score_pill("Answer relevancy", g("ragas_answer_relevancy"))
             ) if has_ragas and r["ok"] else '<span class="muted">Not scored (RAGAS not run for this run)</span>'
    deep = (score_pill("Correctness", g("deepeval_correctness"))
            + score_pill("Answer relevancy", g("deepeval_answer_relevancy"))
            ) if has_deep and r["ok"] else '<span class="muted">Not scored (DeepEval not run for this run)</span>'
    if not r["ok"]:
        ragas = deep = '<span class="muted">No answer to score</span>'
    return (
        f'<div class="card"><div class="card-head"><span class="model">{esc(r["model"])}</span>{badge}</div>'
        f"{body}"
        f'<div class="sec"><div class="sec-title">Step 2 · Custom matrix</div><div class="pills">{custom}</div></div>'
        f'<div class="sec"><div class="sec-title">Step 3 · RAGAS</div><div class="pills">{ragas}</div></div>'
        f'<div class="sec"><div class="sec-title">Step 4 · DeepEval</div><div class="pills">{deep}</div></div>'
        "</div>"
    )


# ============================================================================= SIDEBAR
runs = storage.list_runs(settings.results_dir)
with st.sidebar:
    st.title("⚙️ Evaluation setup")

    st.subheader("Saved runs")
    picked = st.selectbox("Open a saved run", runs, key="run_picker") if runs else None
    if not runs:
        st.caption("No saved runs yet. Configure below and press Run.")

    st.divider()
    st.subheader("1 · Models")
    host = st.text_input("Ollama URL", settings.ollama_host)
    installed = installed_models(host)
    if installed:
        st.success(f"Ollama connected · {len(installed)} model(s)")
    else:
        st.error("Ollama not reachable at this URL")

    extra = st.text_input("Extra model tags (comma separated)", "")
    options = unique(settings.models + split_csv(extra) + installed)
    models_sel = st.multiselect("Models to compare", options, default=[m for m in settings.models if m in options])
    client = OllamaClient(host, settings.timeout_s)
    for m in models_sel:
        if installed and not client.is_installed(m, installed):
            st.warning(f"`{m}` is not pulled on that server → `ollama pull {m}`")

    judge = st.selectbox("Judge model (RAGAS / DeepEval)", unique([settings.judge_model] + options))
    embed = st.text_input("Embedding model (custom relevance)", settings.embed_model)

    st.subheader("2 · Golden dataset")
    preset = st.radio("How many questions?", ["Quick (5)", "Standard (15)", f"Full ({len(all_items)})", "Custom"],
                      index=0, horizontal=True)
    cats = sorted({i.category for i in all_items})
    if preset == "Custom":
        cats_sel = st.multiselect("Categories", cats, default=cats)
        pool = select(all_items, cats_sel)
        n_q = st.slider("Number of questions", 1, max(len(pool), 1), min(10, max(len(pool), 1)))
    else:
        cats_sel, pool = cats, all_items
        n_q = min({"Quick (5)": 5, "Standard (15)": 15}.get(preset, len(all_items)), len(pool))
    st.caption(f"**{n_q}** identical question(s) will be sent to each model.")

    st.subheader("3 · Scoring")
    st.checkbox("Custom matrix (always on)", value=True, disabled=True)
    use_ragas = st.checkbox("RAGAS", value=True, help="Factual correctness + answer relevancy, judged by the judge model")
    use_deepeval = st.checkbox("DeepEval", value=True, help="G-Eval correctness + answer relevancy, judged by the judge model")
    st.caption("RAGAS and DeepEval call the judge model several times per answer. Start with Quick (5).")

    run_clicked = st.button("▶ Run evaluation", type="primary", disabled=not models_sel or not pool,
                            use_container_width=True)

# ============================================================================= RUN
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
        storage.save_meta(run_dir, {"models": models_sel, "judge_model": judge, "embed_model": embed,
                                    "n_questions": len(items_run), "temperature": settings.temperature,
                                    "seed": settings.seed, "ollama_host": host})
        if use_ragas or use_deepeval:
            out = run_frameworks(run_dir, df_new, items_run, run_settings, judge, embed, use_ragas, use_deepeval, cb)
            errors = out["errors"]
        status.update(label="Evaluation complete", state="complete")
    st.session_state["pending_run"] = run_dir.name
    st.session_state["fw_errors"] = errors
    st.rerun()

# ============================================================================= HEADER
st.title("🧪 LLM Evaluation Dashboard")
st.markdown(
    """
<div class="flow">
<div class="step"><b>1 · Generate</b><span>Every model answers the same golden questions</span></div>
<div class="step"><b>2 · Custom matrix</b><span>Accuracy, relevance, latency, cost, failure rate</span></div>
<div class="step"><b>3 · RAGAS</b><span>Judge-model scores: correctness and relevancy</span></div>
<div class="step"><b>4 · DeepEval</b><span>Judge-model scores: correctness and relevancy</span></div>
<div class="step"><b>5 · Compare</b><span>Do the three scoring systems agree?</span></div>
</div>
""",
    unsafe_allow_html=True,
)
for name, err in st.session_state.pop("fw_errors", {}).items():
    st.error(f"{name} failed: {err}")

tab_ans, tab_models, tab_fw, tab_data, tab_how = st.tabs(
    ["🧾 Answers & Scores", "📊 Model Comparison", "⚖️ Custom vs RAGAS vs DeepEval", "🗂 Golden Dataset", "📘 How It Works"]
)

# ============================================================================= LOAD SELECTED RUN
have_run = bool(picked)
if have_run:
    run_dir = settings.results_dir / picked
    data = storage.load_run(run_dir)
    meta, custom_all = data["meta"], data["custom"]
    run_models = unique(custom_all["model"].tolist())
    top1, top2 = st.columns([3, 2])
    with top1:
        compare_sel = st.multiselect("Models shown below", run_models, default=run_models, key=f"cmp_{picked}")
    with top2:
        st.markdown(f"**Run** `{picked}`  \n**Questions** {meta.get('n_questions', '?')} · "
                    f"**Judge** `{meta.get('judge_model', '?')}` · **Ollama** `{meta.get('ollama_host', '?')}`")
    have_run = bool(compare_sel)
    if not compare_sel:
        st.warning("Select at least one model to display results.")

if have_run:
    df = custom_all[custom_all["model"].isin(compare_sel)].copy()
    ragas_df = data["ragas"][data["ragas"]["model"].isin(compare_sel)] if data["ragas"] is not None else None
    deep_df = data["deepeval"][data["deepeval"]["model"].isin(compare_sel)] if data["deepeval"] is not None else None
    merged = compare.merge_frameworks(df, ragas_df, deep_df)
    fw_index = merged.set_index(["model", "id"])
    board = compare.leaderboard(df)
    items_by_id = {i.id: i for i in all_items}


# ----------------------------------------------------------------------------- score-missing-frameworks helper
def offer_framework_scoring():
    missing_r, missing_d = ragas_df is None, deep_df is None
    if not (missing_r or missing_d):
        return
    st.info("Some framework scores are missing for this run. You can add them now with the judge model chosen in the sidebar.")
    c1, c2 = st.columns(2)
    add_r = c1.checkbox("Run RAGAS", value=missing_r, disabled=not missing_r, key=f"add_r_{picked}")
    add_d = c2.checkbox("Run DeepEval", value=missing_d, disabled=not missing_d, key=f"add_d_{picked}")
    if st.button("▶ Score this run", disabled=not (add_r or add_d)):
        run_items = [i for i in all_items if i.id in set(custom_all["id"])]
        with st.status("Running frameworks…", expanded=True):
            bar = st.progress(0.0)
            out = run_frameworks(run_dir, custom_all, run_items, replace(settings, ollama_host=host), judge, embed,
                                 add_r, add_d,
                                 lambda s, m, d, t: bar.progress(min(d / max(t, 1), 1.0), text=f"{s} · {m} · {d}/{t}"))
        st.session_state["fw_errors"] = out["errors"]
        st.rerun()


# ============================================================================= TAB 1 · ANSWERS & SCORES
with tab_ans:
    if not have_run:
        st.info("Pick the models and number of questions in the sidebar, then press **▶ Run evaluation**.")
    else:
        st.subheader("Answers by model, with all three scores")
        st.caption("For each question: the answer each model produced, then its **custom matrix** score, "
                   "its **RAGAS** score and its **DeepEval** score. Green ≥ 0.8, amber ≥ 0.5, red below.")
        f1, f2, f3 = st.columns([2, 2, 2])
        cat_f = f1.multiselect("Category", sorted(df["category"].unique()), default=[])
        only_wrong = f2.checkbox("Only questions where a model was not fully correct")
        view_mode = f3.radio("View", ["One question", "All questions"], horizontal=True)

        pool_df = df if not cat_f else df[df["category"].isin(cat_f)]
        if only_wrong:
            bad_ids = pool_df.loc[pool_df["correct"] == 0, "id"].unique()
            pool_df = pool_df[pool_df["id"].isin(bad_ids)]
        qids = sorted(pool_df["id"].unique())
        has_r, has_d = ragas_df is not None, deep_df is not None

        def render_question(qid: str):
            sub = df[df["id"] == qid]
            it = items_by_id.get(qid)
            st.markdown(f"**{qid}** · `{sub['category'].iloc[0]}` · {sub['difficulty'].iloc[0]}")
            st.markdown(f"### {sub['question'].iloc[0]}")
            st.markdown(f'<div class="refbox"><b>Reference answer:</b> {esc(sub["reference"].iloc[0])}</div>',
                        unsafe_allow_html=True)
            if it:
                with st.expander("Context given to every model"):
                    st.write(it.context)
            cols = st.columns(len(sub))
            for col, (_, r) in zip(cols, sub.iterrows()):
                fw = fw_index.loc[(r["model"], r["id"])] if (r["model"], r["id"]) in fw_index.index else None
                with col:
                    st.markdown(answer_card(r, fw, has_r, has_d), unsafe_allow_html=True)

        if not qids:
            st.success("No questions match the filter.")
        elif view_mode == "One question":
            label = {q: f"{q} · {df.loc[df['id'] == q, 'question'].iloc[0][:90]}" for q in qids}
            qid = st.selectbox("Question", qids, format_func=lambda q: label[q])
            render_question(qid)
        else:
            for q in qids:
                with st.expander(f"{q} · {df.loc[df['id'] == q, 'question'].iloc[0][:110]}"):
                    render_question(q)

# ============================================================================= TAB 2 · MODEL COMPARISON
with tab_models:
    if not have_run:
        st.info("Run an evaluation first.")
    else:
        st.subheader("Which model is best?")
        k = st.columns(5)
        k[0].metric("🎯 Most accurate", board.loc[board["accuracy"].idxmax(), "model"], f"{board['accuracy'].max():.0%}")
        if board["relevance"].notna().any():
            k[1].metric("🔗 Most relevant", board.loc[board["relevance"].idxmax(), "model"],
                        f"{board['relevance'].max():.2f}")
        if board["latency_mean_s"].notna().any():
            k[2].metric("⚡ Fastest", board.loc[board["latency_mean_s"].idxmin(), "model"],
                        f"{board['latency_mean_s'].min():.2f}s avg")
        k[3].metric("🛡 Most reliable", board.loc[board["failure_rate"].idxmin(), "model"],
                    f"{board['failure_rate'].min():.0%} failures")
        k[4].metric("💲 Total cost", f"${board['cost_total_usd'].sum():.4f}",
                    "local = free" if board["cost_total_usd"].sum() == 0 else None, delta_color="off")

        show_cols = {"model": "Model", "questions": "Questions", "accuracy": "Accuracy", "correct_rate": "Fully correct",
                     "relevance": "Relevance", "latency_mean_s": "Latency avg (s)", "latency_p95_s": "Latency p95 (s)",
                     "tokens_per_s": "Tokens/s", "cost_total_usd": "Cost (USD)", "failure_rate": "Failure rate"}
        st.dataframe(board[list(show_cols)].rename(columns=show_cols).round(4), hide_index=True,
                     use_container_width=True)

        layout = dict(template="plotly_white")
        c1, c2 = st.columns(2)
        with c1:
            q_long = board.melt(id_vars="model", value_vars=["accuracy", "correct_rate", "relevance"],
                                var_name="metric", value_name="score")
            st.plotly_chart(px.bar(q_long, x="model", y="score", color="metric", barmode="group", text_auto=".2f",
                                   range_y=[0, 1.1], title="Quality: accuracy and relevance", **layout),
                            use_container_width=True)
        with c2:
            st.plotly_chart(px.bar(compare.by_category(df), x="category", y="accuracy", color="model",
                                   barmode="group", text_auto=".2f", range_y=[0, 1.1],
                                   title="Accuracy by question category", **layout), use_container_width=True)
        c3, c4 = st.columns(2)
        with c3:
            lat = board.melt(id_vars="model", value_vars=["latency_mean_s", "latency_p95_s"], var_name="stat",
                             value_name="seconds")
            st.plotly_chart(px.bar(lat, x="model", y="seconds", color="stat", barmode="group", text_auto=".2f",
                                   title="Latency per answer (seconds, lower is better)", **layout),
                            use_container_width=True)
        with c4:
            st.plotly_chart(px.bar(board, x="model", y="failure_rate", text_auto=".1%", range_y=[0, 1.05],
                                   title="Failure rate (errors, timeouts, empty answers)", **layout),
                            use_container_width=True)
        if board["cost_total_usd"].sum() > 0:
            st.plotly_chart(px.bar(board, x="model", y="cost_total_usd", text_auto=".5f",
                                   title="Total cost (USD)", **layout), use_container_width=True)
        else:
            st.caption("💲 Cost is $0 because the models run locally on Ollama. To estimate hosted-API pricing, set "
                       "`COST_INPUT_PER_1M` and `COST_OUTPUT_PER_1M` in `.env` and run again. "
                       "Token usage per answer is stored either way.")

        failed = df[df["failed"] == 1][["model", "id", "category", "error"]]
        if len(failed):
            with st.expander(f"Failed requests ({len(failed)})"):
                st.dataframe(failed, hide_index=True, use_container_width=True)

        d1, d2 = st.columns(2)
        d1.download_button("⬇️ Download all answers + custom scores (CSV)", df.to_csv(index=False).encode("utf-8"),
                           f"{picked}_custom.csv", "text/csv")
        d2.download_button("⬇️ Download combined custom + RAGAS + DeepEval (CSV)",
                           merged.to_csv(index=False).encode("utf-8"), f"{picked}_combined.csv", "text/csv")

# ============================================================================= TAB 3 · CUSTOM VS FRAMEWORKS
with tab_fw:
    if not have_run:
        st.info("Run an evaluation first.")
    elif ragas_df is None and deep_df is None:
        st.subheader("Custom vs RAGAS vs DeepEval")
        offer_framework_scoring()
    else:
        st.subheader("Custom vs RAGAS vs DeepEval")
        st.caption("Correctness: custom *accuracy* vs RAGAS *factual correctness* vs DeepEval *G-Eval correctness*. "
                   "Relevance: custom *embedding relevance* vs RAGAS / DeepEval *answer relevancy*.")
        means = compare.framework_means(merged)
        avail = compare.available_metrics(merged)

        cols_grid = st.columns(2)
        for i, (group, mcols) in enumerate(avail.items()):
            if not mcols:
                continue
            long = means.melt(id_vars="model", value_vars=mcols, var_name="metric", value_name="score")
            long["system"] = long["metric"].map(compare.source_of)
            with cols_grid[i % 2]:
                st.plotly_chart(
                    px.bar(long, x="model", y="score", color="system", barmode="group", text_auto=".2f",
                           range_y=[0, 1.1], color_discrete_map=SOURCE_COLORS, template="plotly_white",
                           title=f"{group}: Custom vs RAGAS vs DeepEval", hover_data=["metric"]),
                    use_container_width=True)

        left, right = st.columns([3, 2])
        with left:
            st.markdown("##### Average score per model")
            st.dataframe(means.round(3), hide_index=True, use_container_width=True)
        with right:
            st.markdown("##### Model ranking (1 = best)")
            st.dataframe(compare.rank_table(merged), hide_index=True, use_container_width=True)
        st.caption("If a model has the same rank in every column, all three systems agree about it.")

        a1, a2 = st.columns([3, 2])
        with a1:
            st.markdown("##### How closely do the scores agree? (answer by answer)")
            agree = compare.agreement_table(merged)
            st.dataframe(agree.round(3), hide_index=True, use_container_width=True)
            st.caption("Correlation near 1 = the framework rates the same answers high and low as the custom metric. "
                       "Mean abs diff = average gap between the two scores (0 = identical).")
        with a2:
            st.markdown("##### Did the judge score every answer?")
            cov = compare.coverage(merged)
            st.dataframe(cov.round(2), hide_index=True, use_container_width=True)
            if (cov["coverage"] < 0.8).any():
                st.warning("Some metrics scored under 80% of answers. Try a stronger judge model.")

        corr_cols = [c for c in avail.get("Correctness", [])]
        if len(corr_cols) > 1:
            st.markdown("##### Where the systems disagree most (correctness)")
            dis = merged.copy()
            dis["spread"] = dis[corr_cols].max(axis=1) - dis[corr_cols].min(axis=1)
            dis = dis.merge(df[["model", "id", "question", "answer"]], on=["model", "id"], how="left")
            top = dis.sort_values("spread", ascending=False).head(10)
            st.dataframe(top[["model", "id", "question", "answer", *corr_cols, "spread"]].round(2),
                         hide_index=True, use_container_width=True)
            st.caption("Read these answers yourself: they show which scoring system is too strict or too lenient.")

        if deep_df is not None and "deepeval_error" in deep_df and (deep_df["deepeval_error"].fillna("") != "").any():
            with st.expander("DeepEval per-answer warnings"):
                st.dataframe(deep_df[deep_df["deepeval_error"].fillna("") != ""][["model", "id", "deepeval_error"]],
                             hide_index=True, use_container_width=True)
        if ragas_df is None or deep_df is None:
            st.divider()
            offer_framework_scoring()

# ============================================================================= TAB 4 · GOLDEN DATASET
with tab_data:
    st.subheader(f"Golden dataset · {len(all_items)} questions")
    st.caption("Every model receives exactly these questions, the same context and the same prompt. "
               "`required_facts` is what the custom accuracy metric looks for (`a|b` means a OR b).")
    ds = pd.DataFrame([{"id": i.id, "category": i.category, "difficulty": i.difficulty, "question": i.question,
                        "reference": i.reference, "required_facts": " AND ".join(i.keywords),
                        "max_words": i.max_words, "context": i.context} for i in all_items])
    st.bar_chart(ds["category"].value_counts())
    st.dataframe(ds, hide_index=True, use_container_width=True)
    st.download_button("⬇️ Download golden dataset (.json)", settings.dataset_path.read_bytes(),
                       "golden_dataset.json", "application/json")

# ============================================================================= TAB 5 · HOW IT WORKS
with tab_how:
    if HOW_IT_WORKS.exists():
        st.markdown(HOW_IT_WORKS.read_text(encoding="utf-8"))
    else:
        st.warning("HOW_IT_WORKS.md is missing from the project folder.")

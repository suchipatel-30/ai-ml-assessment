import logging
import threading
import time
from pathlib import Path

import pandas as pd
import streamlit as st
from dotenv import load_dotenv
load_dotenv()

from src.common.config import get_settings
from src.llm.ollama_client import OllamaClient, OllamaError
from src.database_chat.service import DatabaseChatService
from src.document_chat.extraction import extract_document, ExtractionError
from src.document_chat.chunking import chunk_pages
from src.document_chat.rag_service import RAGService

st.set_page_config(page_title="Phase 6 AI Chat", page_icon="💬", layout="wide")
st.markdown("""
<style>
    :root {
        --ink: #172033;
        --muted: #64748b;
        --line: #e2e8f0;
        --blue: #2563eb;
        --blue-soft: #eff6ff;
        --surface: #ffffff;
        --canvas: #f8fafc;
    }
    .stApp, [data-testid="stAppViewContainer"] {
        background: var(--surface);
        color: var(--ink);
    }
    [data-testid="stHeader"] { background: rgba(255,255,255,.92); }
    [data-testid="stMainBlockContainer"] {
        max-width: 1440px;
        padding-top: 2rem;
        padding-bottom: 4rem;
    }
    h1, h2, h3 { color: var(--ink); letter-spacing: -0.025em; }
    h1 { font-weight: 750; }
    p, li, label, [data-testid="stMarkdownContainer"] { color: var(--ink); }
    [data-testid="stCaptionContainer"] { color: var(--muted); }
    [data-testid="stSidebar"] {
        background: var(--canvas);
        border-right: 1px solid var(--line);
    }
    [data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p { color: #334155; }
    [data-testid="stTabs"] [data-baseweb="tab-list"] {
        gap: .5rem;
        border-bottom: 1px solid var(--line);
    }
    [data-testid="stTabs"] button[role="tab"] {
        color: #475569;
        font-weight: 600;
        padding: .75rem 1rem;
    }
    [data-testid="stTabs"] button[role="tab"][aria-selected="true"] {
        color: var(--blue);
        border-bottom-color: var(--blue);
    }
    [data-testid="stChatMessage"] {
        background: #fff;
        border: 1px solid var(--line);
        border-radius: 16px;
        padding: 1rem 1.15rem;
        margin: .75rem 0;
        box-shadow: 0 2px 8px rgba(15, 23, 42, .035);
    }
    [data-testid="stChatInput"] textarea,
    [data-testid="stTextInput"] input,
    [data-testid="stNumberInput"] input,
    [data-testid="stSelectbox"] [data-baseweb="select"] > div {
        background: #fff;
        color: var(--ink);
        border-color: #cbd5e1;
        border-radius: 10px;
    }
    [data-testid="stChatInput"] textarea:focus,
    [data-testid="stTextInput"] input:focus {
        border-color: var(--blue);
        box-shadow: 0 0 0 2px rgba(37, 99, 235, .13);
    }
    .stButton > button, .stDownloadButton > button {
        border-radius: 10px;
        border-color: #cbd5e1;
        color: #1e293b;
        background: #fff;
        font-weight: 600;
        transition: border-color .15s ease, background .15s ease, transform .15s ease;
    }
    .stButton > button:hover, .stDownloadButton > button:hover {
        border-color: #93c5fd;
        background: var(--blue-soft);
        color: #1d4ed8;
        transform: translateY(-1px);
    }
    [data-testid="stExpander"] {
        border: 1px solid var(--line);
        border-radius: 12px;
        background: #fff;
    }
    [data-testid="stFileUploader"] section {
        background: var(--canvas);
        border: 1px dashed #cbd5e1;
        border-radius: 12px;
    }
    [data-testid="stDataFrame"] {
        border: 1px solid var(--line);
        border-radius: 12px;
        overflow: hidden;
    }
    [data-testid="stAlert"] { border-radius: 12px; }
    code { color: #1d4ed8; background: #eff6ff; }
    @media (max-width: 700px) {
        [data-testid="stMainBlockContainer"] { padding: 1.25rem 1rem 3rem; }
        [data-testid="stChatMessage"] { padding: .8rem; }
    }
</style>
""", unsafe_allow_html=True)
settings = get_settings()


@st.cache_resource(show_spinner=False)
def get_db_service() -> DatabaseChatService:
    """One shared service: reuses the DB connection pool and caches, and warms the models up in the background."""
    service = DatabaseChatService()
    threading.Thread(target=service.warmup, daemon=True).start()
    return service


@st.cache_resource(show_spinner=False)
def get_rag_service() -> RAGService:
    """Reuse the FAISS index handle and query-embedding cache across Streamlit reruns."""
    return RAGService()


EXAMPLES = {
    "👥 Customers": ["How many active customers are there?", "Show customers by city", "Who are our top customers?"],
    "📦 Products": ["Which products are out of stock?", "Show top rated products", "How many products are in each category?"],
    "🧾 Orders": ["How many orders are pending?", "Show total revenue by order status", "What items are in order 1001?"],
    "🧠 Ask the AI": ["Which customers from Ahmedabad placed orders above ₹2,000?",
                      "What is the average rating per brand?", "Which coupon was used the most?"],
}


def show_table(df: pd.DataFrame) -> None:
    try:
        st.dataframe(df, width="stretch", hide_index=True)
    except TypeError:                      # older Streamlit versions
        st.dataframe(df, use_container_width=True, hide_index=True)


def show_retrieved_chunks(matches: list[dict]) -> None:
    if not matches:
        return
    with st.expander(f"🔎 Retrieved chunks and cosine scores ({len(matches)})", expanded=False):
        st.caption("Ranked by cosine similarity. The score guides retrieval; the document text is the evidence.")
        for match in matches:
            meta = match.get("metadata") or {}
            page = meta.get("page", -1)
            source = meta.get("source", "unknown source")
            label = f"{source}, page {page}" if page and page >= 1 else source
            if meta.get("heading"):
                label += f" · {meta['heading']}"
            st.markdown(f"**#{match.get('rank', '?')} · cosine similarity {match.get('similarity', 0):.3f} · {label}**")
            st.write(match.get("text", ""))
            st.divider()


def chart_columns(df: pd.DataFrame):
    """Return (label_col, value_col) when the result is a sensible bar chart, else None."""
    if df.shape[1] < 2 or not 2 <= len(df) <= 30:
        return None
    numeric = [c for c in df.columns if pd.api.types.is_numeric_dtype(df[c]) and not pd.api.types.is_bool_dtype(df[c])]
    labels = [c for c in df.columns if c not in numeric and df[c].is_unique]
    if not numeric or not labels:
        return None
    return labels[0], numeric[0]


def render_details(item: dict, key: str) -> None:
    """Meta line, SQL, table/chart and CSV download for one assistant answer."""
    meta = item.get("meta") or {}
    if meta:
        parts = [meta.get("source_label", "")]
        if meta.get("db_ms") is not None:
            parts.append(f"🗄️ {meta['db_ms']} ms")
        if meta.get("rows") is not None:
            parts.append(f"{meta['rows']} row(s)")
        if meta.get("total_s") is not None:
            parts.append(f"⏱️ {meta['total_s']:.1f}s total")
        st.caption(" · ".join(p for p in parts if p))
    if item.get("sql"):
        with st.expander("🔍 View the SQL that was run"):
            st.code(item["sql"], language="sql")
    rows = item.get("rows")
    if rows:
        df = pd.DataFrame(rows)
        chart = chart_columns(df)
        if chart:
            table_tab, chart_tab = st.tabs(["📋 Table", "📊 Chart"])
            with table_tab:
                show_table(df)
            with chart_tab:
                st.bar_chart(df.set_index(chart[0])[[chart[1]]])
        else:
            show_table(df)
        st.download_button("⬇️ Download CSV", df.to_csv(index=False).encode("utf-8"),
                           file_name="query_result.csv", mime="text/csv", key=f"dl_{key}")


def context_turns() -> list[dict]:
    """Previous (question, SQL) pairs, so follow-up questions like 'and only the shipped ones?' work."""
    turns, last_q = [], None
    for item in st.session_state.db_history:
        if item["role"] == "user":
            last_q = item["content"]
        elif item.get("sql") and last_q:
            turns.append({"question": last_q, "sql": item["sql"]})
    return turns[-settings.db_history_turns:]


def run_db_question(service: DatabaseChatService, question: str) -> None:
    st.session_state.db_history.append({"role": "user", "content": question})
    with st.chat_message("user"):
        st.markdown(question)
    with st.chat_message("assistant"):
        started = time.perf_counter()
        box = {"status": None, "steps": []}

        def on_step(text: str) -> None:
            if box["status"] is None:           # the step box only appears when real work happens
                box["status"] = st.status("Working on it…", expanded=True)
            box["steps"].append(text)
            box["status"].write(text)

        try:
            result = service.ask(question, history=context_turns(), on_step=on_step)
            answer = result.message
            if result.status in ("error", "blocked"):
                st.warning(answer)
            else:
                st.markdown(answer)
        except Exception:
            logging.exception("Database chat could not answer the question")
            result, answer = None, ("Sorry, I’m not able to provide a proper answer to that question right now. "
                                    "Please try rephrasing it or asking about customers, products, or orders.")
            st.warning(answer)
        total = time.perf_counter() - started
        if box["status"] is not None:
            box["status"].update(label=f"Done in {total:.1f}s", state="complete", expanded=False)

        item = {"role": "assistant", "content": answer, "steps": box["steps"]}
        if result is not None and result.sql:
            labels = {"ai": "🤖 AI-written SQL", "cached sql": "💾 Cached SQL"}
            item.update(
                sql=result.sql, rows=result.rows,
                meta={"source_label": "⚡ Quick query" if result.source.startswith("quick") else labels.get(result.source, result.source),
                      "db_ms": result.timings.get("db_ms"), "rows": len(result.rows), "total_s": total},
            )
        render_details(item, key=str(len(st.session_state.db_history)))
        st.session_state.db_history.append(item)
        st.session_state.db_history = st.session_state.db_history[-40:]


st.title("Phase 6 — Database Chat & Documentation Chatbot")
st.caption("OpenCart-inspired PostgreSQL database + grounded document chat with a local FAISS index.")

with st.sidebar:
    st.header("System status")
    ok, message = OllamaClient().health()
    st.write("🟢 Ollama connected" if ok else "🔴 Ollama unavailable")
    if not ok:
        st.caption(message)
    try:
        db_ok = get_db_service().db_ok()
    except Exception:
        db_ok = False
    st.write("🟢 Database connected" if db_ok else "🔴 Database unavailable")
    st.write(f"Database SQL model: `{settings.ollama_chat_model}`")
    st.write(f"Document embedding model: `{settings.ollama_embed_model}`")
    st.write("Document answer provider: choose Ollama or Groq in Document Chat")
    st.divider()
    st.caption("Database chat reads and writes ecommerce records using the configured database role.")

db_tab, docs_tab, info_tab = st.tabs(["🗄️ Database", "📚 Document Chat", "ℹ️ How it works"])

with db_tab:
    chat_tab, explorer_tab = st.tabs(["💬 AI Chat", "🧭 Tables & data"])
    with chat_tab:
        head_left, head_right = st.columns([5, 1])
        head_left.subheader("Ask questions about the ecommerce database")
        if "db_history" not in st.session_state:
            st.session_state.db_history = []
        if head_right.button("🗑️ New chat", key="db_new_chat", help="Clear this conversation and its context"):
            st.session_state.db_history = []
            st.rerun()
        st.caption(
            "Sample store data: customers & addresses, products, brands & categories, orders & order history, "
            "reviews, coupons and wishlists. Ask in plain language to query, join, add, update or delete data. "
            "Writes are checked and committed to PostgreSQL; follow-up questions are supported."
        )

        clicked = None
        with st.expander("💡 Example questions — click one to run it", expanded=not st.session_state.db_history):
            cols = st.columns(len(EXAMPLES))
            for col, (group, questions) in zip(cols, EXAMPLES.items()):
                col.markdown(f"**{group}**")
                for i, example in enumerate(questions):
                    if col.button(example, key=f"ex_{group}_{i}"):
                        clicked = example

        if not st.session_state.db_history:
            st.info("👋 Hi! Pick an example above or type your own question below. "
                    "⚡ marks instant answers; anything else is written by the AI. Type **help** any time.")

        for idx, item in enumerate(st.session_state.db_history):
            with st.chat_message(item["role"]):
                if item.get("steps"):
                    with st.expander("🧭 How I got this answer", expanded=False):
                        for s in item["steps"]:
                            st.write(s)
                st.markdown(item["content"])
                render_details(item, key=f"h{idx}")

        question = st.chat_input("Ask, join, add, update or delete database records…", key="db_input") or clicked
        if question:
            run_db_question(get_db_service(), question)

    with explorer_tab:
        st.subheader("Browse database tables")
        st.caption("Live PostgreSQL data and column details for every application table. Choose a page size and navigate through records.")
        try:
            service = get_db_service()
            tables = service.executor.list_tables()
            names = [t["name"] for t in tables]
            if names:
                picked = st.selectbox("Table", names, key="explorer_table")
                selected_meta = next((t for t in tables if t["name"] == picked), {})
                page_size = st.selectbox("Rows per page", [25, 50, 100, 250, 500], index=1, key="explorer_page_size")
                page = st.number_input("Page", min_value=1, value=1, step=1, key=f"explorer_page_{picked}")
                offset = (int(page) - 1) * page_size
                col_tab, data_tab = st.tabs(["📐 Columns", "📋 Data"])
                with col_tab:
                    show_table(pd.DataFrame(service.executor.table_columns(picked)))
                with data_tab:
                    cols, rows = service.executor.table_page(picked, page_size, offset)
                    st.caption(f"Estimated table size: {max(0, int(selected_meta.get('estimated_rows') or 0)):,} rows · showing {offset + 1}–{offset + len(rows):,}")
                    if rows:
                        show_table(pd.DataFrame(rows, columns=cols))
                        st.download_button("⬇️ Download this page as CSV", pd.DataFrame(rows, columns=cols).to_csv(index=False).encode("utf-8"),
                                           file_name=f"{picked}_page_{int(page)}.csv", mime="text/csv", key=f"table_dl_{picked}_{int(page)}")
                    else:
                        st.info("No rows on this page.")
                    left, right = st.columns(2)
                    if left.button("← Previous", disabled=page <= 1, key=f"prev_{picked}"):
                        st.session_state[f"explorer_page_{picked}"] = int(page) - 1
                        st.rerun()
                    if right.button("Next →", disabled=len(rows) < page_size, key=f"next_{picked}"):
                        st.session_state[f"explorer_page_{picked}"] = int(page) + 1
                        st.rerun()
            else:
                st.info("No application tables were found in the connected database.")
        except Exception as exc:
            st.error(f"Could not load database tables: {exc}")

with docs_tab:
    st.subheader("Upload documents and ask grounded questions")
    st.write("Supported: PDF, DOCX, TXT and Markdown. Embeddings and document metadata are stored in a local FAISS index.")
    st.caption("For existing documents to use heading-aware chunks, re-upload them once. Re-ingestion replaces the old chunks for each source.")
    provider_default = "Groq API" if settings.rag_answer_provider.lower() == "groq" else "Ollama (local)"
    provider_label = st.radio(
        "Document answer model",
        ["Ollama (local)", "Groq API"],
        index=1 if provider_default == "Groq API" else 0,
        horizontal=True,
        key="rag_answer_provider_choice",
        help="This choice changes document answer generation only. Embeddings and database chat continue to use Ollama.",
    )
    answer_provider = "groq" if provider_label == "Groq API" else "ollama"
    groq_ready = bool(settings.groq_api_key.strip())
    if answer_provider == "groq":
        if groq_ready:
            st.caption(f"Groq model: `{settings.groq_model}`. Retrieved document passages are sent to Groq for answer generation.")
        else:
            st.warning("Add your Groq API key as `GROQ_API_KEY` in `.env`, then restart the app to enable Groq answers.")
    uploads = st.file_uploader(
        "Upload documentation",
        type=["pdf", "docx", "txt", "md"],
        accept_multiple_files=True,
        key="doc_upload",
    )
    if st.button("Ingest selected documents", type="primary", disabled=not uploads):
        total = 0
        progress = st.progress(0)
        try:
            rag = get_rag_service()
            for i, uploaded in enumerate(uploads):
                if uploaded.size > settings.max_upload_mb * 1024 * 1024:
                    st.warning(f"Skipped {uploaded.name}: exceeds {settings.max_upload_mb} MB.")
                    continue
                pages = extract_document(uploaded.name, uploaded.getvalue())
                chunks = chunk_pages(pages, uploaded.name)
                total += rag.ingest(chunks)
                progress.progress((i + 1) / len(uploads))
            st.success(f"Ingestion completed. Stored {total} chunk(s).")
        except (ExtractionError, OllamaError, Exception) as exc:
            st.error(f"Ingestion failed: {exc}")

    store = get_rag_service().store
    with st.expander("Indexed documents"):
        sources = store.list_sources()
        if sources:
            for source in sources:
                c1, c2 = st.columns([4, 1])
                c1.write(source)
                if c2.button("Delete", key=f"delete_{source}"):
                    deleted = store.delete_source(source)
                    st.success(f"Deleted {deleted} chunk(s) from {source}.")
                    st.rerun()
        else:
            st.caption("No documents indexed yet.")

    sources = store.list_sources()
    if not sources:
        st.info("Upload and ingest a document to start a document chat.")
    selected_source = st.selectbox("Chat with document", sources, key="rag_selected_source") if sources else None
    if selected_source:
        histories = st.session_state.setdefault("rag_histories", {})
        history = histories.setdefault(selected_source, [])
        if st.button("＋ New chat", key=f"new_chat_{selected_source}"):
            histories[selected_source] = []
            st.rerun()
    else:
        history = []
    for item in history:
        with st.chat_message(item["role"]):
            st.markdown(item["content"])
            if item.get("answer_model"):
                st.caption(f"Answer model: {item.get('answer_provider', '').title()} · {item['answer_model']}")
            if item.get("sources"):
                st.caption("Sources: " + " · ".join(item["sources"]))
            if item.get("timings"):
                timing = item["timings"]
                pieces = []
                if timing.get("retrieval_ms") is not None:
                    pieces.append(f"🔎 Retrieval {timing['retrieval_ms']} ms")
                if timing.get("answer_ms") is not None:
                    pieces.append(f"✍️ Answer {timing['answer_ms'] / 1000:.1f}s")
                st.caption(" · ".join(pieces))
            show_retrieved_chunks(item.get("matches", []))
    rag_question = st.chat_input(
        "Ask a question about this document...", key="rag_input",
        disabled=not selected_source or (answer_provider == "groq" and not groq_ready),
    )
    if rag_question:
        history.append({"role": "user", "content": rag_question})
        with st.chat_message("user"):
            st.markdown(rag_question)
        with st.chat_message("assistant"):
            try:
                with st.spinner("Finding relevant passages..."):
                    result = get_rag_service().ask_stream(
                        rag_question, source=selected_source, provider=answer_provider
                    )
                if isinstance(result["answer"], str):
                    answer = result["answer"]
                    st.markdown(answer)
                else:
                    answer = st.write_stream(result["answer"])
                if result["sources"]:
                    st.caption("Sources: " + " · ".join(result["sources"]))
                st.caption(f"Answer model: {result.get('provider', answer_provider).title()} · {result.get('model', '')}")
                timing = result.get("timings", {})
                pieces = []
                if timing.get("retrieval_ms") is not None:
                    pieces.append(f"🔎 Retrieval {timing['retrieval_ms']} ms")
                if timing.get("answer_ms") is not None:
                    pieces.append(f"✍️ Answer {timing['answer_ms'] / 1000:.1f}s")
                if pieces:
                    st.caption(" · ".join(pieces))
                show_retrieved_chunks(result.get("matches", []))
                history.append({
                    "role": "assistant", "content": answer, "sources": result["sources"],
                    "matches": result.get("matches", []), "timings": timing,
                    "answer_provider": result.get("provider", answer_provider),
                    "answer_model": result.get("model", ""),
                })
            except Exception as exc:
                st.error(f"Document chat failed: {exc}")
                history.append({"role": "assistant", "content": f"Unable to answer: {exc}"})

with info_tab:
    st.subheader("How this chatbot works")
    st.caption("Everything below reflects the settings this app is running with right now.")
    st.markdown(
        "| What | Value |\n|---|---|\n"
        f"| Database SQL model (LLM) | `{settings.ollama_chat_model}` via Ollama |\n"
        f"| Document answer provider | `{answer_provider}` (`{settings.groq_model if answer_provider == 'groq' else settings.ollama_chat_model}`) |\n"
        f"| Document retrieval embedding model (chunks **and** questions) | `{settings.ollama_embed_model}` via Ollama |\n"
        f"| Vector store | FAISS IndexFlatIP, cosine similarity (`{settings.faiss_dir}`) |\n"
        f"| Chunk size / overlap | {settings.chunk_size} / {settings.chunk_overlap} characters |\n"
        f"| Retrieval | top {settings.rag_top_k} chunks; keep distance ≤ {settings.rag_max_distance}; minimum context {settings.rag_min_context_chars} characters |\n"
        "| Document answer limit | Up to 1,800 generated tokens |\n"
        f"| SQL safety | app-table allowlist, max {settings.sql_max_rows} read rows, {settings.sql_timeout_ms} ms timeout |\n"
        f"| Result cache | {settings.sql_cache_ttl_s} s · models kept loaded for {settings.ollama_keep_alive} |"
    )
    flow_left, flow_right = st.columns(2)
    flow_left.markdown("**🗄️ Database chat flow**")
    flow_left.graphviz_chart('''digraph { rankdir=TB; node [shape=box, style="rounded,filled", fillcolor="#eef2ff", fontname="Helvetica"];
        Q [label="Your question"]; G [label="Guards: empty, greeting,\\nhelp"];
        QQ [label="Quick-query match\\n(no AI needed)", fillcolor="#fef9c3"]; AI [label="LLM writes SQL\\n(+ chat context)", fillcolor="#dcfce7"];
        V [label="SQLGlot validator\\nSELECT / INSERT / UPDATE / DELETE", fillcolor="#fee2e2"]; DB [label="PostgreSQL\\ntransaction + timeout", fillcolor="#e0f2fe"];
        A [label="Format exact query result", fillcolor="#dcfce7"]; UI [label="Result + SQL + table + chart"];
        Q -> G -> QQ; QQ -> V [label="hit"]; QQ -> AI [label="miss"]; AI -> V; V -> DB -> A -> UI; }''')
    flow_right.markdown("**📚 Document chat flow**")
    flow_right.graphviz_chart(f'''digraph {{ rankdir=TB; node [shape=box, style="rounded,filled", fillcolor="#eef2ff", fontname="Helvetica"];
        U [label="Upload PDF / DOCX / TXT / MD"]; E [label="Extract text + headings"]; C [label="Section chunks with heading paths,\\nsentence + word boundaries"];
        EM [label="{settings.ollama_embed_model}\\n→ normalized vectors", fillcolor="#dcfce7"]; FS [label="FAISS IndexFlatIP\\n+ local metadata", fillcolor="#e0f2fe"];
        Q [label="Your question"]; QE [label="{settings.ollama_embed_model}\\nembeds the question", fillcolor="#dcfce7"];
        S [label="Cosine search\\n+ distance filter"]; L [label="Selected Ollama / Groq model\\nstreams cited answer", fillcolor="#dcfce7"];
        U -> E -> C -> EM -> FS; Q -> QE -> S -> L; FS -> S; }}''')
    guide = Path(__file__).parent / "docs" / "how_it_works.md"
    st.markdown(guide.read_text(encoding="utf-8") if guide.exists() else "_docs/how_it_works.md was not found._")


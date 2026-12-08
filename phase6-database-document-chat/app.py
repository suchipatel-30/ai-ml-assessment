import streamlit as st
from dotenv import load_dotenv
load_dotenv()

from src.common.config import get_settings
from src.llm.ollama_client import OllamaClient, OllamaError
from src.database_chat.service import DatabaseChatService
from src.document_chat.extraction import extract_document, ExtractionError
from src.document_chat.chunking import chunk_pages
from src.document_chat.rag_service import RAGService
from src.document_chat.vector_store import DocumentVectorStore

st.set_page_config(page_title="Phase 6 AI Chat", page_icon="💬", layout="wide")
settings = get_settings()

st.title("Phase 6 — Database Chat & Documentation Chatbot")
st.caption("OpenCart-inspired PostgreSQL database + document-grounded RAG using local Ollama models.")

with st.sidebar:
    st.header("System status")
    ok, message = OllamaClient().health()
    st.write("🟢 Ollama connected" if ok else "🔴 Ollama unavailable")
    if not ok:
        st.caption(message)
    st.write(f"Chat model: `{settings.ollama_chat_model}`")
    st.write(f"Embedding model: `{settings.ollama_embed_model}`")
    st.divider()
    st.caption("Database chat requires PostgreSQL and the dedicated read-only database role.")

db_tab, docs_tab = st.tabs(["🗄️ Database Chat", "📚 Document Chat"])

with db_tab:
    st.subheader("Ask questions about the ecommerce database")
    st.caption(
        "This database contains sample ecommerce data about customers and addresses, products and categories, "
        "and orders with their purchased items. Ask in plain language; the chat translates your question into a "
        "read-only database query."
    )
    with st.expander("What can I ask?", expanded=True):
        st.markdown(
            """
            - **Customers:** counts, names, contact details, and customer status.  
              *How many active customers are there? Which city does Alex live in?*
            - **Products and stock:** product names, models, prices, availability, and categories.  
              *Which products are out of stock? Show active products under $50.*
            - **Orders:** order totals, dates, statuses, and customer order history.  
              *How many orders are pending? Show total revenue by order status.*
            - **Items in orders:** products and quantities within each order.  
              *Which products have been ordered most often? What items are in order 12?*

            This is a compact OpenCart-style learning database. It does not include every feature of a live store,
            such as payments, shipping, or promotions. Questions work best when they name a subject and a useful
            filter or grouping, such as a date range, status, or category.
            """
        )
    if "db_history" not in st.session_state:
        st.session_state.db_history = []
    for item in st.session_state.db_history:
        with st.chat_message(item["role"]):
            st.markdown(item["content"])
            if item.get("sql"):
                with st.expander("Generated SQL"):
                    st.code(item["sql"], language="sql")
                if item.get("rows") is not None:
                    st.dataframe(item["rows"], use_container_width=True)
    question = st.chat_input("Ask a question about customers, products or orders...", key="db_input")
    if question:
        st.session_state.db_history.append({"role": "user", "content": question})
        with st.chat_message("user"):
            st.markdown(question)
        with st.chat_message("assistant"):
            try:
                with st.spinner("Generating, validating and safely executing SQL..."):
                    service = DatabaseChatService()
                    sql, columns, rows, answer = service.ask(question)
                st.markdown(answer)
                if sql:
                    st.caption(f"Query returned {len(rows)} row(s).")
                    with st.expander("Generated SQL"):
                        st.code(sql, language="sql")
                    if rows:
                        st.dataframe(rows, use_container_width=True)
                    else:
                        st.info("The query completed successfully but returned no matching records.")
                    st.session_state.db_history.append({"role": "assistant", "content": answer, "sql": sql, "rows": rows})
                else:
                    st.session_state.db_history.append({"role": "assistant", "content": answer})
            except Exception as exc:
                # Keep database/driver details out of the chat transcript. The full
                # exception remains available in the server logs when debugging.
                import logging
                logging.exception("Database chat could not answer the question")
                apology = "Sorry, I’m not able to provide a proper answer to that question right now. Please try rephrasing it or asking about customers, products, or orders."
                st.warning(apology)
                st.session_state.db_history.append({"role": "assistant", "content": apology})

with docs_tab:
    st.subheader("Upload documents and ask grounded questions")
    st.write("Supported: PDF, DOCX, TXT and Markdown. Documents are stored in the local Chroma vector store.")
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
            rag = RAGService()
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

    store = DocumentVectorStore()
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
            if item.get("sources"):
                st.caption("Sources: " + " · ".join(item["sources"]))
    rag_question = st.chat_input("Ask a question about this document...", key="rag_input", disabled=not selected_source)
    if rag_question:
        history.append({"role": "user", "content": rag_question})
        with st.chat_message("user"):
            st.markdown(rag_question)
        with st.chat_message("assistant"):
            try:
                with st.spinner("Thinking..."):
                    result = RAGService().ask(rag_question, source=selected_source)
                st.markdown(result["answer"])
                if result["sources"]:
                    st.caption("Sources: " + " · ".join(result["sources"]))
                history.append({
                    "role": "assistant", "content": result["answer"], "sources": result["sources"]
                })
            except Exception as exc:
                st.error(f"Document chat failed: {exc}")
                history.append({"role": "assistant", "content": f"Unable to answer: {exc}"})

# How the chatbot works

This app has two separate assistants that share the interface but answer from different sources:

- **Database Chat** answers questions about the live OpenCart-style PostgreSQL tables. It can read and make approved data changes.
- **Document Chat** answers questions from files you upload and index. It retrieves passages, then asks a language model to explain them with citations.

The models do not have direct access to each other's data. Database answers come from SQL results; document answers must be supported by retrieved passages.

## 1. Models and services

| Task | Service/model | Role |
|---|---|---|
| Write database SQL | Ollama chat model (`OLLAMA_CHAT_MODEL`; Docker default `gpt-oss:20b`) | Turns a database question into one SQL statement. |
| Embed document passages and questions | Ollama `nomic-embed-text` by default | Produces vectors used for semantic retrieval. The same embedding model must be used for both. |
| Write document answers | Selected in the Document Chat tab: Ollama or Groq | Reads retrieved passages and streams a cited answer. Groq is optional; only retrieved passages are sent to it. |
| Store and search vectors | FAISS `IndexFlatIP` | Exact inner-product search over normalized vectors, equivalent to cosine similarity. |

In Docker, Ollama is configured at `http://192.168.1.195:11434`, with `gpt-oss:20b` for chat and `nomic-embed-text` for embeddings. The Document Chat provider selector determines whether its answer generation uses that Ollama model or Groq. The embedding model stays on Ollama either way.

## 2. Document Chat: upload to answer

### A. Upload and extract

1. Choose one or more PDF, DOCX, TXT, or Markdown files and select **Ingest selected documents**.
2. The extractor reads PDF text page by page, DOCX paragraphs, or plain text. PDF page numbers are retained. DOCX headings are recognized from heading styles; Markdown headings are read from `#` markers. PDF headings are estimated from text size and bold styling.
3. A scanned PDF without a text layer may produce no usable text. OCR is not currently included. DOCX tables are not currently extracted as table structures.

### B. Split text into chunks

The chunker works within each page or text section so a chunk does not cross a PDF page boundary:

1. It tracks heading levels and builds a heading path such as `Returns > Refunds`.
2. The heading path is prefixed to each chunk in that section. This gives a retrieved passage useful context even when its heading was on an earlier page or paragraph.
3. Long section text is split to about **1,200 characters** per chunk by default, with about **180 characters of overlap**. These are character counts, not strict token counts.
4. It prefers a sentence ending (`.`, `?`, `!`, or `;`) in the latter part of the chunk window. If it cannot find one, it cuts at a whitespace boundary, keeping whole words intact.
5. The overlap repeats text from the end of one chunk at the start of the next. This helps retrieve facts that fall near a split. `CHUNK_SIZE` and `CHUNK_OVERLAP` can be changed in `.env`; re-ingest documents after changing them.

### C. Embed and store

1. Ollama's `/api/embed` endpoint converts each chunk to a numeric vector using `OLLAMA_EMBED_MODEL` (Docker default `nomic-embed-text`).
2. Each vector is L2-normalized and added to a FAISS `IndexFlatIP` index. Because the vectors are normalized, their inner product is cosine similarity.
3. The text and metadata—source filename, page, heading and chunk number—are stored alongside the FAISS index under `FAISS_DIR`.
4. Re-ingesting a source replaces that source's existing chunks. Changing embedding models makes old vectors incompatible; use a fresh index or delete and re-ingest all documents with the new model.

### D. Retrieve evidence for a question

For each question, Document Chat performs these steps:

1. Embed the question with the same Ollama embedding model used for the chunks. Query vectors are cached in memory for five minutes; document retrieval results are still searched for each question.
2. Search FAISS for the closest chunks. The Document Chat tab restricts search to the selected document. Default settings request the best **12** chunks (`RAG_TOP_K=12`), sorted from highest similarity to lowest.
3. Convert each cosine similarity to a distance using `distance = 1 - similarity`. The default acceptance rule is **distance ≤ 0.65**, equivalent to **similarity ≥ 0.35** (`RAG_MAX_DISTANCE=0.65`). Chunks outside that threshold are not sent to the answer model. These are tunable starting values, not a guarantee that a passage answers a question; embedding scores vary by document and question.
4. If no chunks pass the threshold, or the remaining context is shorter than `RAG_MIN_CONTEXT_CHARS` (80 by default), the app returns “I don't know based on the uploaded documents.” without calling the answer model.
5. The app shows the ranked matches, similarity scores and passage text in **Retrieved chunks and cosine scores**. Inspect this when an answer misses a detail: it shows exactly which evidence was available to the model.

### E. Generate and display the answer

1. The question and accepted passages are sent to the selected answer provider. The prompt instructs it to use only those passages, give a complete answer, and cite factual claims as `[Source: filename, page N]` when a page is available.
2. Answers stream into the chat and can use up to **1,800 generated tokens**. Sources, provider/model, timing and retrieved evidence are displayed with the response.
3. Each question is retrieved independently. Previous Document Chat turns are displayed in the conversation but are not added to the next question's retrieval prompt. Ask a self-contained follow-up or repeat the relevant document/topic if needed.

### What the retrieval settings mean

| Setting | Default | Effect |
|---|---:|---|
| `CHUNK_SIZE` | 1200 characters | Approximate maximum chunk length before heading prefix. |
| `CHUNK_OVERLAP` | 180 characters | Repeated text between adjacent chunks in a section. |
| `RAG_TOP_K` | 12 | Maximum number of nearest passages requested before the threshold is applied. |
| `RAG_MAX_DISTANCE` | 0.65 | Keep only matches at or below this cosine distance (higher threshold allows weaker matches). |
| `RAG_MIN_CONTEXT_CHARS` | 80 | Minimum combined accepted passage text needed to call the answer model. |

If retrieval misses a known answer, first inspect the retrieved passages and scores. A low `RAG_TOP_K` can omit a useful passage; a low maximum distance can reject a useful but less similar passage. Raising either can also send less relevant text, so tune against representative questions. If the document itself was parsed poorly, re-upload a text-based copy or OCR the scanned file before ingestion.

## 3. Database Chat: question to database result

1. **Receive and normalize.** The app trims repeated whitespace and rejects empty, overly long or nonsensical input. Greetings, thanks, help requests and prohibited schema-change requests are handled without SQL generation.
2. **Check common questions.** A question matching a built-in quick query uses its SQL template. This covers frequent tasks such as counts, stock, revenue and recent orders.
3. **Reuse SQL when possible.** If no quick query matches, the app can reuse SQL for an identical normalized question and the same most recent follow-up SQL context. Otherwise it asks the configured Ollama chat model to write SQL using the database schema, examples and up to the last three question/SQL pairs (`DB_HISTORY_TURNS`). Successful read results can also be reused for the same SQL for `SQL_CACHE_TTL_S` seconds (30 by default).
4. **Validate the statement.** SQLGlot parses the SQL using PostgreSQL syntax. Only one `SELECT`, `INSERT`, `UPDATE`, or `DELETE` against the allowlisted application tables is accepted. DDL, multiple statements, system catalogs, other schemas, comments, locking clauses and writes hidden inside a read query are rejected. Reads receive an application-enforced maximum row limit (`SQL_MAX_ROWS`, 100 by default); an explicit smaller limit is preserved.
5. **Repair once if needed.** If generated SQL fails validation or PostgreSQL reports an execution error, the error is shortened and sent back for one corrected attempt. If that attempt fails, the app asks the user to rephrase.
6. **Execute with database safeguards.** PostgreSQL runs the query through the dedicated `phase6_app` role. Reads use a read-only transaction. Every query has a statement timeout (`SQL_TIMEOUT_MS`, 4,000 ms by default). Approved writes run in a transaction and commit on success; writes clear cached results.
7. **Show the actual result.** The app formats its response directly from returned database values; it does not ask a second model to summarize them. It displays the result table, the SQL used, and—when suitable—a chart and CSV download. The “How I got this answer” details show whether it was a quick query, cached SQL or model-written SQL, plus timing and row count.

### Database follow-ups and limits

The SQL writer receives recent question/SQL pairs so follow-ups such as “and only the shipped ones?” can reuse earlier filters. Start **New chat** to clear that context. The app can only answer from columns and records in the database; it does not know general facts or data the schema does not store. Reads are capped at `SQL_MAX_ROWS`. Data changes are limited to `INSERT`, `UPDATE` and `DELETE` on approved tables; schema changes are not allowed.

## 4. Data boundaries and troubleshooting

- **Document Chat** uses uploaded, indexed passages and semantic similarity. It does not query PostgreSQL.
- **Database Chat** queries PostgreSQL. It does not search uploaded documents.
- Both use the configured Ollama service for embeddings/SQL generation. Document answer generation can use the separately selected Groq provider.
- **Document answer is missing a detail:** expand the retrieved chunks. If the right passage is absent, check extraction, selected source, `RAG_TOP_K`, and `RAG_MAX_DISTANCE`. If the passage is present, try a more specific self-contained question.
- **Document ingestion is empty or poor:** scanned PDFs need OCR; confirm the file contains selectable text. DOCX tables are not included by the current paragraph extractor.
- **Database result seems wrong:** inspect the displayed SQL and returned table, then clarify filters, dates or status values in the question.

The live values for model, provider, chunking and retrieval are also shown in the app's **How it works** tab.

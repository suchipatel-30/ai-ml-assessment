# Document Chat retrieval architecture

## Indexing uploaded documents

Upload -> extract text and page/heading cues -> split each page/section into heading-aware chunks -> embed each chunk with Ollama -> L2-normalize vectors -> store vectors in FAISS and text/metadata in a JSON sidecar.

- PDF text is extracted page by page. DOCX paragraph text, TXT, and Markdown are also supported. Scanned PDF OCR and DOCX table extraction are not included.
- Headings are retained in each chunk as a section path. Chunks default to about 1,200 characters with 180 characters of overlap. Splits prefer sentence endings, then whitespace, and preserve whole words.
- Metadata includes source filename, page when available, heading and chunk number. Re-ingesting a source replaces its previous chunks.
- The embedding model must stay the same for documents and questions. If it changes, rebuild the index by re-ingesting all documents into a fresh or cleared index.

## Answering a question

Question -> Ollama question embedding -> exact FAISS cosine search within the selected source -> rank up to `RAG_TOP_K` matches -> keep matches with `distance <= RAG_MAX_DISTANCE` -> provide accepted text to the selected Ollama/Groq answer model -> stream cited answer.

The Docker/local example defaults are `RAG_TOP_K=12`, `RAG_MAX_DISTANCE=0.65`, and `RAG_MIN_CONTEXT_CHARS=80`. Vectors are L2-normalized, so FAISS inner product equals cosine similarity. Distance is `1 - similarity`; the default distance threshold is therefore equivalent to similarity >= 0.35. These are tunable retrieval criteria, not calibrated confidence scores. A high-ranked passage may still fail to answer the question.

The answer model receives only the question and accepted passages. It is instructed to use those passages as evidence, avoid outside knowledge, and cite the filename and page where available. If no passage passes the threshold or the combined text is below the minimum context length, the app returns “I don't know based on the uploaded documents” without an answer-model call. Answers stream with a maximum of 1,800 generated tokens.

The Document Chat UI exposes rank, cosine similarity, source, page, heading and passage text under **Retrieved chunks and cosine scores**. Use those matches to diagnose missing answers: first determine whether extraction missed the content, retrieval did not select it, the distance filter rejected it, or the answer model failed to use selected evidence.

Question embeddings are cached in memory for five minutes. Retrieval itself is performed again for each question. Previous Document Chat turns are not included in the next retrieval prompt.

## Settings and limits

Tune `CHUNK_SIZE`, `CHUNK_OVERLAP`, `RAG_TOP_K`, `RAG_MAX_DISTANCE`, and `RAG_MIN_CONTEXT_CHARS` in `.env`. Raising top-K or the distance threshold can improve recall but can also provide noisier evidence. Evaluate with representative answerable and unanswerable questions. Re-ingest after changing chunking settings. Existing Chroma data is not migrated into FAISS automatically.

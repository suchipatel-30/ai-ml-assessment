# Documentation RAG architecture

## Ingestion
Streamlit upload -> format-specific extraction -> page/paragraph metadata -> sentence-aware overlapping chunks
-> Ollama embedding endpoint -> persistent Chroma collection.

## Query
Question -> query embedding -> cosine similarity retrieval -> distance threshold
-> grounded Qwen prompt -> answer with source filename/page citations.

## Grounding
- The model is instructed to use retrieved context only.
- Retrieval results beyond the configured distance threshold are excluded.
- If no sufficiently close context is retrieved, the application returns:
  `I don't know based on the uploaded documents.`
- The model is instructed to cite source filenames and page numbers.

## Chunking
Chunk size and overlap are configurable in `.env`. The first implementation uses character-based,
sentence-aware splitting. For production, evaluate token-aware chunking, table extraction, OCR,
hybrid lexical/vector retrieval, reranking, and per-document access controls.

## Important evaluation note
A similarity threshold is dataset/model dependent. Calibrate `RAG_MAX_DISTANCE` using representative
answerable and unanswerable questions. Do not assume one threshold works for every corpus.

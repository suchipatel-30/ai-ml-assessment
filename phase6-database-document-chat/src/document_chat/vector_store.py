import hashlib
import json
import os
import tempfile
import threading
from pathlib import Path

import numpy as np

from src.common.cache import TTLCache
from src.common.config import get_settings
from src.llm.ollama_client import OllamaClient


class DocumentVectorStore:
    """Persistent exact cosine search using FAISS plus a JSON text/metadata sidecar."""

    def __init__(self):
        try:
            import faiss
        except ImportError as exc:
            raise RuntimeError("FAISS is missing. Install the project requirements (faiss-cpu).") from exc

        settings = get_settings()
        self.faiss = faiss
        self.directory = Path(settings.faiss_dir)
        self.directory.mkdir(parents=True, exist_ok=True)
        self.index_path = self.directory / "documents.index"
        self.records_path = self.directory / "documents.json"
        self.llm = OllamaClient()
        self.query_embedding_cache = TTLCache(ttl_seconds=300, maxsize=256)
        self.lock = threading.RLock()
        self.index = None
        self.records: dict[str, dict] = {}
        self._load()

    def _load(self) -> None:
        if self.index_path.exists() != self.records_path.exists():
            raise RuntimeError("FAISS index and metadata files are out of sync; re-ingest the indexed documents.")
        if not self.index_path.exists():
            return
        try:
            self.index = self.faiss.read_index(str(self.index_path))
            self.records = json.loads(self.records_path.read_text(encoding="utf-8"))
            if self.index.ntotal != len(self.records):
                raise RuntimeError("FAISS index and metadata record counts do not match.")
        except Exception as exc:
            raise RuntimeError(f"Could not load the local FAISS document index: {exc}") from exc

    @staticmethod
    def _stable_id(chunk: dict) -> tuple[str, int]:
        raw = f'{chunk["source"]}|{chunk.get("page")}|{chunk["chunk_index"]}|{chunk["text"][:100]}'
        digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()
        # Keep within signed int64 for FAISS IndexIDMap.
        return digest, int(digest[:15], 16)

    def _persist(self) -> None:
        if self.index is None:
            return
        with tempfile.NamedTemporaryFile(dir=self.directory, delete=False) as temp_index:
            index_temp_path = temp_index.name
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=self.directory, delete=False) as temp_json:
            json_temp_path = temp_json.name
            json.dump(self.records, temp_json, ensure_ascii=False, separators=(",", ":"))
        try:
            self.faiss.write_index(self.index, index_temp_path)
            os.replace(index_temp_path, self.index_path)
            os.replace(json_temp_path, self.records_path)
        finally:
            for path in (index_temp_path, json_temp_path):
                if os.path.exists(path):
                    os.unlink(path)

    def _ensure_index(self, dimension: int) -> None:
        if self.index is None:
            self.index = self.faiss.IndexIDMap2(self.faiss.IndexFlatIP(dimension))
        elif self.index.d != dimension:
            raise ValueError(
                f"Embedding dimension changed from {self.index.d} to {dimension}. "
                "Use a new FAISS directory or re-ingest all documents with the same embedding model."
            )

    def add_chunks(self, chunks: list[dict]) -> int:
        if not chunks:
            return 0
        texts = [chunk["text"] for chunk in chunks]
        embeddings = self.llm.embed_many(texts)
        vectors = np.asarray(embeddings, dtype=np.float32)
        if vectors.ndim != 2 or len(vectors) != len(chunks):
            raise ValueError("The embedding service returned an unexpected vector shape.")
        self.faiss.normalize_L2(vectors)

        records_to_add = []
        for chunk, vector in zip(chunks, vectors):
            digest, faiss_id = self._stable_id(chunk)
            metadata = {
                "source": chunk["source"],
                "page": int(chunk["page"]) if chunk.get("page") is not None else -1,
                "chunk_index": int(chunk["chunk_index"]),
            }
            if chunk.get("heading"):
                metadata["heading"] = chunk["heading"]
            records_to_add.append((digest, faiss_id, chunk["text"], metadata, vector.copy()))

        with self.lock:
            self._ensure_index(vectors.shape[1])
            sources = {chunk["source"] for chunk in chunks}
            old_ids = [int(key) for key, record in self.records.items()
                       if record["metadata"].get("source") in sources]
            if old_ids:
                self.index.remove_ids(np.asarray(old_ids, dtype=np.int64))
                for faiss_id in old_ids:
                    self.records.pop(str(faiss_id), None)

            ids = np.asarray([item[1] for item in records_to_add], dtype=np.int64)
            added_vectors = np.asarray([item[4] for item in records_to_add], dtype=np.float32)
            self.index.add_with_ids(added_vectors, ids)
            for digest, faiss_id, text, metadata, _ in records_to_add:
                self.records[str(faiss_id)] = {"id": digest, "text": text, "metadata": metadata}
            self._persist()
        return len(texts)

    def search(self, query: str, top_k: int = 10, source: str | None = None) -> list[dict]:
        cache_key = " ".join(query.lower().split())
        vectors = self.query_embedding_cache.get(cache_key)
        if vectors is None:
            vectors = self.llm.embed_many([query])
            self.query_embedding_cache.set(cache_key, vectors)
        query_vector = np.asarray(vectors, dtype=np.float32)
        self.faiss.normalize_L2(query_vector)
        limit = max(1, int(top_k))

        with self.lock:
            if self.index is None or self.index.ntotal == 0:
                return []
            candidate_count = min(self.index.ntotal, limit)
            matches = []
            while True:
                similarities, ids = self.index.search(query_vector, candidate_count)
                matches = []
                for similarity, faiss_id in zip(similarities[0], ids[0]):
                    if faiss_id < 0:
                        continue
                    record = self.records.get(str(int(faiss_id)))
                    if record is None or (source and record["metadata"].get("source") != source):
                        continue
                    score = float(similarity)
                    matches.append({
                        "text": record["text"],
                        "metadata": record["metadata"],
                        "distance": 1.0 - score,
                        "similarity": score,
                    })
                if len(matches) >= limit or candidate_count >= self.index.ntotal:
                    break
                candidate_count = min(self.index.ntotal, max(candidate_count + 1, candidate_count * 2))

        matches.sort(key=lambda match: match["distance"])
        matches = matches[:limit]
        for rank, match in enumerate(matches, start=1):
            match["rank"] = rank
        return matches

    def list_sources(self) -> list[str]:
        with self.lock:
            return sorted({record["metadata"].get("source", "") for record in self.records.values()
                           if record["metadata"].get("source")})

    def delete_source(self, source: str) -> int:
        with self.lock:
            ids = [int(key) for key, record in self.records.items()
                   if record["metadata"].get("source") == source]
            if not ids:
                return 0
            self.index.remove_ids(np.asarray(ids, dtype=np.int64))
            for faiss_id in ids:
                self.records.pop(str(faiss_id), None)
            self._persist()
            return len(ids)

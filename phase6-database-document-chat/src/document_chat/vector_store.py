import hashlib
import chromadb
from src.common.config import get_settings
from src.llm.ollama_client import OllamaClient

class DocumentVectorStore:
    def __init__(self):
        settings = get_settings()
        self.client = chromadb.PersistentClient(path=settings.chroma_dir)
        self.collection = self.client.get_or_create_collection(
            name=settings.chroma_collection,
            metadata={"hnsw:space": "cosine"},
        )
        self.llm = OllamaClient()

    def add_chunks(self, chunks: list[dict]) -> int:
        if not chunks:
            return 0
        texts = [c["text"] for c in chunks]
        embeddings = self.llm.embed_many(texts)
        ids, metadatas = [], []
        for c in chunks:
            raw = f'{c["source"]}|{c.get("page")}|{c["chunk_index"]}|{c["text"][:100]}'
            ids.append(hashlib.sha256(raw.encode("utf-8")).hexdigest())
            metadatas.append({
                "source": c["source"],
                "page": int(c["page"]) if c.get("page") is not None else -1,
                "chunk_index": int(c["chunk_index"]),
            })
        self.collection.upsert(ids=ids, documents=texts, embeddings=embeddings, metadatas=metadatas)
        return len(texts)

    def search(self, query: str, top_k: int = 5, source: str | None = None) -> list[dict]:
        vectors = self.llm.embed_many([query])
        query_args = {}
        if source:
            query_args["where"] = {"source": source}
        result = self.collection.query(
            query_embeddings=vectors,
            n_results=max(1, top_k),
            include=["documents", "metadatas", "distances"],
            **query_args,
        )
        matches = []
        docs = (result.get("documents") or [[]])[0]
        metas = (result.get("metadatas") or [[]])[0]
        distances = (result.get("distances") or [[]])[0]
        for doc, meta, distance in zip(docs, metas, distances):
            matches.append({"text": doc, "metadata": meta, "distance": float(distance)})
        return matches

    def list_sources(self) -> list[str]:
        data = self.collection.get(include=["metadatas"])
        return sorted({m.get("source", "") for m in (data.get("metadatas") or []) if m.get("source")})

    def delete_source(self, source: str) -> int:
        data = self.collection.get(where={"source": source}, include=[])
        ids = data.get("ids", [])
        if ids:
            self.collection.delete(ids=ids)
        return len(ids)

import threading

import numpy as np

from src.common.cache import TTLCache
from src.document_chat.vector_store import DocumentVectorStore


class _Embedder:
    def __init__(self):
        self.calls = []

    def embed_many(self, texts):
        self.calls.append(texts)
        return [[1.0, 0.0] for _ in texts]


class _FakeFaiss:
    @staticmethod
    def normalize_L2(vectors):
        norms = np.linalg.norm(vectors, axis=1, keepdims=True)
        np.divide(vectors, norms, out=vectors, where=norms != 0)


class _Index:
    ntotal = 3

    def search(self, _query, k):
        scores = [(0.9, 11), (0.7, 22), (0.2, 33)][:k]
        similarities = np.full((1, k), -np.inf, dtype=np.float32)
        ids = np.full((1, k), -1, dtype=np.int64)
        for index, (score, faiss_id) in enumerate(scores):
            similarities[0, index] = score
            ids[0, index] = faiss_id
        return similarities, ids


def _store():
    store = object.__new__(DocumentVectorStore)
    store.llm = _Embedder()
    store.faiss = _FakeFaiss()
    store.index = _Index()
    store.records = {
        "11": {"text": "first", "metadata": {"source": "a.pdf", "page": 1}},
        "22": {"text": "second", "metadata": {"source": "b.pdf", "page": 2}},
        "33": {"text": "third", "metadata": {"source": "a.pdf", "page": 3}},
    }
    store.query_embedding_cache = TTLCache(ttl_seconds=300, maxsize=8)
    store.lock = threading.RLock()
    return store


def test_faiss_search_returns_cosine_rank_and_source_filter():
    store = _store()

    matches = store.search("Which policy?", top_k=2, source="a.pdf")

    assert [item["text"] for item in matches] == ["first", "third"]
    assert [item["rank"] for item in matches] == [1, 2]
    assert np.allclose([item["similarity"] for item in matches], [0.9, 0.2])
    assert np.allclose([item["distance"] for item in matches], [0.1, 0.8])


def test_repeated_question_reuses_its_embedding():
    store = _store()

    store.search("What is the policy?")
    store.search("  WHAT is the policy? ")

    assert store.llm.calls == [["What is the policy?"]]

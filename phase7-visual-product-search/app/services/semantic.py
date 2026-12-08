"""Sentence-embedding model for TEXT<->TEXT meaning ('perfume' ~ 'fragrance / eau de parfum').
SigLIP stays responsible for image<->image and text<->image; this model fixes weak text semantics."""
import threading

import numpy as np

from app.config import settings


class SemanticService:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.model = None

    @property
    def loaded(self) -> bool:
        return self.model is not None

    def load(self) -> None:
        if self.model is not None:
            return
        with self._lock:
            if self.model is None:
                from sentence_transformers import SentenceTransformer
                self.model = SentenceTransformer(settings.semantic_model)

    def embed(self, texts: list[str]) -> np.ndarray:
        self.load()
        v = self.model.encode(texts, normalize_embeddings=True, convert_to_numpy=True, batch_size=32)
        if v.shape[1] != settings.semantic_dim:
            raise RuntimeError(f"SEMANTIC_DIM={settings.semantic_dim} but model outputs {v.shape[1]}")
        return v.astype(np.float32)


semantic = SemanticService()

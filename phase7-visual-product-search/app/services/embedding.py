"""SigLIP 2 embedding service (lazy-loaded singleton, thread-safe, L2-normalised outputs)."""
from __future__ import annotations

import io
import threading

import numpy as np
from fastapi import HTTPException
from PIL import Image, ImageOps

from app.config import settings


class EmbeddingService:
    def __init__(self) -> None:
        self._load_lock = threading.Lock()
        self._infer_lock = threading.Lock()
        self.model = None
        self.processor = None
        self.device = "cpu"
        self.logit_scale = 1.0   # exp(logit_scale) from the checkpoint
        self.logit_bias = 0.0

    @property
    def loaded(self) -> bool:
        return self.model is not None

    def load(self) -> None:
        if self.loaded:
            return
        with self._load_lock:
            if self.loaded:
                return
            import torch
            from transformers import AutoModel, AutoProcessor

            dev = settings.device
            if dev == "auto":
                dev = "cuda" if torch.cuda.is_available() else (
                    "mps" if getattr(torch.backends, "mps", None) and torch.backends.mps.is_available() else "cpu")
            self.device = dev
            model = AutoModel.from_pretrained(settings.embed_model).to(dev).eval()
            self.processor = AutoProcessor.from_pretrained(settings.embed_model)
            self.logit_scale = float(model.logit_scale.exp().item())
            self.logit_bias = float(model.logit_bias.item())
            self.model = model
            # sanity check embedding dimension against the DB column
            probe = self.embed_texts(["probe"])
            if probe.shape[1] != settings.embed_dim:
                raise RuntimeError(
                    f"EMBED_DIM={settings.embed_dim} but model outputs {probe.shape[1]} dims. Fix .env and recreate tables.")

    # ---- helpers -------------------------------------------------------
    @staticmethod
    def _tensor(feats):
        import torch
        if torch.is_tensor(feats):
            return feats
        return getattr(feats, "pooler_output", feats[0])

    @staticmethod
    def _normalise(arr: np.ndarray) -> np.ndarray:
        return (arr / np.clip(np.linalg.norm(arr, axis=1, keepdims=True), 1e-12, None)).astype(np.float32)

    def embed_images(self, images: list[Image.Image]) -> np.ndarray:
        import torch
        self.load()
        inputs = self.processor(images=images, return_tensors="pt")
        inputs = {k: v.to(self.device) for k, v in inputs.items()}
        with self._infer_lock, torch.no_grad():
            feats = self._tensor(self.model.get_image_features(**inputs))
        return self._normalise(feats.float().cpu().numpy())

    def embed_texts(self, texts: list[str]) -> np.ndarray:
        import torch
        if self.model is None:
            self.load()
        texts = [t.lower().strip() for t in texts]  # SigLIP 2 was trained on lower-cased text
        inputs = self.processor(text=texts, padding="max_length", truncation=True,
                                max_length=settings.text_max_len, return_tensors="pt")
        inputs = {k: v.to(self.device) for k, v in inputs.items()}
        with self._infer_lock, torch.no_grad():
            feats = self._tensor(self.model.get_text_features(**inputs))
        return self._normalise(feats.float().cpu().numpy())


embedder = EmbeddingService()


def decode_image(data: bytes) -> Image.Image:
    """Validate + decode an uploaded image into an RGB PIL image."""
    if len(data) > settings.max_upload_mb * 1024 * 1024:
        raise HTTPException(413, f"Image larger than {settings.max_upload_mb} MB")
    try:
        img = Image.open(io.BytesIO(data))
        img.load()
        img = ImageOps.exif_transpose(img)
        if img.mode in ("RGBA", "LA", "P"):  # transparent product shots: composite on white, not black
            img = img.convert("RGBA")
            bg = Image.new("RGB", img.size, (255, 255, 255))
            bg.paste(img, mask=img.split()[-1])
            img = bg
        else:
            img = img.convert("RGB")
    except Exception:
        raise HTTPException(400, "File is not a valid image")
    if min(img.size) < 32:
        raise HTTPException(400, "Image is too small")
    return img


def product_text(name: str, description: str, category: str = "", subcategory: str = "") -> str:
    """Text embedded for a product. Category/sub-category are included so generic queries ('clothes') match."""
    tags = ", ".join(x for x in (category, subcategory) if x)
    return ". ".join(x for x in (name.strip(), tags, (description or "").strip()) if x)

import shutil
import uuid
from pathlib import Path

from PIL import Image

from app.config import settings

ROOT = Path(settings.upload_dir)


def ensure_dirs() -> None:
    (ROOT / "products").mkdir(parents=True, exist_ok=True)


def save_product_image(img: Image.Image, product_id: int) -> str:
    """Store a resized JPEG (max 1024px) and return the path relative to UPLOAD_DIR."""
    rel = f"products/{product_id}/{uuid.uuid4().hex}.jpg"
    path = ROOT / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    out = img.copy()
    out.thumbnail((1024, 1024))
    out.save(path, "JPEG", quality=88, optimize=True)
    return rel


def delete_file(rel: str) -> None:
    (ROOT / rel).unlink(missing_ok=True)


def delete_product_dir(product_id: int) -> None:
    shutil.rmtree(ROOT / "products" / str(product_id), ignore_errors=True)


def url_for(rel: str) -> str:
    return f"/media/{rel}"

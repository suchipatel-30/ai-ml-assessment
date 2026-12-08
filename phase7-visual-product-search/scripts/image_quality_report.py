"""Find blurry product images (low high-frequency detail) so you can see how many catalogue images are weak.

    python -m scripts.image_quality_report [--uploads ./data/uploads] [--worst 15]

Sharpness = variance of the Laplacian on a 224x224 grayscale copy (the size SigLIP actually sees), so scores are comparable.
Higher = sharper. Upscaled low-resolution images score clearly lower than real photos.
"""
import argparse
from pathlib import Path

import numpy as np
from PIL import Image


def sharpness(path: Path) -> float:
    g = np.asarray(Image.open(path).convert("L").resize((224, 224), Image.BILINEAR), dtype=np.float32)
    lap = -4 * g[1:-1, 1:-1] + g[:-2, 1:-1] + g[2:, 1:-1] + g[1:-1, :-2] + g[1:-1, 2:]
    return float(lap.var())


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--uploads", default="./data/uploads")
    ap.add_argument("--worst", type=int, default=15)
    a = ap.parse_args()
    files = sorted(Path(a.uploads, "products").rglob("*.jpg"))
    if not files:
        raise SystemExit("No images found. Check --uploads.")
    scores = np.array([sharpness(f) for f in files])
    q = np.percentile(scores, [10, 25, 50, 75])
    print(f"{len(files)} images. Sharpness percentiles  p10={q[0]:.0f}  p25={q[1]:.0f}  median={q[2]:.0f}  p75={q[3]:.0f}")
    cut = 0.35 * q[2]
    blurry = int((scores < cut).sum())
    print(f"Likely blurry (< 35% of the median sharpness): {blurry} images ({100 * blurry / len(files):.0f}%)\n")
    print(f"Blurriest {a.worst} (open these files to judge for yourself):")
    for i in np.argsort(scores)[: a.worst]:
        print(f"  {scores[i]:7.1f}  product id {files[i].parent.name}  {files[i]}")


if __name__ == "__main__":
    main()

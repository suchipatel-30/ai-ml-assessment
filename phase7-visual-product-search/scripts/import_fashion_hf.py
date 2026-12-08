"""Add ~300 well-categorised fashion & accessory products (clothes, footwear, watches, bags, WALLETS, jewellery,
sunglasses, perfumes, beauty ...) from the public Hugging Face dataset `ashraq/fashion-product-images-small`.

Needs (once):   pip install datasets
Run (server up): python -m scripts.import_fashion_hf --per-run 300

Notes
* The dataset has no prices or descriptions. Descriptions are built from its attributes (type, gender, colour, usage, season);
  prices are DEMO prices generated per category (deterministic). Use --no-price to leave prices empty.
* Re-runnable: products whose name already exists in the category are skipped. Images are upscaled a little for nicer display.
"""
import argparse
import hashlib
import io
import sys

import httpx

from scripts.taxonomy import canonical

# our category -> (target count, demo price range USD)
QUOTAS = {
    "Clothing": (70, (15, 90)), "Footwear": (50, (25, 140)), "Watches": (25, (40, 300)), "Handbags & Bags": (30, (30, 180)),
    "Wallets": (25, (12, 70)), "Jewellery": (25, (15, 250)), "Sunglasses": (15, (20, 130)), "Fragrances": (25, (18, 120)),
    "Beauty": (15, (6, 45)), "Skin Care": (10, (8, 60)), "Fashion Accessories": (25, (8, 50)), "Innerwear & Loungewear": (10, (6, 35)),
}
SUB_TO_CAT = {
    "Topwear": "Clothing", "Bottomwear": "Clothing", "Dress": "Clothing", "Saree": "Clothing", "Apparel Set": "Clothing",
    "Shoes": "Footwear", "Sandal": "Footwear", "Flip Flops": "Footwear",
    "Watches": "Watches", "Bags": "Handbags & Bags", "Wallets": "Wallets", "Jewellery": "Jewellery",
    "Fragrance": "Fragrances", "Perfumes": "Fragrances",
    "Lips": "Beauty", "Nails": "Beauty", "Makeup": "Beauty", "Eyes": "Beauty", "Skin Care": "Skin Care", "Skin": "Skin Care",
    "Belts": "Fashion Accessories", "Scarves": "Fashion Accessories", "Ties": "Fashion Accessories", "Headwear": "Fashion Accessories",
    "Mufflers": "Fashion Accessories", "Stoles": "Fashion Accessories", "Gloves": "Fashion Accessories", "Cufflinks": "Fashion Accessories",
    "Socks": "Innerwear & Loungewear", "Innerwear": "Innerwear & Loungewear", "Loungewear and Nightwear": "Innerwear & Loungewear",
}


def map_row(row: dict) -> tuple[str, str] | None:
    """(our category, our sub-category) or None to skip."""
    sub, art = (row.get("subCategory") or "").strip(), (row.get("articleType") or "").strip()
    if sub == "Eyewear":
        return ("Sunglasses", "Sunglasses") if art == "Sunglasses" else None
    cat = SUB_TO_CAT.get(sub)
    if not cat or not art:
        return None
    return cat, art if cat in ("Clothing", "Fashion Accessories", "Innerwear & Loungewear", "Beauty", "Skin Care", "Jewellery", "Handbags & Bags") else (sub if cat == "Footwear" else art)


def describe(row: dict) -> str:
    gender, colour, usage = row.get("gender"), row.get("baseColour"), row.get("usage")
    season, year = row.get("season"), row.get("year")
    bits = [f"{row.get('articleType', '')} for {gender}" if gender else str(row.get("articleType", ""))]
    if colour: bits.append(f"Colour: {colour}")
    if usage: bits.append(f"Style: {usage}")
    if season: bits.append(f"Season: {season}{' ' + str(int(float(year))) if year else ''}")
    return ". ".join(b for b in bits if b) + "."


def demo_price(name: str, lo: int, hi: int) -> float:
    h = int(hashlib.sha1(name.encode()).hexdigest()[:8], 16)
    return round(lo + (h % 1000) / 1000 * (hi - lo), 2) // 1 + 0.99


def jpeg_bytes(img) -> bytes:
    img = img.convert("RGB")
    if max(img.size) < 400:
        k = 400 / max(img.size)
        img = img.resize((round(img.width * k), round(img.height * k)))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=90)
    return buf.getvalue()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://localhost:8000")
    ap.add_argument("--email", default="admin@example.com")
    ap.add_argument("--password", default="Admin@12345")
    ap.add_argument("--per-run", type=int, default=300, help="stop after adding this many products")
    ap.add_argument("--scan", type=int, default=20000, help="max dataset rows to look at")
    ap.add_argument("--no-price", action="store_true")
    a = ap.parse_args()
    try:
        from datasets import load_dataset
    except ImportError:
        sys.exit("Run first:  pip install datasets")

    with httpx.Client(base_url=a.base, timeout=300) as api:
        r = api.post("/api/auth/login", data={"username": a.email, "password": a.password})
        if r.status_code != 200:
            sys.exit(f"Login failed: {r.text}")
        api.headers["Authorization"] = "Bearer " + r.json()["access_token"]
        cats = {c["name"]: c for c in api.get("/api/categories").json()}
        existing = {(p["name"].lower(), p["category_name"]) for p in api.get("/api/admin/products").json()}
        have = {}
        for p in api.get("/api/admin/products").json():
            have[p["category_name"]] = have.get(p["category_name"], 0) + 1

        print("Streaming dataset (first run downloads metadata only)...")
        ds = load_dataset("ashraq/fashion-product-images-small", split="train", streaming=True).shuffle(seed=7, buffer_size=5000)
        added = {c: 0 for c in QUOTAS}
        total = scanned = 0
        for row in ds:
            scanned += 1
            if scanned > a.scan or total >= a.per_run or all(added[c] >= QUOTAS[c][0] for c in QUOTAS):
                break
            m = map_row(row)
            if not m or added[m[0]] >= QUOTAS[m[0]][0]:
                continue
            cat_name, sub_name = m
            quota_cat = cat_name
            cat_name, sub_name = canonical(cat_name, sub_name) or (cat_name, sub_name)
            name = (row.get("productDisplayName") or "").strip()[:200]
            if not name or (name.lower(), cat_name) in existing:
                continue
            cat = cats.get(cat_name) or api.post("/api/admin/categories", json={"name": cat_name}).json()
            cats[cat_name] = cat
            sub = next((s for s in cat["subcategories"] if s["name"] == sub_name), None)
            if not sub:
                sub = api.post("/api/admin/subcategories", json={"category_id": cat["id"], "name": sub_name}).json()
                cat["subcategories"].append(sub)
            data = {"name": name, "description": describe(row), "category_id": str(cat["id"]), "subcategory_id": str(sub["id"])}
            if not a.no_price:
                data["price"] = str(demo_price(name, *QUOTAS[quota_cat][1]))
            try:
                files = [("images", (f"{row.get('id', total)}.jpg", jpeg_bytes(row["image"]), "image/jpeg"))]
            except Exception as e:
                print(f"  ! image problem for {name}: {e}")
                continue
            resp = api.post("/api/admin/products", data=data, files=files)
            if resp.status_code == 201:
                added[quota_cat] += 1; total += 1; existing.add((name.lower(), cat_name))
                print(f"  + [{total}] {cat_name} / {sub_name} / {name}")
            else:
                print(f"  ! {name}: {resp.status_code} {resp.text[:120]}")
        print("\nAdded per category:", {k: v for k, v in added.items() if v})
        print(f"Done. {total} products added (scanned {scanned} rows).")


if __name__ == "__main__":
    main()

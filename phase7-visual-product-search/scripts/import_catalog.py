"""Import electronics (mobiles, laptops, watches) into the running app through the admin API.

The server does the SigLIP 2 embedding, so start the app first (uvicorn app.main:app).

  # public demo data from dummyjson.com (smartphones, laptops, men's/women's watches)
  python -m scripts.import_catalog --source dummyjson

  # your own data (CSV columns: name, description, price, category, subcategory, images)
  # 'images' = up to 4 URLs or local file paths separated by | (a JSON list of URLs also works)
  python -m scripts.import_catalog --source csv --file products.csv

Options: --base http://localhost:8000  --email admin@example.com  --password 'Admin@12345'
Safe to re-run: products that already exist (same name + category) are skipped.
"""
import argparse
import csv
import json
import mimetypes
import sys
import time
from pathlib import Path

import httpx

from scripts.taxonomy import canonical

# Friendly names for known DummyJSON categories: slug -> (our category, subcategory or None = brand).
# Any slug NOT listed here is still imported, under its prettified slug.
DUMMYJSON_MAP = {
    # electronics
    "smartphones": ("Mobiles", None),
    "laptops": ("Laptops", None),
    "tablets": ("Tablets", None),
    "mobile-accessories": ("Mobile Accessories", None),
    "mens-watches": ("Watches", "Men's Watches"),
    "womens-watches": ("Watches", "Women's Watches"),
    # fashion & accessories
    "womens-jewellery": ("Jewellery", None),
    "womens-bags": ("Handbags", None),
    "mens-shirts": ("Clothing", "Men's Shirts"),
    "tops": ("Clothing", "Women's Tops"),
    "womens-dresses": ("Clothing", "Women's Dresses"),
    "mens-shoes": ("Footwear", "Men's Shoes"),
    "womens-shoes": ("Footwear", "Women's Shoes"),
    "sunglasses": ("Sunglasses", None),
    # lifestyle
    "beauty": ("Beauty", None),
    "skin-care": ("Skin Care", None),
    "fragrances": ("Fragrances", None),
    "sports-accessories": ("Sports Accessories", None),
    "home-decoration": ("Home Decor", None),
    "furniture": ("Furniture", None),
    "kitchen-accessories": ("Kitchen", None),
}


def fetch_dummyjson(client: httpx.Client) -> list[dict]:
    """Import EVERY DummyJSON product; its own category decides ours (friendly names from DUMMYJSON_MAP,
    otherwise the slug prettified, e.g. 'womens-bags' -> 'Womens Bags'). New categories are created on the fly."""
    r = client.get("https://dummyjson.com/products", params={"limit": 0})
    r.raise_for_status()
    found = r.json().get("products", [])
    print(f"  dummyjson: {len(found)} products")
    items = []
    for p in found:
        slug = (p.get("category") or "uncategorized").strip()
        cat, sub = DUMMYJSON_MAP.get(slug, (slug.replace("-", " ").title(), None))
        brand = (p.get("brand") or "").strip()
        cat, sub = canonical(cat, sub or brand or "General") or (cat, sub or brand or "General")
        desc = (p.get("description") or "").strip()
        items.append({
            "name": p["title"].strip(),
            "description": f"{brand}. {desc}" if brand and brand.lower() not in desc.lower() else desc,
            "price": p.get("price"),
            "category": cat,
            "subcategory": sub or brand or "General",
            "images": (p.get("images") or [p.get("thumbnail")])[:4],
        })
    return items


def parse_images(raw: str) -> list[str]:
    """Accepts 'url1|url2', a JSON list '["url1","url2"]' (common in Kaggle dumps), or a single URL."""
    raw = raw.strip()
    if raw.startswith("["):
        try:
            return [str(x).strip() for x in json.loads(raw) if str(x).strip()][:4]
        except ValueError:
            pass
    return [x.strip(" \"'[]") for x in raw.split("|") if x.strip(" \"'[]")][:4]


def read_csv(path: str) -> list[dict]:
    items = []
    with open(path, newline="", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            items.append({
                "name": row["name"].strip(), "description": (row.get("description") or "").strip(),
                "price": row.get("price") or None, "category": row["category"].strip(),
                "subcategory": (row.get("subcategory") or "").strip() or None,
                "images": parse_images(row.get("images") or ""),
            })
    return items


def load_image(client: httpx.Client, ref: str) -> tuple[str, bytes, str] | None:
    try:
        if ref.startswith("http"):
            r = client.get(ref, timeout=30, follow_redirects=True)
            r.raise_for_status()
            ctype = r.headers.get("content-type", "image/jpeg").split(";")[0]
            return (Path(ref.split("?")[0]).name or "image.jpg", r.content, ctype if ctype.startswith("image/") else "image/jpeg")
        p = Path(ref)
        return (p.name, p.read_bytes(), mimetypes.guess_type(p.name)[0] or "image/jpeg")
    except Exception as e:  # skip broken images, keep going
        print(f"    ! image skipped ({ref[:60]}): {e}")
        return None


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", choices=["dummyjson", "csv"], default="dummyjson")
    ap.add_argument("--file")
    ap.add_argument("--base", default="http://localhost:8000")
    ap.add_argument("--email", default="admin@example.com")
    ap.add_argument("--password", default="Admin@12345")
    a = ap.parse_args()
    if a.source == "csv" and not a.file:
        sys.exit("--file is required with --source csv")

    with httpx.Client(base_url=a.base, timeout=300) as api, httpx.Client(headers={"User-Agent": "catalog-importer/1.0"}) as web:
        r = api.post("/api/auth/login", data={"username": a.email, "password": a.password})
        if r.status_code != 200:
            sys.exit(f"Login failed: {r.text}")
        api.headers["Authorization"] = "Bearer " + r.json()["access_token"]

        print("Collecting products...")
        items = fetch_dummyjson(web) if a.source == "dummyjson" else read_csv(a.file)
        print(f"{len(items)} products to import")

        cats = {c["name"]: c for c in api.get("/api/categories").json()}
        existing = {(p["name"].lower(), p["category_name"]) for p in api.get("/api/admin/products").json()}
        added = skipped = failed = 0

        for it in items:
            if (it["name"].lower(), it["category"]) in existing:
                skipped += 1
                continue
            cat = cats.get(it["category"])
            if not cat:
                cat = api.post("/api/admin/categories", json={"name": it["category"]}).json()
                cats[cat["name"]] = cat
            sub = next((s for s in cat["subcategories"] if s["name"] == it["subcategory"]), None) if it["subcategory"] else None
            if it["subcategory"] and not sub:
                sub = api.post("/api/admin/subcategories", json={"category_id": cat["id"], "name": it["subcategory"]}).json()
                cat["subcategories"].append(sub)

            files = [("images", img) for img in (load_image(web, ref) for ref in it["images"]) if img]
            if not files:
                print(f"  - {it['name']}: no usable images, skipped")
                failed += 1
                continue
            data = {"name": it["name"][:200], "description": it["description"], "category_id": str(cat["id"])}
            if sub:
                data["subcategory_id"] = str(sub["id"])
            if it["price"] not in (None, ""):
                data["price"] = str(it["price"])
            t = time.time()
            r = api.post("/api/admin/products", data=data, files=files)
            if r.status_code == 201:
                added += 1
                print(f"  + {it['category']} / {it['name']}  ({len(files)} img, {time.time() - t:.1f}s)")
            else:
                failed += 1
                print(f"  ! {it['name']}: {r.status_code} {r.text[:150]}")

        print(f"\nDone. added={added} skipped={skipped} failed={failed}")


if __name__ == "__main__":
    main()

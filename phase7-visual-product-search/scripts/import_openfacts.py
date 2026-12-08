"""Add GROCERIES and HOME items (electronics, appliances, lighting, decor) from the open Open Food Facts /
Open Products Facts databases (open data, community photos).

  python -m scripts.import_openfacts --site food --dry-run      # preview what would be imported (no upload)
  python -m scripts.import_openfacts --site food                # groceries  -> Groceries / <Snacks, Beverages, ...>
  python -m scripts.import_openfacts --site products            # home items -> Home Electronics / Home Decor

Notes: the APIs allow ~10 search requests per minute, so the script waits between searches. Products need a front photo
and a readable name. These databases have no prices -> DEMO prices are generated (--no-price to skip).
Product data (c) Open Food Facts contributors (ODbL); photos CC-BY-SA - keep attribution if you publish.
"""
import argparse
import hashlib
import re
import sys
import time

import httpx

from scripts.taxonomy import canonical

UA = {"User-Agent": "LookbookPOC/1.0 (learning project)"}
# (category, sub-category, search term, demo price range USD)
FOOD = [
    ("Groceries", "Snacks", "potato chips", (1, 6)), ("Groceries", "Snacks", "biscuits", (1, 5)), ("Groceries", "Snacks", "popcorn", (1, 5)),
    ("Groceries", "Beverages", "orange juice", (1, 6)), ("Groceries", "Beverages", "cola", (1, 4)), ("Groceries", "Beverages", "green tea", (2, 9)),
    ("Groceries", "Beverages", "coffee", (3, 14)), ("Groceries", "Dairy", "yogurt", (1, 5)), ("Groceries", "Dairy", "cheese", (2, 10)),
    ("Groceries", "Breakfast", "breakfast cereal", (2, 8)), ("Groceries", "Breakfast", "oats", (2, 7)), ("Groceries", "Breakfast", "honey", (3, 12)),
    ("Groceries", "Sweets", "chocolate", (1, 7)), ("Groceries", "Sweets", "candy", (1, 5)), ("Groceries", "Pantry", "pasta", (1, 5)),
    ("Groceries", "Pantry", "olive oil", (5, 20)), ("Groceries", "Pantry", "instant noodles", (1, 4)), ("Groceries", "Pantry", "tomato sauce", (1, 6)),
    ("Groceries", "Pantry", "peanut butter", (2, 8)), ("Groceries", "Pantry", "basmati rice", (3, 15)),
]
HOME = [
    ("Home Electronics", "Audio", "headphones", (15, 200)), ("Home Electronics", "Audio", "bluetooth speaker", (15, 180)),
    ("Home Electronics", "TV & Video", "television", (150, 900)), ("Home Electronics", "Cameras", "camera", (60, 700)),
    ("Home Electronics", "Kitchen Appliances", "microwave", (60, 300)), ("Home Electronics", "Kitchen Appliances", "electric kettle", (15, 70)),
    ("Home Electronics", "Kitchen Appliances", "toaster", (15, 80)), ("Home Electronics", "Kitchen Appliances", "blender", (20, 150)),
    ("Home Electronics", "Home Appliances", "vacuum cleaner", (60, 450)), ("Home Electronics", "Home Appliances", "hair dryer", (15, 90)),
    ("Home Electronics", "Home Appliances", "fan", (20, 120)), ("Home Electronics", "Lighting", "led lamp", (8, 60)),
    ("Home Decor", "Lighting", "table lamp", (10, 70)), ("Home Decor", "Decor", "vase", (8, 60)), ("Home Decor", "Decor", "candle", (4, 30)),
    ("Home Decor", "Decor", "wall clock", (10, 60)), ("Home Decor", "Decor", "mirror", (12, 90)), ("Home Decor", "Decor", "cushion", (6, 35)),
]
FIELDS = "code,product_name,brands,quantity,categories,image_front_url"


def clean_name(p: dict) -> str | None:
    name = re.sub(r"\s+", " ", (p.get("product_name") or "")).strip()
    brand = (p.get("brands") or "").split(",")[0].strip()
    if len(name) < 3 or not p.get("image_front_url"):
        return None
    if sum(c.isascii() for c in name) / len(name) < 0.9:   # skip names in other scripts
        return None
    full = name if brand and brand.lower() in name.lower() else (f"{brand} {name}".strip() if brand else name)
    return full[:200]


def describe(p: dict, term: str) -> str:
    cats = ", ".join(c.strip() for c in (p.get("categories") or "").split(",")[:3] if c.strip())
    bits = [p.get("product_name", "").strip(), f"Brand: {p['brands'].split(',')[0].strip()}" if p.get("brands") else "",
            f"Size: {p['quantity']}" if p.get("quantity") else "", cats and f"Type: {cats}", f"Related to: {term}"]
    return ". ".join(b for b in bits if b)[:600]


def demo_price(name: str, lo: float, hi: float) -> float:
    h = int(hashlib.sha1(name.encode()).hexdigest()[:8], 16)
    return round(lo + (h % 1000) / 1000 * (hi - lo)) + 0.99


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--site", choices=["food", "products"], required=True)
    ap.add_argument("--per-term", type=int, default=6)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--no-price", action="store_true")
    ap.add_argument("--base", default="http://localhost:8000")
    ap.add_argument("--email", default="admin@example.com")
    ap.add_argument("--password", default="Admin@12345")
    a = ap.parse_args()
    host = "world.openfoodfacts.org" if a.site == "food" else "world.openproductsfacts.org"
    plan = FOOD if a.site == "food" else HOME

    api = None
    if not a.dry_run:
        api = httpx.Client(base_url=a.base, timeout=300)
        r = api.post("/api/auth/login", data={"username": a.email, "password": a.password})
        if r.status_code != 200:
            sys.exit(f"Login failed: {r.text}")
        api.headers["Authorization"] = "Bearer " + r.json()["access_token"]
        cats = {c["name"]: c for c in api.get("/api/categories").json()}
        existing = {(p["name"].lower(), p["category_name"]) for p in api.get("/api/admin/products").json()}

    added = 0
    with httpx.Client(headers=UA, timeout=60, follow_redirects=True) as web:
        for n, (cat_name, sub_name, term, price) in enumerate(plan):
            if n:
                time.sleep(6.5)  # polite: ~10 searches / minute
            try:
                r = web.get(f"https://{host}/cgi/search.pl", params={"search_terms": term, "search_simple": 1, "action": "process", "json": 1,
                                                                     "page_size": 40, "fields": FIELDS, "sort_by": "unique_scans_n"})
                products = r.json().get("products", [])
            except Exception as e:
                print(f"  ! search '{term}' failed: {e}")
                continue
            got = 0
            for p in products:
                if got >= a.per_term:
                    break
                name = clean_name(p)
                if not name:
                    continue
                if a.dry_run:
                    print(f"  ~ {cat_name} / {sub_name} / {name}")
                    got += 1
                    continue
                if (name.lower(), cat_name) in existing:
                    continue
                try:
                    img = web.get(p["image_front_url"])
                    if img.status_code != 200 or not img.headers.get("content-type", "").startswith("image/"):
                        continue
                except Exception:
                    continue
                cat_name, sub_name = canonical(cat_name, sub_name) or (cat_name, sub_name)
                cat = cats.get(cat_name) or api.post("/api/admin/categories", json={"name": cat_name}).json()
                cats[cat_name] = cat
                sub = next((s for s in cat["subcategories"] if s["name"] == sub_name), None)
                if not sub:
                    sub = api.post("/api/admin/subcategories", json={"category_id": cat["id"], "name": sub_name}).json()
                    cat["subcategories"].append(sub)
                data = {"name": name, "description": describe(p, term), "category_id": str(cat["id"]), "subcategory_id": str(sub["id"])}
                if not a.no_price:
                    data["price"] = str(demo_price(name, *price))
                resp = api.post("/api/admin/products", data=data, files=[("images", (f"{p.get('code', 'p')}.jpg", img.content, img.headers["content-type"]))])
                if resp.status_code == 201:
                    added += 1; got += 1; existing.add((name.lower(), cat_name))
                    print(f"  + [{added}] {cat_name} / {sub_name} / {name}")
                else:
                    print(f"  ! {name}: {resp.status_code} {resp.text[:100]}")
            print(f"  '{term}': {got} usable")
    print("Dry run finished." if a.dry_run else f"Done. {added} products added.")


if __name__ == "__main__":
    main()

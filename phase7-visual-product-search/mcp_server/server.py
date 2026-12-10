"""MCP server for the Lookbook visual product search API (Claude Desktop, stdio).

Every tool that returns products ALSO returns the real catalogue photos
(fetched from the Lookbook app's /media), so images never come from the web.

Env vars (set in claude_desktop_config.json):
  LOOKBOOK_URL       default http://localhost:8000
  LOOKBOOK_EMAIL     account used to log in (admin account unlocks get_stats)
  LOOKBOOK_PASSWORD
"""
import html
import json
import mimetypes
import os
import shutil
import subprocess
import sys
import threading
import time
import uuid
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
from pathlib import Path

import httpx
from mcp.server.fastmcp import FastMCP, Image

BASE = os.environ.get("LOOKBOOK_URL", "http://localhost:8000").rstrip("/")
EMAIL = os.environ.get("LOOKBOOK_EMAIL", "")
PASSWORD = os.environ.get("LOOKBOOK_PASSWORD", "")
MAX_IMAGES = 6          # photos attached per tool call (keeps results small and fast)

mcp = FastMCP(
    "lookbook",
    instructions=(
        "This is the user's private product catalogue. For any product request use ONLY these tools. "
        "Never use web search, web images or generic product cards for catalogue products. "
        "Every product tool already returns the real catalogue photos inline, so just present them "
        "with the product names and prices; do not look for other images. In your final answer, include the "
        "markdown image lines the tool gives you (![name](url)) for each product you mention, so the photos "
        "appear in the reply itself."
    ),
)
_client = httpx.Client(base_url=BASE, timeout=120)
_token = {"value": None, "at": 0.0}


def _login() -> str:
    if not EMAIL or not PASSWORD:
        raise RuntimeError("Set LOOKBOOK_EMAIL and LOOKBOOK_PASSWORD in the MCP server config.")
    r = _client.post("/api/auth/login", data={"username": EMAIL, "password": PASSWORD})
    if r.status_code != 200:
        raise RuntimeError(f"Login failed ({r.status_code}): {r.text}")
    _token.update(value=r.json()["access_token"], at=time.time())
    return _token["value"]


def _request(method: str, path: str, **kw):
    """Authenticated request; re-logs in once if the token is missing/expired."""
    for attempt in (0, 1):
        tok = _token["value"] or _login()
        try:
            r = _client.request(method, path, headers={"Authorization": f"Bearer {tok}"}, **kw)
        except httpx.ConnectError:
            raise RuntimeError(f"Cannot reach the Lookbook API at {BASE}. Is it running (uvicorn app.main:app)?")
        if r.status_code == 401 and attempt == 0:
            _token["value"] = None
            continue
        if r.status_code >= 400:
            try:
                detail = r.json().get("detail", r.text)
            except Exception:
                detail = r.text
            raise RuntimeError(f"API error {r.status_code}: {detail}")
        return r.json() if r.content else None


AUTO_GALLERY = os.environ.get("LOOKBOOK_AUTO_GALLERY", "1") != "0"   # set to 0 to stop auto-opening the browser

# ---- local gallery page: shows the real catalogue photos in your browser ----------------------
_pages: dict[str, str] = {}
_gallery = {"port": None}


class _GalleryHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        key = self.path.split("?")[0][3:] if self.path.startswith("/g/") else ""
        body = _pages.get(key)
        if body is None:
            self.send_response(404)
            self.end_headers()
            return
        data = body.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):  # never write to stdout/stderr (stdout carries the MCP protocol)
        pass


def _gallery_port() -> int:
    if _gallery["port"] is None:
        srv = ThreadingHTTPServer(("127.0.0.1", 0), _GalleryHandler)
        _gallery["port"] = srv.server_address[1]
        threading.Thread(target=srv.serve_forever, daemon=True).start()
    return _gallery["port"]


def _render_gallery(title: str, products: list[dict]) -> str:
    cards = []
    for p in products:
        imgs = "".join(f'<img src="{html.escape(_abs(i["url"]))}" alt="">' for i in (p.get("images") or [])[:3])
        price = f'<span class="price">{html.escape(str(p["price"]))}</span>' if p.get("price") is not None else ""
        cat = html.escape(" / ".join(x for x in (p.get("category_name"), p.get("subcategory_name")) if x))
        cards.append(f'<div class="card"><div class="imgs">{imgs}</div><h3>{html.escape(p["name"])}</h3>'
                     f'<div class="meta">#{p["id"]} {price}</div><div class="cat">{cat}</div></div>')
    return ("<!doctype html><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'>"
            f"<title>{html.escape(title)}</title><style>"
            ":root{color-scheme:light dark}body{font-family:system-ui,sans-serif;margin:24px;background:Canvas;color:CanvasText}"
            "h1{font-size:20px}.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(260px,1fr));gap:16px}"
            ".card{border:1px solid #8884;border-radius:12px;padding:12px}.imgs{display:flex;gap:6px;overflow-x:auto}"
            ".imgs img{height:200px;border-radius:8px;object-fit:cover;background:#fff}h3{margin:10px 0 4px;font-size:15px}"
            ".meta{font-size:13px;opacity:.8}.price{font-weight:600;margin-left:8px}.cat{font-size:12px;opacity:.6}"
            f"</style><h1>{html.escape(title)} - from your Lookbook catalogue</h1><div class=grid>{''.join(cards)}</div>")


def _open_url(url: str) -> None:
    try:
        if sys.platform.startswith("linux") and shutil.which("xdg-open"):
            subprocess.Popen(["xdg-open", url], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, start_new_session=True)
        else:
            webbrowser.open(url)
    except Exception:
        pass


def _publish_gallery(title: str, products: list[dict], open_browser: bool = True) -> str | None:
    """Create a gallery page for these products; returns its URL (and opens it in the browser)."""
    products = [p for p in products if p.get("images")][:24]
    if not products:
        return None
    key = uuid.uuid4().hex[:10]
    _pages[key] = _render_gallery(title, products)
    while len(_pages) > 30:
        _pages.pop(next(iter(_pages)))
    url = f"http://127.0.0.1:{_gallery_port()}/g/{key}"
    if open_browser and AUTO_GALLERY:
        _open_url(url)
    return url


def _abs(url: str) -> str:
    return BASE + url if url.startswith("/") else url


def _product(p: dict) -> dict:
    """Trim a ProductOut to what's useful and make image URLs absolute."""
    out = {k: p.get(k) for k in ("id", "name", "description", "price", "category_name", "subcategory_name", "score", "tier")}
    out["images"] = [_abs(i["url"]) for i in p.get("images", [])]
    return {k: v for k, v in out.items() if v is not None}


def _fetch_image(raw_url: str):
    """Download one catalogue photo and shrink it. Returns an Image or None."""
    try:
        r = _client.get(raw_url)  # /media is public
        if r.status_code != 200:
            return None
        data = r.content
        try:
            from PIL import Image as PILImage
            im = PILImage.open(BytesIO(data)).convert("RGB")
            im.thumbnail((512, 512))
            buf = BytesIO()
            im.save(buf, "JPEG", quality=80)
            data = buf.getvalue()
        except Exception:
            pass
        return Image(data=data, format="jpeg")
    except Exception:
        return None


def _with_images(payload: dict, raw_products: list[dict], show_images: bool = True, title: str = "Lookbook results") -> list:
    """JSON text first, then 'label' + photo for each product (first MAX_IMAGES products that have one)."""
    out: list = [json.dumps(payload, ensure_ascii=False, indent=1, default=str)]
    if not show_images:
        return out
    gallery_url = _publish_gallery(title, raw_products)
    if gallery_url:
        out.append(f"Photo gallery of these products (real catalogue images, opened in the user's browser): {gallery_url}")
    shown = 0
    md: list[str] = []
    for p in raw_products:
        if shown >= MAX_IMAGES:
            break
        imgs = p.get("images") or []
        if not imgs:
            continue
        img = _fetch_image(imgs[0]["url"])
        if img is None:
            continue
        price = f" - {p['price']}" if p.get("price") is not None else ""
        out.append(f"[{p['id']}] {p['name']}{price}")
        out.append(img)
        md.append(f"![{p['name']}]({_abs(imgs[0]['url'])})")
        shown += 1
    if md:
        out.append("Put these image lines in your final answer, next to the matching product names:\n" + "\n".join(md))
    return out


def _search_payload(d: dict) -> dict:
    return {"count": d["count"], "message": d.get("message"),
            "results": [_product(p) for p in d["results"]],
            "related": [_product(p) for p in d.get("related", [])]}


@mcp.tool()
def search_products_text(query: str, category_id: int | None = None, subcategory_id: int | None = None,
                         min_price: float | None = None, max_price: float | None = None,
                         show_images: bool = True) -> list:
    """Search the product catalogue with a text description (e.g. 'red running shoes').
    Returns matches plus their real catalogue photos."""
    params = {"q": query, "category_id": category_id, "subcategory_id": subcategory_id,
              "min_price": min_price, "max_price": max_price}
    d = _request("GET", "/api/search/text", params={k: v for k, v in params.items() if v is not None})
    return _with_images(_search_payload(d), d["results"], show_images, f'Results for "{query}"')


@mcp.tool()
def search_products_by_image(image_path: str, category_id: int | None = None,
                             min_price: float | None = None, max_price: float | None = None,
                             show_images: bool = True) -> list:
    """Visual search: find products that look like a local image file (absolute path on this computer).
    Returns matches plus their real catalogue photos."""
    path = Path(image_path).expanduser()
    if not path.is_file():
        raise RuntimeError(f"File not found: {path}")
    mime = mimetypes.guess_type(path.name)[0] or "image/jpeg"
    params = {"category_id": category_id, "min_price": min_price, "max_price": max_price}
    with path.open("rb") as f:
        d = _request("POST", "/api/search/image", files={"file": (path.name, f, mime)},
                     params={k: v for k, v in params.items() if v is not None})
    return _with_images(_search_payload(d), d["results"], show_images)


@mcp.tool()
def list_categories() -> list:
    """List categories and sub-categories (with ids and product counts) for use as filters."""
    return _request("GET", "/api/categories")


@mcp.tool()
def list_products(category_id: int | None = None, subcategory_id: int | None = None,
                  min_price: float | None = None, max_price: float | None = None,
                  sort: str = "new", limit: int = 24, offset: int = 0, show_images: bool = True) -> list:
    """Browse the catalogue. sort is one of: new, price_asc, price_desc. limit max 100.
    Returns products plus the real photos of the first few."""
    params = {"category_id": category_id, "subcategory_id": subcategory_id, "min_price": min_price,
              "max_price": max_price, "sort": sort, "limit": limit, "offset": offset}
    d = _request("GET", "/api/products", params={k: v for k, v in params.items() if v is not None})
    return _with_images({"total": d["total"], "items": [_product(p) for p in d["items"]]}, d["items"], show_images)


@mcp.tool()
def get_product(product_id: int, show_images: bool = True) -> list:
    """Get full details of one product, with all its real photos."""
    p = _request("GET", f"/api/products/{product_id}")
    out: list = [json.dumps(_product(p), ensure_ascii=False, indent=1, default=str)]
    if show_images:
        for i in p.get("images", [])[:3]:
            img = _fetch_image(i["url"])
            if img is not None:
                out.append(img)
    return out


@mcp.tool()
def similar_products(product_id: int, limit: int = 8, show_images: bool = True) -> list:
    """Recommendations: products similar to the given product, with their real photos."""
    items = _request("GET", f"/api/products/{product_id}/similar", params={"limit": limit})
    return _with_images({"similar": [_product(p) for p in items]}, items, show_images)


@mcp.tool()
def get_home_feed(show_images: bool = True) -> list:
    """Personalised recommendation rows and recent searches for the logged-in account, with real photos."""
    d = _request("GET", "/api/home")
    flat = [p for r in d["rows"] for p in r["products"]]
    payload = {"rows": [{"title": r["title"], "products": [_product(p) for p in r["products"]]} for r in d["rows"]],
               "recent_searches": d["recent_searches"]}
    return _with_images(payload, flat, show_images)


@mcp.tool()
def gift_advisor(messages: list[dict], show_images: bool = True) -> list:
    """Ask the gift assistant (Ollama). messages = [{"role": "user"|"assistant", "content": "..."}], oldest first.
    Needs Ollama running. Returns a reply and, when ready, product picks with reasons and real photos."""
    d = _request("POST", "/api/chat", json={"messages": messages})
    picks = d.get("picks", [])
    payload = {"stage": d["stage"], "reply": d["reply"],
               "picks": [{"product": _product(x["product"]), "reason": x["reason"]} for x in picks]}
    return _with_images(payload, [x["product"] for x in picks], show_images)


@mcp.tool()
def show_product_images(product_ids: list[int], images_per_product: int = 1) -> list:
    """Show the actual catalogue photos for specific product ids (up to 6 products)."""
    out: list = []
    for pid in product_ids[:6]:
        p = _request("GET", f"/api/products/{pid}")
        out.append(f"[{p['id']}] {p['name']} - {p.get('price')} ({p['category_name']})")
        for i in p.get("images", [])[: max(1, min(images_per_product, 3))]:
            img = _fetch_image(i["url"])
            if img is not None:
                out.append(img)
    return out


@mcp.tool()
def open_gallery(product_ids: list[int]) -> str:
    """Open a browser page showing the real catalogue photos for specific product ids (up to 24)."""
    prods = [_request("GET", f"/api/products/{pid}") for pid in product_ids[:24]]
    url = _publish_gallery("Selected products", prods, open_browser=True)
    return f"Gallery opened in the browser: {url}" if url else "None of those products have images."


@mcp.tool()
def get_stats() -> dict:
    """Catalogue statistics (categories, products, images, users). Requires the admin account."""
    return _request("GET", "/api/admin/stats")


if __name__ == "__main__":
    print(f"lookbook MCP server -> {BASE}", file=sys.stderr)
    mcp.run()
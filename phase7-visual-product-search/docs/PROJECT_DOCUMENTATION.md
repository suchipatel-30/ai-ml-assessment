# Lookbook — Project Documentation

## 1. Purpose
Lookbook lets shoppers find products by **typing, describing or uploading a photo**, shows **personalised recommendations** that adapt to what they open and search, and includes an **AI gift advisor**. Admins manage the catalogue in a built-in CMS. Everything (database, models, chatbot) runs locally; no external AI API is needed.

## 2. Architecture
```
 Browser (single-page app)            FastAPI backend                               Data & models
 ┌──────────────────────────┐        ┌───────────────────────────────────┐        ┌──────────────────────────────┐
 │ filters │ products │ chat │ ─────► │ routers: auth, catalog, search,   │ ─────► │ PostgreSQL 16 + pgvector     │
 │ search bar (text / photo) │  JSON  │          chat, admin              │        │  HNSW cosine indexes         │
 └──────────────────────────┘        │ services: embedding, semantic,    │        ├──────────────────────────────┤
                                     │  search, calibration, ranking,    │ ─────► │ SigLIP 2  (image & text↔image)│
                                     │  recommendation, gift_agent, llm  │        │ MiniLM    (text meaning)      │
                                     └───────────────┬───────────────────┘        ├──────────────────────────────┤
                                                     └──────────────────────────► │ Ollama · Qwen (gift advisor)  │
                                                      product images on disk      └──────────────────────────────┘
```
| Layer | Responsibility |
|---|---|
| `frontend/` | Plain HTML/JS/CSS (no build). Three columns: **filters · products · gift chat**. Served by FastAPI at `/`. |
| `app/routers/` | HTTP API: input validation, authentication, response shaping. |
| `app/services/` | All logic: embeddings, search, calibration, ranking maths, recommender, gift pipeline. |
| PostgreSQL + pgvector | Relational data and vector similarity search (HNSW, cosine). |
| SigLIP 2 (`google/siglip2-base-patch16-224`) | Image vectors and a shared text↔image space (768-d). |
| MiniLM (`all-MiniLM-L6-v2`) | Text-meaning vectors (384-d) for name + category + description. |
| Ollama + Qwen (`qwen2.5:3b` default) | Understands gift requests and explains picks. |

## 3. Data model
| Table | Purpose / key columns |
|---|---|
| `users` | email, password hash (bcrypt), `role` (`admin`/`user`), `onboarding_completed` |
| `categories`, `subcategories` | Two-level catalogue tree |
| `products` | name, description, price, category/sub-category, `is_active`; vectors `text_embedding` (SigLIP text, 768), `cover_embedding` (mean of its image vectors, 768), `semantic_embedding` (MiniLM, 384) |
| `product_images` | up to 4 per product; `embedding` (SigLIP image, 768) |
| `user_category_scores` | categories ticked at sign-up (used **only** for the cold-start home page) |
| `user_interactions` | behaviour log: `view` (opened a product, weight 1.0) and `search` (top hits of a search, weight 0.5) |
| `search_logs` | every search (type, query, result count) — drives "recent searches" and "Because you searched…" |

Product text that is embedded: `name. category, sub-category. description`. HNSW indexes exist on all vector columns used for search.

## 4. Core pipelines

### 4.1 Adding a product (admin)
Validate (1–4 images, ≤5 MB each, transparent PNGs are composited on white) → embed each image (SigLIP) → embed the text (SigLIP text + MiniLM) → compute the cover vector → save rows and resized JPEGs in one transaction (files are cleaned up on failure). Editing text or category re-embeds; adding/removing images refreshes the cover vector (row-locked, so the 4-image limit cannot be exceeded by concurrent uploads).

### 4.2 Relevance without fixed scores
No result count and no score cut-off is hard-coded. Two data-driven ideas are used everywhere (`ranking.py`, `calibration.py`):
1. **Noise floor.** At start-up the app measures what *meaningless* input can reach. For text it embeds ~40 random gibberish queries and records the best similarity each achieves against the catalogue; the 95th percentile becomes the floor (separately for meaning and for look). For images it measures similarity between products of the **same sub-category** and between **unrelated** products.
2. **Outlier test.** A hit must also stand out from the query's own background: its robust z-score (median/MAD over the *whole* catalogue) must be ≥ `RELEVANCE_Z_MIN` (3).

Both are re-learned automatically when the catalogue grows by about 10 %. Result: 3 results or 300 — whatever is genuinely relevant — and **"No products found"** for nonsense.

### 4.3 Text search
Signals: (a) sentence-model similarity to name+category+description, (b) SigLIP similarity between the query (phrased "this is a photo of …") and the product images, (c) keyword match (every word, with simple plural handling) in name, description, category or sub-category. A product is returned if any signal is relevant (§4.2); results are ordered by agreement between signals (Reciprocal Rank Fusion). Category/price filters are applied after relevance so statistics stay catalogue-wide. Under the results, **similar products** (from the recommender) are shown.

### 4.4 Image search
Best-image cosine against every product is checked against the calibrated floor and the outlier test. **Best match** = at least as similar as same-type products usually are; **Related** = relevant but looser, plus **look-alikes of the confirmed matches** (Rocchio query expansion: query vector + β × mean of the top matches). Products whose name/description SigLIP judges to match the photo also join the *Related* group. A photo of something unrelated returns nothing.

### 4.5 Recommendations
* **Logged:** opens (1.0) and the top 5 hits of each search (0.5).
* **Profiles:** *long-term* = time-decayed (half-life 72 h) weighted mean of image and text vectors of the last 80 interactions; *short-term* = last 10 interactions. Both are used, so the row reacts immediately and still reflects history.
* **Candidates:** nearest products by look, by meaning, and by **behaviour** (item-item co-occurrence from *other* users, normalised by popularity). Seen items are excluded.
* **Merge:** Reciprocal Rank Fusion (no weights; a signal with no data adds nothing).
* **Variety:** MMR re-ranking (`REC_MMR_LAMBDA`) removes near-duplicates using embedding distance — categories are never used to filter or boost.
* **Home rows:** *Recommended based on your activity*, *Because you viewed X*, *Because you searched Y*, *Trending now*. New users see *New in <ticked categories>* / *New arrivals*.
* **Real time:** the web app re-requests the home feed after every product open and when the tab regains focus, and only redraws if it changed.

### 4.4b Similar products
Same engine anchored on one product (look + meaning + co-viewing, MMR) — across all categories.

### 4.6 Gift advisor (`gift_agent.py`)
1. **Understand (LLM #1, JSON-constrained):** recipient, occasion, interests, budget, 3–6 concrete product queries. Asks **at most one** clarifying question; never loops.
2. **Retrieve (no LLM):** each query goes through the text-search relevance engine; lists are fused (RRF); budget filter (rupees are converted with `INR_PER_USD`).
3. **Choose (LLM #2):** picks the best 5 from the candidate list with a one-sentence reason each.
4. **Validate:** only ids from the candidate list are accepted (no invented products); gaps are filled from the ranking with at most 2 per category. If Ollama fails at step 3 the retrieval order is used.
At most `CHAT_CONCURRENCY` chats run at once; the UI calls `GET /api/chat/status` to show whether Ollama/model are ready.

### 4.7 Category tidy-up (`scripts/normalize_categories.py`)
A canonical tree (Electronics, Clothing, Footwear, Watches & Jewellery, Bags & Wallets, Fashion Accessories, Beauty & Personal Care, Groceries, Home & Living, Sports & Outdoors, Automotive) in `scripts/taxonomy.py`. Known names map by rule; unknown categories are assigned by meaning (product vectors vs category descriptions); unclear items go to *Other*. Importers write straight into this tree.

## 5. API reference (interactive docs at `/docs`)
| Method & path | Notes |
|---|---|
| `POST /api/auth/register`, `POST /api/auth/login` (form: username=email), `GET /api/auth/me` | JWT bearer token |
| `GET /api/categories` | tree with live product counts |
| `GET /api/products` | filters `category_id, subcategory_id, min_price, max_price, sort(new|price_asc|price_desc), limit, offset` → `{total, items}` |
| `GET /api/products/{id}` · `/similar?limit=` · `POST /view` | detail, similar products, log an open |
| `GET /api/home` | recommendation rows + recent searches |
| `GET/PUT /api/me/preferences` | onboarding categories |
| `GET /api/search/text?q=…` · `POST /api/search/image` (multipart `file`) | optional `category_id, subcategory_id, min_price, max_price`; returns `{count, message, results[], related[]}`; image results carry `tier` = `match`/`related` |
| `GET /api/chat/status` · `POST /api/chat` `{messages:[{role,content}]}` | gift advisor → `{stage: ask|recommend|none, reply, picks[]}` |
| `/api/admin/stats`, `/categories`, `/subcategories`, `/products`, `/products/{id}/images` | CMS (admin only) |
| `GET /api/search/debug?q=` · `GET /api/search/calibration` | admin diagnostics: raw similarities and learned thresholds |
| `GET /health` | database + model status |

## 6. Configuration reference (`.env`)
| Group | Variables |
|---|---|
| Infra | `DATABASE_URL, SECRET_KEY, ACCESS_TOKEN_MINUTES, ADMIN_EMAIL/PASSWORD/NAME, CORS_ORIGINS, UPLOAD_DIR, MAX_IMAGES_PER_PRODUCT, MAX_UPLOAD_MB` |
| Models | `EMBED_MODEL, EMBED_DIM, SEMANTIC_MODEL, SEMANTIC_DIM, DEVICE, PRELOAD_MODEL` |
| Relevance | `RELEVANCE_Z_MIN` (3.0) · `IMAGE_NEG_PERCENTILE` (95; lower ⇒ more related image results) · `IMAGE_TEXT_MIN_PROB` · `ROCCHIO_BETA` · `RELATED_LIMIT` |
| Recommender | `REC_MMR_LAMBDA` · `REC_HALF_LIFE_HOURS` · `REC_SESSION_SIZE` |
| Chat | `OLLAMA_URL, OLLAMA_MODEL, OLLAMA_TIMEOUT, CHAT_CONCURRENCY, INR_PER_USD` |
Changing `EMBED_MODEL`/dimensions requires re-creating the tables and re-importing.

## 7. User guide
**Admin:** sign in → *Categories* tab (create categories and sub-categories) → *Products* tab (name, description, price, category, 1–4 images) → edit/hide/remove. Stats are shown at the top.
**Shopper:** sign up → tick interests (first time only) → use the search bar (type, or the camera icon for a photo; ✕ or Esc clears; `/` focuses the bar) → narrow with the left filters (category, sub-category, price) → open a product for details and similar items → ask the gift advisor on the right (on small screens it opens from the 🎁 button).

## 8. Security & operations
bcrypt password hashes; JWT bearer auth with role checks (`admin` endpoints return 403 for users); image uploads are fully decoded and re-encoded (≤1024 px JPEG); all SQL via SQLAlchemy (parameterised); user text is never executed. Production checklist: strong `SECRET_KEY` and admin password, restrict `CORS_ORIGINS`, serve over HTTPS (Caddy/Nginx), back up the database and `uploads/`, rate-limit login and search at the proxy, introduce Alembic migrations once the schema evolves.

## 9. Performance & scale
Vector queries use HNSW indexes; each search scans up to `SEARCH_POOL_CAP` (1000) nearest candidates, which covers catalogues of ~1000 products fully (larger catalogues should raise the cap and rely on index search). Models load once in the background; thresholds are cached in memory and refreshed when the catalogue changes. For heavier traffic: several API replicas, object storage for images, a GPU for embeddings, and Ollama on its own machine.

## 10. Known limits
* Behaviour-based recommendations need several users; with one user they rely on look + meaning.
* Image quality matters: blurry catalogue images weaken image search (text meaning is unaffected) — see `scripts/image_quality_report.py`.
* Demo prices (imported datasets without prices) are generated and clearly not real.
* Gift advisor quality depends on the Qwen model size; `qwen2.5:7b` is noticeably better than `3b`.
* Schema is created automatically (`create_all`); there are no Alembic migrations yet.

## 11. Tests
`pytest tests` — relevance (noise floor, outliers, no result cap, gibberish rejection), ranking (RRF, MMR, calibration) and the gift logic (intent cleaning, budget, anti-hallucination). They need no database or model.

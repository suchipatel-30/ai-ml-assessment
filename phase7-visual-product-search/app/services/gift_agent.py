"""Gift advisor: conversation -> intent (LLM) -> hybrid retrieval -> pick best 5 (LLM) -> validated products."""
import logging

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.config import settings
from app.models import Category, Product
from app.services import gift_logic as gl
from app.services import llm, search as search_svc
from app.services.embedding import embedder
from app.services.semantic import semantic

log = logging.getLogger("gift")

INTENT_SYSTEM = """You are a gift advisor for an online store. Read the conversation and extract what is needed to recommend gifts.
Store categories: {cats}. Store prices are in US dollars.
Fill the JSON fields:
- ready: true if you know who the gift is for AND at least one of: their interests, the occasion, or a budget.
- question: if not ready, ONE short friendly question (otherwise empty string). Never ask more than one question.
- recipient, occasion, interests (short list), budget_min / budget_max (numbers, 0 if not given), currency (USD, INR or unknown).
- queries: 3 to 6 short search phrases naming concrete products that suit this person and exist in the store categories (for example "silk scarf", "perfume", "handbag", "wrist watch").
Do not recommend products yet."""

PICK_SYSTEM = """You are a gift advisor for an online store. From the CANDIDATES choose the 5 best gifts for this request (fewer only if fewer truly fit).
Choose varied items, respect the budget, and use ONLY ids from the candidate list.
For each pick write ONE sentence explaining why it suits the recipient. Also write a short friendly message (max 2 sentences) that introduces the picks."""


def _clean_history(messages: list[dict]) -> list[dict]:
    msgs = [{"role": m["role"], "content": m["content"].strip()[:600]} for m in messages if m["role"] in ("user", "assistant") and m["content"].strip()]
    return msgs[-settings.chat_max_messages:]


def _load(db: Session, ids: list[int]) -> dict[int, Product]:
    if not ids:
        return {}
    rows = db.execute(select(Product).where(Product.id.in_(ids), Product.is_active.is_(True)).options(
        selectinload(Product.images), selectinload(Product.category), selectinload(Product.subcategory))).scalars()
    return {p.id: p for p in rows}


def _retrieve(db: Session, intent: dict) -> tuple[list[int], dict[int, Product]]:
    profile = " ".join(x for x in ("gift for", intent["recipient"], intent["occasion"], ", ".join(intent["interests"])) if x)
    queries = list(dict.fromkeys(intent["queries"] + [profile]))
    v_sem = semantic.embed(queries)
    v_img = embedder.embed_texts([settings.text_template.format(q) for q in queries])
    lists: list[list[int]] = [[pid for pid, _ in search_svc.relevant_for_text(db, q, v_sem[i], v_img[i])] for i, q in enumerate(queries)]
    fused = [pid for pid, _ in gl.fuse_rankings(lists)][:60]
    prods = _load(db, fused)
    ordered = [pid for pid in fused if pid in prods and gl.within_budget(prods[pid].price, intent["budget_min"], intent["budget_max"])]
    ordered = ordered[:settings.gift_candidates]
    return ordered, prods


def run(db: Session, raw_messages: list[dict]) -> dict:
    messages = _clean_history(raw_messages)
    if not messages or messages[-1]["role"] != "user":
        return {"stage": "ask", "reply": "Tell me who the gift is for and what they like.", "picks": []}
    user_turns = sum(1 for m in messages if m["role"] == "user")
    last_user = messages[-1]["content"]
    cats = ", ".join(db.execute(select(Category.name).order_by(Category.name)).scalars())

    # 1) understand the request
    try:
        raw = llm.chat_json([{"role": "system", "content": INTENT_SYSTEM.format(cats=cats)}, *messages], gl.INTENT_SCHEMA, num_predict=300)
    except llm.OllamaError as e:
        log.warning("intent step failed: %s", e)
        raw = {"ready": True, "queries": [], "interests": [], "currency": "unknown"} if "Cannot reach" not in str(e) and "not found" not in str(e) else None
        if raw is None:
            raise
    intent = gl.normalize_intent(raw, user_turns, last_user, settings.inr_per_usd)
    if not intent["ready"]:
        return {"stage": "ask", "reply": intent["question"], "picks": []}

    # 2) retrieve candidates (no LLM): semantic + visual + keyword search, fused, budget-filtered
    ordered, prods = _retrieve(db, intent)
    if not ordered:
        hint = " Try a higher budget or tell me more about what they like." if (intent["budget_max"] or intent["budget_min"]) else " Tell me more about what they like and I will look again."
        return {"stage": "none", "reply": "I could not find anything in the store that fits that." + hint, "picks": []}

    # 3) LLM chooses the best 5 and explains why
    lines = "\n".join(f"{pid} | {prods[pid].name} | {prods[pid].category.name} | "
                      f"{'$%.2f' % float(prods[pid].price) if prods[pid].price is not None else 'n/a'} | {(prods[pid].description or '')[:110]}"
                      for pid in ordered)
    budget = " to ".join(f"${v:.0f}" for v in (intent["budget_min"], intent["budget_max"]) if v) or "not given"
    request = (f"Recipient: {intent['recipient'] or 'unknown'}; occasion: {intent['occasion'] or 'unknown'}; interests: {', '.join(intent['interests']) or 'unknown'}; "
               f"budget: {budget}.\nConversation:\n" + "\n".join(f"{m['role']}: {m['content']}" for m in messages) + f"\n\nCANDIDATES (id | name | category | price | description):\n{lines}")
    message, picks = "", []
    try:
        out = llm.chat_json([{"role": "system", "content": PICK_SYSTEM}, {"role": "user", "content": request}], gl.PICKS_SCHEMA, num_predict=500)
        picks = gl.validate_picks(out, set(ordered))
        message = str(out.get("message") or "").strip()[:400] if isinstance(out, dict) else ""
    except llm.OllamaError as e:
        log.warning("pick step failed, using retrieval order: %s", e)
    picks = gl.fill_picks(picks, ordered, {pid: prods[pid].category_id for pid in ordered})
    if not message:
        message = "Here are my top gift ideas based on what you told me."
    from app.schemas import product_out
    return {"stage": "recommend", "reply": message,
            "picks": [{"product": product_out(prods[pid]), "reason": reason or f"A well-reviewed pick from our {prods[pid].category.name} range."} for pid, reason in picks]}

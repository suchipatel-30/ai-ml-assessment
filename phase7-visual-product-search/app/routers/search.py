from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.deps import get_current_user, require_admin
from app.models import SearchLog, User
from app.schemas import SearchOut, product_out
from app.services import calibration, recommendation, search as svc
from app.services.embedding import decode_image, embedder

router = APIRouter(prefix="/api/search", tags=["search"])

NO_RESULTS = "No products found"


def _finish(db: Session, user: User, kind: str, query: str | None, hits, tiers: dict | None = None) -> SearchOut:
    tiers = tiers or {}
    db.add(SearchLog(user_id=user.id, kind=kind, query_text=(query or None), result_count=len(hits),
                     top_category_id=hits[0][0].category_id if hits else None))
    db.commit()
    related = []
    if hits:  # behaviour signal: the best hits of this search feed the recommender
        recommendation.record(db, user, [p.id for p, _ in hits[:5]], "search")
        related = recommendation.similar_to(db, hits[0][0], settings.related_limit, exclude={p.id for p, _ in hits})
    return SearchOut(type=kind, query=query, count=len(hits), message=None if hits else NO_RESULTS,
                     results=[product_out(p, s, tiers.get(p.id)) for p, s in hits], related=[product_out(p) for p in related])


def _filters(category_id, subcategory_id, min_price, max_price):
    return dict(category_id=category_id, subcategory_id=subcategory_id, min_price=min_price, max_price=max_price)


@router.get("/text", response_model=SearchOut)
def text_search(q: str = Query(..., min_length=2, max_length=300), category_id: int | None = None, subcategory_id: int | None = None,
                min_price: float | None = Query(None, ge=0), max_price: float | None = Query(None, ge=0),
                db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    q = q.strip()
    hits = svc.apply_filters(svc.search_by_text(db, q), **_filters(category_id, subcategory_id, min_price, max_price))
    return _finish(db, user, "text", q, hits)


@router.post("/image", response_model=SearchOut)
def image_search(file: UploadFile = File(...), category_id: int | None = None, subcategory_id: int | None = None,
                 min_price: float | None = Query(None, ge=0), max_price: float | None = Query(None, ge=0),
                 db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    if file.content_type and not file.content_type.startswith("image/"):
        raise HTTPException(400, "Please upload an image file")
    vec = embedder.embed_images([decode_image(file.file.read())])[0]
    found, tiers = svc.search_by_image(db, vec)
    hits = svc.apply_filters(found, **_filters(category_id, subcategory_id, min_price, max_price))
    return _finish(db, user, "image", None, hits, tiers)


# ---- admin diagnostics ------------------------------------------------------
@router.get("/debug", dependencies=[Depends(require_admin)])
def debug(q: str = Query(..., min_length=2), db: Session = Depends(get_db)):
    """Raw similarities and the learned noise floors behind a text query."""
    return svc.debug_text_search(db, q.strip())


@router.get("/calibration", dependencies=[Depends(require_admin)])
def show_calibration(refresh: bool = False, db: Session = Depends(get_db)):
    """The relevance thresholds learned from your catalogue (image + text)."""
    return {"image": calibration.get(db, force=refresh).__dict__, "text": calibration.text_floors(db, force=refresh).__dict__}

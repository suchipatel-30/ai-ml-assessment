"""Catalogue browsing (with filters), similar products, behaviour logging, onboarding preferences, home feed."""
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.database import get_db
from app.deps import get_current_user
from app.models import Category, Product, SearchLog, User, UserCategoryScore
from app.schemas import (CategoryOut, HomeOut, HomeRow, PreferencesIn, ProductOut, ProductPage, SubCategoryOut, product_out)
from app.services import recommendation

router = APIRouter(prefix="/api", tags=["catalog"])

_LOAD = (selectinload(Product.images), selectinload(Product.category), selectinload(Product.subcategory))


@router.get("/categories", response_model=list[CategoryOut])
def categories(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    """Categories with sub-categories and live product counts (drives the sidebar filter)."""
    cat_cnt = dict(db.execute(select(Product.category_id, func.count()).where(Product.is_active.is_(True)).group_by(Product.category_id)).all())
    sub_cnt = dict(db.execute(select(Product.subcategory_id, func.count()).where(Product.is_active.is_(True), Product.subcategory_id.is_not(None))
                              .group_by(Product.subcategory_id)).all())
    cats = db.execute(select(Category).options(selectinload(Category.subcategories)).order_by(Category.name)).scalars().all()
    return [CategoryOut(id=c.id, name=c.name, description=c.description, product_count=cat_cnt.get(c.id, 0),
                        subcategories=[SubCategoryOut(id=s.id, name=s.name, category_id=c.id, product_count=sub_cnt.get(s.id, 0))
                                       for s in c.subcategories]) for c in cats]


@router.get("/products", response_model=ProductPage)
def products(category_id: int | None = None, subcategory_id: int | None = None,
             min_price: float | None = Query(None, ge=0), max_price: float | None = Query(None, ge=0),
             sort: Literal["new", "price_asc", "price_desc"] = "new",
             limit: int = Query(24, ge=1, le=100), offset: int = Query(0, ge=0),
             db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    cond = [Product.is_active.is_(True)]
    if category_id:
        cond.append(Product.category_id == category_id)
    if subcategory_id:
        cond.append(Product.subcategory_id == subcategory_id)
    if min_price is not None:
        cond.append(Product.price >= min_price)
    if max_price is not None:
        cond.append(Product.price <= max_price)
    order = {"new": (Product.id.desc(),), "price_asc": (Product.price.asc().nulls_last(), Product.id), "price_desc": (Product.price.desc().nulls_last(), Product.id)}[sort]
    total = db.scalar(select(func.count()).select_from(Product).where(*cond))
    rows = db.execute(select(Product).where(*cond).options(*_LOAD).order_by(*order).limit(limit).offset(offset)).scalars().all()
    return ProductPage(total=total or 0, items=[product_out(p) for p in rows])


@router.get("/products/{product_id}", response_model=ProductOut)
def product_detail(product_id: int, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    p = db.execute(select(Product).where(Product.id == product_id, Product.is_active.is_(True)).options(*_LOAD)).scalar_one_or_none()
    if not p:
        raise HTTPException(404, "Product not found")
    return product_out(p)


@router.get("/products/{product_id}/similar", response_model=list[ProductOut])
def similar(product_id: int, limit: int = Query(8, ge=1, le=24), db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    p = db.get(Product, product_id)
    if not p or not p.is_active:
        raise HTTPException(404, "Product not found")
    return [product_out(x) for x in recommendation.similar_to(db, p, limit)]


@router.post("/products/{product_id}/view", status_code=204)
def view_product(product_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    if not db.get(Product, product_id):
        raise HTTPException(404, "Product not found")
    recommendation.record(db, user, [product_id], "view")


# ---- onboarding preferences (used only as cold start) & home feed ----------------------
@router.get("/me/preferences", response_model=list[int])
def get_preferences(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return list(db.execute(select(UserCategoryScore.category_id).where(
        UserCategoryScore.user_id == user.id, UserCategoryScore.selected.is_(True))).scalars())


@router.put("/me/preferences", response_model=list[int])
def put_preferences(body: PreferencesIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    recommendation.set_preferences(db, user, body.category_ids)
    return get_preferences(db, user)


@router.get("/home", response_model=HomeOut)
def home(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    rows = recommendation.home_feed(db, user)
    recent = db.execute(select(SearchLog.query_text).where(SearchLog.user_id == user.id, SearchLog.kind == "text", SearchLog.query_text.is_not(None))
                        .order_by(SearchLog.id.desc()).limit(20)).scalars().all()
    seen: list[str] = []
    for q in recent:
        if q not in seen:
            seen.append(q)
    return HomeOut(rows=[HomeRow(key=r["key"], title=r["title"], products=[product_out(p) for p in r["products"]]) for r in rows],
                   recent_searches=seen[:5])

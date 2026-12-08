"""Admin CMS: categories, sub-categories, products (max 4 images each, SigLIP 2 embeddings on write)."""
from decimal import Decimal

import numpy as np
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.config import settings
from app.database import get_db
from app.deps import require_admin
from app.models import Category, Product, ProductImage, SubCategory, User
from app.schemas import (CategoryIn, CategoryOut, ProductOut, SubCategoryIn, SubCategoryOut, product_out)
from app.services import storage
from app.services.embedding import decode_image, embedder, product_text
from app.services.semantic import semantic

router = APIRouter(prefix="/api/admin", tags=["admin"], dependencies=[Depends(require_admin)])

_LOAD = (selectinload(Product.images), selectinload(Product.category), selectinload(Product.subcategory))


def _get_product(db: Session, pid: int, lock: bool = False) -> Product:
    stmt = select(Product).where(Product.id == pid).options(*_LOAD)
    if lock:
        stmt = stmt.with_for_update(of=Product)
    p = db.execute(stmt).scalar_one_or_none()
    if not p:
        raise HTTPException(404, "Product not found")
    return p


def _check_category(db: Session, category_id: int, subcategory_id: int | None) -> None:
    if not db.get(Category, category_id):
        raise HTTPException(404, "Category not found")
    if subcategory_id:
        sub = db.get(SubCategory, subcategory_id)
        if not sub or sub.category_id != category_id:
            raise HTTPException(400, "Sub-category does not belong to the selected category")


def _cover(embeddings: list[np.ndarray]) -> np.ndarray | None:
    if not embeddings:
        return None
    m = np.mean(np.stack(embeddings), axis=0)
    return (m / max(np.linalg.norm(m), 1e-12)).astype(np.float32)


def _refresh_cover(p: Product) -> None:
    p.cover_embedding = _cover([np.asarray(i.embedding) for i in p.images])


def _read_images(files: list[UploadFile]):
    return [decode_image(f.file.read()) for f in files if f.filename]


# ---- stats ----------------------------------------------------------------
@router.get("/stats")
def stats(db: Session = Depends(get_db)):
    return {
        "categories": db.scalar(select(func.count(Category.id))),
        "subcategories": db.scalar(select(func.count(SubCategory.id))),
        "products": db.scalar(select(func.count(Product.id))),
        "images": db.scalar(select(func.count(ProductImage.id))),
        "users": db.scalar(select(func.count(User.id)).where(User.role == "user")),
    }


# ---- categories -----------------------------------------------------------
@router.post("/categories", response_model=CategoryOut, status_code=201)
def create_category(body: CategoryIn, db: Session = Depends(get_db)):
    c = Category(name=body.name.strip(), description=body.description)
    db.add(c)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Category name already exists")
    db.refresh(c, ["subcategories"])
    return c


@router.put("/categories/{cid}", response_model=CategoryOut)
def update_category(cid: int, body: CategoryIn, db: Session = Depends(get_db)):
    c = db.get(Category, cid)
    if not c:
        raise HTTPException(404, "Category not found")
    c.name, c.description = body.name.strip(), body.description
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Category name already exists")
    db.refresh(c, ["subcategories"])
    return c


@router.delete("/categories/{cid}", status_code=204)
def delete_category(cid: int, db: Session = Depends(get_db)):
    c = db.get(Category, cid)
    if not c:
        raise HTTPException(404, "Category not found")
    if db.scalar(select(func.count(Product.id)).where(Product.category_id == cid)):
        raise HTTPException(409, "Category still has products. Remove or move them first.")
    db.delete(c)
    db.commit()


# ---- sub-categories -------------------------------------------------------
@router.post("/subcategories", response_model=SubCategoryOut, status_code=201)
def create_subcategory(body: SubCategoryIn, db: Session = Depends(get_db)):
    if not db.get(Category, body.category_id):
        raise HTTPException(404, "Category not found")
    s = SubCategory(category_id=body.category_id, name=body.name.strip())
    db.add(s)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Sub-category already exists in this category")
    return s


@router.delete("/subcategories/{sid}", status_code=204)
def delete_subcategory(sid: int, db: Session = Depends(get_db)):
    s = db.get(SubCategory, sid)
    if not s:
        raise HTTPException(404, "Sub-category not found")
    db.delete(s)  # products keep existing; their subcategory_id is set to NULL
    db.commit()


# ---- products -------------------------------------------------------------
@router.get("/products", response_model=list[ProductOut])
def list_products(category_id: int | None = None, db: Session = Depends(get_db)):
    stmt = select(Product).options(*_LOAD).order_by(Product.id.desc())
    if category_id:
        stmt = stmt.where(Product.category_id == category_id)
    return [product_out(p) for p in db.execute(stmt).scalars()]


@router.post("/products", response_model=ProductOut, status_code=201)
def create_product(
    name: str = Form(..., min_length=1, max_length=200), description: str = Form(""),
    category_id: int = Form(...), subcategory_id: int | None = Form(None), price: Decimal | None = Form(None),
    images: list[UploadFile] = File(...), db: Session = Depends(get_db),
):
    _check_category(db, category_id, subcategory_id)
    pil = _read_images(images)
    if not 1 <= len(pil) <= settings.max_images_per_product:
        raise HTTPException(400, f"A product needs 1 to {settings.max_images_per_product} images")

    # embed first (slow, no DB transaction held open)
    img_vecs = embedder.embed_images(pil)
    cat = db.get(Category, category_id)
    sub = db.get(SubCategory, subcategory_id) if subcategory_id else None
    ptxt = product_text(name, description, cat.name, sub.name if sub else "")
    txt_vec = embedder.embed_texts([ptxt])[0]
    sem_vec = semantic.embed([ptxt])[0]

    p = Product(name=name.strip(), description=description.strip(), price=price, category_id=category_id,
                subcategory_id=subcategory_id, text_embedding=txt_vec, semantic_embedding=sem_vec, cover_embedding=_cover(list(img_vecs)))
    db.add(p)
    db.flush()
    saved: list[str] = []
    try:
        for pos, (img, vec) in enumerate(zip(pil, img_vecs)):
            rel = storage.save_product_image(img, p.id)
            saved.append(rel)
            db.add(ProductImage(product_id=p.id, file_path=rel, position=pos, embedding=vec))
        db.commit()
    except Exception:
        db.rollback()
        storage.delete_product_dir(p.id)
        raise
    return product_out(_get_product(db, p.id))


@router.put("/products/{pid}", response_model=ProductOut)
def update_product(
    pid: int, name: str | None = Form(None), description: str | None = Form(None),
    category_id: int | None = Form(None), subcategory_id: int | None = Form(None),
    price: Decimal | None = Form(None), is_active: bool | None = Form(None), db: Session = Depends(get_db),
):
    p = _get_product(db, pid, lock=True)
    new_cat = category_id or p.category_id
    new_sub = subcategory_id if subcategory_id is not None else (p.subcategory_id if new_cat == p.category_id else None)
    _check_category(db, new_cat, new_sub)
    changed_text = False
    if name is not None and name.strip() != p.name:
        p.name, changed_text = name.strip(), True
    if description is not None and description.strip() != p.description:
        p.description, changed_text = description.strip(), True
    if new_cat != p.category_id or new_sub != p.subcategory_id:
        changed_text = True
    p.category_id, p.subcategory_id = new_cat, new_sub
    if changed_text:
        cat = db.get(Category, new_cat)
        sub = db.get(SubCategory, new_sub) if new_sub else None
        ptxt = product_text(p.name, p.description, cat.name, sub.name if sub else "")
        p.text_embedding = embedder.embed_texts([ptxt])[0]
        p.semantic_embedding = semantic.embed([ptxt])[0]
    if price is not None:
        p.price = price
    if is_active is not None:
        p.is_active = is_active
    db.commit()
    return product_out(_get_product(db, pid))


@router.post("/products/{pid}/images", response_model=ProductOut)
def add_image(pid: int, image: UploadFile = File(...), db: Session = Depends(get_db)):
    img = decode_image(image.file.read())
    vec = embedder.embed_images([img])[0]
    p = _get_product(db, pid, lock=True)  # row lock prevents exceeding the limit under concurrent uploads
    if len(p.images) >= settings.max_images_per_product:
        raise HTTPException(400, f"Maximum {settings.max_images_per_product} images per product")
    rel = storage.save_product_image(img, p.id)
    p.images.append(ProductImage(file_path=rel, position=max((i.position for i in p.images), default=-1) + 1, embedding=vec))
    db.flush()
    _refresh_cover(p)
    db.commit()
    return product_out(_get_product(db, pid))


@router.delete("/products/{pid}/images/{image_id}", response_model=ProductOut)
def delete_image(pid: int, image_id: int, db: Session = Depends(get_db)):
    p = _get_product(db, pid, lock=True)
    img = next((i for i in p.images if i.id == image_id), None)
    if not img:
        raise HTTPException(404, "Image not found")
    if len(p.images) <= 1:
        raise HTTPException(400, "A product must keep at least one image")
    rel = img.file_path
    p.images.remove(img)
    db.flush()
    _refresh_cover(p)
    db.commit()
    storage.delete_file(rel)
    return product_out(_get_product(db, pid))


@router.delete("/products/{pid}", status_code=204)
def delete_product(pid: int, db: Session = Depends(get_db)):
    p = db.get(Product, pid)
    if not p:
        raise HTTPException(404, "Product not found")
    db.delete(p)  # images, views cascade in DB; embeddings vanish with the rows
    db.commit()
    storage.delete_product_dir(pid)

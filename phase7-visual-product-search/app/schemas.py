from decimal import Decimal

from pydantic import BaseModel, EmailStr, Field

from app.models import Product
from app.services.storage import url_for


class RegisterIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=72)
    full_name: str = Field(min_length=1, max_length=120)


class UserOut(BaseModel):
    id: int
    email: str
    full_name: str
    role: str
    onboarding_completed: bool

    model_config = {"from_attributes": True}


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class SubCategoryOut(BaseModel):
    id: int
    name: str
    category_id: int
    product_count: int = 0

    model_config = {"from_attributes": True}


class CategoryOut(BaseModel):
    id: int
    name: str
    description: str | None = None
    product_count: int = 0
    subcategories: list[SubCategoryOut] = []

    model_config = {"from_attributes": True}


class CategoryIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    description: str | None = None


class SubCategoryIn(BaseModel):
    category_id: int
    name: str = Field(min_length=1, max_length=100)


class ImageOut(BaseModel):
    id: int
    url: str


class ProductOut(BaseModel):
    id: int
    name: str
    description: str
    price: Decimal | None = None
    category_id: int
    category_name: str
    subcategory_id: int | None = None
    subcategory_name: str | None = None
    is_active: bool
    images: list[ImageOut]
    thumbnail: str | None = None
    score: float | None = None
    tier: str | None = None   # image search: 'match' | 'related'


def product_out(p: Product, score: float | None = None, tier: str | None = None) -> ProductOut:
    imgs = [ImageOut(id=i.id, url=url_for(i.file_path)) for i in p.images]
    return ProductOut(
        id=p.id, name=p.name, description=p.description, price=p.price,
        category_id=p.category_id, category_name=p.category.name,
        subcategory_id=p.subcategory_id, subcategory_name=p.subcategory.name if p.subcategory else None,
        is_active=p.is_active, images=imgs, thumbnail=imgs[0].url if imgs else None,
        score=round(score, 4) if score is not None else None, tier=tier)


class SearchOut(BaseModel):
    type: str
    query: str | None = None
    count: int
    message: str | None = None
    results: list[ProductOut]
    related: list[ProductOut] = []


class PreferencesIn(BaseModel):
    category_ids: list[int] = []


class ProductPage(BaseModel):
    total: int
    items: list[ProductOut]


class HomeRow(BaseModel):
    key: str
    title: str
    products: list[ProductOut]


class HomeOut(BaseModel):
    rows: list[HomeRow]
    recent_searches: list[str]


class ChatMessage(BaseModel):
    role: str = Field(pattern="^(user|assistant)$")
    content: str = Field(min_length=1, max_length=600)


class ChatIn(BaseModel):
    messages: list[ChatMessage] = Field(min_length=1, max_length=30)


class GiftPick(BaseModel):
    product: ProductOut
    reason: str


class ChatOut(BaseModel):
    stage: str            # ask | recommend | none
    reply: str
    picks: list[GiftPick] = []

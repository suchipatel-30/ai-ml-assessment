"""One clean, canonical category tree. Importers call canonical() so new data lands in the right place,
and normalize_categories.py uses it (plus semantic matching) to tidy data that is already in the database."""
import re

CANONICAL = {   # top-level category -> description used for semantic matching of unknown items
    "Electronics": "phones laptops tablets headphones speakers televisions cameras electronic devices home appliances",
    "Clothing": "clothes shirts tshirts jeans dresses tops trousers jackets sarees innerwear nightwear",
    "Footwear": "shoes sandals sneakers boots flip flops heels",
    "Watches & Jewellery": "wrist watches rings earrings necklaces bracelets jewellery",
    "Bags & Wallets": "handbags backpacks purses wallets luggage clutch",
    "Fashion Accessories": "sunglasses belts scarves ties caps hats gloves cufflinks",
    "Beauty & Personal Care": "makeup skin care perfume fragrance lipstick cosmetics grooming",
    "Groceries": "food drinks snacks beverages dairy fruit vegetables pantry sweets breakfast",
    "Home & Living": "home decor furniture kitchenware lamps cushions household candles vases",
    "Sports & Outdoors": "sports equipment fitness outdoor gear balls",
    "Automotive": "cars motorcycles vehicles bikes auto accessories",
}
OTHER = ("Other", "General")

# normalised current category name -> (canonical category, canonical sub-category or None = keep the current one)
CAT_RULES = {
    "electronics": ("Electronics", None), "home electronics": ("Electronics", None),
    "mobiles": ("Electronics", "Mobiles"), "mobile": ("Electronics", "Mobiles"), "smartphones": ("Electronics", "Mobiles"),
    "laptops": ("Electronics", "Laptops"), "laptop": ("Electronics", "Laptops"), "tablets": ("Electronics", "Tablets"),
    "mobile accessories": ("Electronics", "Mobile Accessories"),
    "watches": ("Watches & Jewellery", "Watches"), "jewellery": ("Watches & Jewellery", "Jewellery"), "jewelry": ("Watches & Jewellery", "Jewellery"),
    "clothing": ("Clothing", None), "clothes": ("Clothing", None), "innerwear loungewear": ("Clothing", "Innerwear & Loungewear"),
    "footwear": ("Footwear", None), "shoes": ("Footwear", None),
    "handbags": ("Bags & Wallets", "Handbags"), "handbags bags": ("Bags & Wallets", "Handbags"), "bags": ("Bags & Wallets", "Handbags"),
    "wallets": ("Bags & Wallets", "Wallets"),
    "sunglasses": ("Fashion Accessories", "Sunglasses"), "fashion accessories": ("Fashion Accessories", None), "accessories": ("Fashion Accessories", None),
    "beauty": ("Beauty & Personal Care", "Makeup"), "skin care": ("Beauty & Personal Care", "Skin Care"),
    "fragrances": ("Beauty & Personal Care", "Fragrances"), "fragrance": ("Beauty & Personal Care", "Fragrances"),
    "groceries": ("Groceries", None),
    "home decor": ("Home & Living", "Decor"), "home decoration": ("Home & Living", "Decor"), "furniture": ("Home & Living", "Furniture"),
    "kitchen": ("Home & Living", "Kitchen"), "kitchen accessories": ("Home & Living", "Kitchen"),
    "sports accessories": ("Sports & Outdoors", "Sports Accessories"), "sports": ("Sports & Outdoors", "Sports Accessories"),
    "vehicle": ("Automotive", "Cars"), "motorcycle": ("Automotive", "Motorcycles"),
}
SUB_ALIASES = {"mobile": "Mobiles", "mobiles": "Mobiles", "laptop": "Laptops", "tablet": "Tablets"}


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (s or "").lower()).strip()


def canonical(cat: str, sub: str | None = None) -> tuple[str, str] | None:
    """(canonical category, sub-category) or None when the category is unknown (-> semantic matching)."""
    rule = CAT_RULES.get(_norm(cat))
    if not rule:
        return None
    c, forced = rule
    s = forced or SUB_ALIASES.get(_norm(sub or ""), (sub or "").strip()) or "General"
    return c, s

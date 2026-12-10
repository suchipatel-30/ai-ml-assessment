"""Quick queries: common questions answered with a pre-written, already-safe SQL template.

A match skips the slowest step of the pipeline (the LLM writing SQL), so the result appears in
milliseconds. The SQL still goes through the same validator and transaction executor as AI-written SQL.
Patterns use full-match on the whole (normalised) question, so a question with extra conditions
(e.g. "customers from Surat who ordered phones") does NOT match and goes to the AI instead.
"""
import re
from dataclasses import dataclass
from typing import Callable

STATUS = {
    "pending": "Pending", "processing": "Processing", "shipped": "Shipped",
    "complete": "Complete", "completed": "Complete",
    "canceled": "Canceled", "cancelled": "Canceled",
}
_ST = "|".join(STATUS)
SHOW = r"(?:(?:show|list|give|tell|get|display|find)(?: me)?\s+)?(?:(?:all|the)\s+)?"
TAIL = r"(?:\s+(?:are there|do we have|we have|have we got|in total|in the store|in the database|right now|currently|now|today|exist))*"

NAME_JOIN = "JOIN oc_product_description pd ON pd.product_id = p.product_id"


def normalize(question: str) -> str:
    q = question.lower().replace("\u2019", "'")
    q = re.sub(r"[^a-z0-9#' ]+", " ", q)
    q = re.sub(r"\s+", " ", q).strip()
    q = re.sub(r"^(?:(?:please|hey|hi|hello|ok|okay|can you|could you|would you|kindly|"
               r"i want to know|i want to see|i would like to see|i'd like to see)\s+)+", "", q)
    q = re.sub(r"(?:\s+(?:please|thanks|thank you))+$", "", q)
    return q


@dataclass(frozen=True)
class QuickMatch:
    name: str
    label: str
    sql: str


def _count(table: str, noun: str, where: str = "") -> str:
    return f"SELECT COUNT(*) AS {noun} FROM {table}{where}"


def _status_sql(prefix: str) -> Callable:
    def build(m):
        status = STATUS[m.group("s")]
        return prefix.replace("{status}", status)
    return build


def _recent(m):
    n = int(m.group("n") or 10)
    n = max(1, min(n, 50))
    return ("SELECT order_id, firstname || ' ' || lastname AS customer, total, order_status, payment_method, date_added "
            f"FROM oc_order ORDER BY date_added DESC LIMIT {n}")


def _order_items(m):
    oid = int(m.group("id"))
    return ("SELECT o.order_id, o.order_status, op.name AS product, op.quantity, op.price, op.total "
            "FROM oc_order o JOIN oc_order_product op ON op.order_id = o.order_id "
            f"WHERE o.order_id = {oid} ORDER BY op.order_product_id")


# (name, [patterns], sql-string or callable(match)->sql)
_TEMPLATES: list[tuple[str, list[str], str | Callable]] = [
    ("active_customers_count",
     [r"how many (?:active|enabled) customers", r"(?:the )?(?:total )?(?:number|count) of (?:active|enabled) customers",
      r"active customers? count"],
     _count("oc_customer", "active_customers", " WHERE status = TRUE")),
    ("customers_count",
     [r"how many (?:registered |total )?customers", r"(?:the )?(?:total )?(?:number|count) of (?:registered )?customers",
      r"(?:total )?customers? count", r"total customers"],
     _count("oc_customer", "total_customers")),
    ("products_count",
     [r"how many (?:total )?products", r"(?:the )?(?:total )?(?:number|count) of products",
      r"(?:total )?products? count", r"total products"],
     _count("oc_product", "total_products")),
    ("orders_count_status",
     [rf"how many (?P<s>{_ST}) orders", rf"(?:the )?(?:number|count) of (?P<s>{_ST}) orders",
      rf"how many orders (?:are|were|is) (?P<s>{_ST})"],
     _status_sql("SELECT COUNT(*) AS {status}_orders FROM oc_order WHERE order_status = '{status}'")),
    ("orders_count",
     [r"how many (?:total )?orders", r"(?:the )?(?:total )?(?:number|count) of orders",
      r"(?:total )?orders? count", r"total orders"],
     _count("oc_order", "total_orders")),
    ("orders_by_status_list",
     [rf"{SHOW}(?P<s>{_ST}) orders", rf"which orders (?:are|were) (?P<s>{_ST})"],
     _status_sql("SELECT order_id, firstname || ' ' || lastname AS customer, total, payment_method, date_added "
                 "FROM oc_order WHERE order_status = '{status}' ORDER BY date_added DESC")),
    ("out_of_stock",
     [rf"{SHOW}out of stock(?: products| items)?", r"(?:which|what) (?:products|items) are out of stock",
      r"products (?:that are |which are )?out of stock", r"products with (?:no|zero) stock"],
     f"SELECT pd.name, p.model, p.sku FROM oc_product p {NAME_JOIN} WHERE p.quantity = 0 ORDER BY pd.name"),
    ("low_stock",
     [rf"{SHOW}low stock(?: products| items)?", r"(?:which )?products (?:are )?(?:running )?low(?: on stock)?",
      r"products with low stock", r"products (?:that are |which are )?low on stock"],
     f"SELECT pd.name, p.quantity AS in_stock FROM oc_product p {NAME_JOIN} "
     "WHERE p.quantity BETWEEN 1 AND 10 ORDER BY p.quantity, pd.name"),
    ("revenue_by_status",
     [r"(?:show |give me )?(?:the )?(?:total )?(?:revenue|sales) (?:by|per|for each) (?:order )?status"],
     "SELECT order_status, COUNT(*) AS orders, SUM(total) AS revenue FROM oc_order "
     "GROUP BY order_status ORDER BY revenue DESC"),
    ("monthly_sales",
     [r"(?:monthly|month by month|month wise|monthly wise) (?:sales|revenue|orders)(?: trend)?",
      r"(?:sales|revenue|orders) (?:by|per|each) month"],
     "SELECT TO_CHAR(DATE_TRUNC('month', date_added), 'YYYY-MM') AS month, COUNT(*) AS orders, SUM(total) AS revenue "
     "FROM oc_order WHERE order_status <> 'Canceled' GROUP BY DATE_TRUNC('month', date_added) "
     "ORDER BY DATE_TRUNC('month', date_added)"),
    ("total_revenue",
     [r"(?:what is |what's )?(?:the |our )*total (?:revenue|sales)(?: so far)?",
      r"(?:what is |what's )?(?:the |our )*(?:revenue|sales)",
      r"how much (?:revenue|money) (?:have we|did we) (?:made|make|earned|earn)(?: so far)?"],
     "SELECT SUM(total) AS total_revenue_excluding_canceled FROM oc_order WHERE order_status <> 'Canceled'"),
    ("avg_order_value",
     [r"(?:what is |what's )?(?:the )?(?:average|avg|mean) order (?:value|total|amount)"],
     "SELECT ROUND(AVG(total), 2) AS average_order_value FROM oc_order WHERE order_status <> 'Canceled'"),
    ("top_products",
     [rf"{SHOW}(?:top|best|most popular|most ordered|most sold)(?: selling| sold| ordered)? (?:products|items)",
      r"(?:which |what )?products (?:have been|are|were) (?:ordered|sold|bought) (?:the )?most(?: often)?",
      r"best sellers?", r"top sellers?"],
     "SELECT op.name AS product, SUM(op.quantity) AS units_sold, SUM(op.total) AS revenue "
     "FROM oc_order_product op JOIN oc_order o ON o.order_id = op.order_id "
     "WHERE o.order_status <> 'Canceled' GROUP BY op.name ORDER BY units_sold DESC, revenue DESC LIMIT 10"),
    ("top_customers",
     [rf"{SHOW}(?:top|best|biggest|most valuable) customers", r"customers who (?:spent|spend|ordered|bought) the most",
      r"which customers (?:have )?(?:spent|ordered|bought) the most", r"who (?:are|is) (?:our |the )*(?:top|best) customers?"],
     "SELECT c.firstname || ' ' || c.lastname AS customer, COUNT(o.order_id) AS orders, SUM(o.total) AS total_spent "
     "FROM oc_customer c JOIN oc_order o ON o.customer_id = c.customer_id WHERE o.order_status <> 'Canceled' "
     "GROUP BY c.customer_id, c.firstname, c.lastname ORDER BY total_spent DESC LIMIT 10"),
    ("recent_orders",
     [rf"{SHOW}(?:latest|recent|newest|last)(?: (?P<n>\d+))? orders"],
     _recent),
    ("order_items",
     [r"(?:what|which) (?:items|products) (?:are |were )?(?:in|on|inside) order #?(?P<id>\d{1,18})",
      rf"{SHOW}(?:items|products|details|lines) (?:of|in|for|from) order #?(?P<id>\d{{1,18}})",
      r"(?:show )?order #?(?P<id>\d{1,18})(?: items| details| products)?"],
     _order_items),
    ("categories",
     [rf"{SHOW}(?:product )?categories", r"what categories"],
     "SELECT c.name AS category, parent.name AS parent_category FROM oc_category c "
     "LEFT JOIN oc_category parent ON parent.category_id = c.parent_id ORDER BY parent.name NULLS FIRST, c.name"),
    ("products_per_category",
     [r"(?:how many products|number of products)(?: are)? (?:in|per|for) (?:each|every) category",
      r"products (?:per|by|in each) category", r"category (?:wise )?(?:product )?counts?"],
     "SELECT c.name AS category, COUNT(pc.product_id) AS products FROM oc_category c "
     "LEFT JOIN oc_product_to_category pc ON pc.category_id = c.category_id GROUP BY c.category_id, c.name "
     "ORDER BY products DESC, c.name"),
    ("top_rated_products",
     [rf"{SHOW}(?:top|best|highest)[ -]?rated products", r"which products (?:have|has) the (?:best|highest) ratings?",
      r"products with the (?:best|highest) ratings?"],
     f"SELECT pd.name AS product, ROUND(AVG(r.rating), 2) AS avg_rating, COUNT(*) AS reviews "
     f"FROM oc_review r JOIN oc_product p ON p.product_id = r.product_id {NAME_JOIN} "
     "GROUP BY pd.name ORDER BY avg_rating DESC, reviews DESC"),
    ("coupons",
     [rf"{SHOW}(?:active |valid |available )?(?:coupons|discount codes|promo codes)"],
     "SELECT code, discount, discount_type, date_end, status FROM oc_coupon ORDER BY status DESC, date_end"),
    ("customers_by_city",
     [r"(?:how many customers|customers) (?:are )?(?:in|per|by|from) (?:each|every) city", r"customers (?:per|by) (?:city|location)"],
     "SELECT city, COUNT(DISTINCT customer_id) AS customers FROM oc_address GROUP BY city ORDER BY customers DESC, city"),
    ("brands",
     [rf"{SHOW}(?:brands|manufacturers)"],
     "SELECT m.name AS brand, COUNT(p.product_id) AS products FROM oc_manufacturer m "
     "LEFT JOIN oc_product p ON p.manufacturer_id = m.manufacturer_id GROUP BY m.manufacturer_id, m.name ORDER BY products DESC, m.name"),
    ("list_products",
     [rf"{SHOW}(?:products|items|product list|catalog)"],
     f"SELECT pd.name, p.model, p.price, p.quantity, p.status FROM oc_product p {NAME_JOIN} ORDER BY pd.name"),
    ("list_customers",
     [rf"{SHOW}customers"],
     "SELECT c.firstname || ' ' || c.lastname AS customer, c.email, a.city, c.status "
     "FROM oc_customer c LEFT JOIN oc_address a ON a.customer_id = c.customer_id ORDER BY c.customer_id"),
]

_COMPILED = [(name, [re.compile(p + TAIL) for p in pats], sql) for name, pats, sql in _TEMPLATES]


def match_quick_query(question: str) -> QuickMatch | None:
    q = normalize(question)
    if not q:
        return None
    for name, patterns, sql in _COMPILED:
        for pattern in patterns:
            m = pattern.fullmatch(q)
            if m:
                return QuickMatch(name=name, label=name.replace("_", " "), sql=sql(m) if callable(sql) else sql)
    return None

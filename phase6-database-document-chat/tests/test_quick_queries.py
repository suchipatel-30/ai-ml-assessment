import pytest
from src.database_chat.quick_queries import match_quick_query
from src.database_chat.sql_validator import validate_and_limit

@pytest.mark.parametrize("question,name", [
    ("How many active customers are there?", "active_customers_count"),
    ("how many customers", "customers_count"),
    ("How many orders are pending?", "orders_count_status"),
    ("Which products are out of stock?", "out_of_stock"),
    ("Show total revenue by order status", "revenue_by_status"),
    ("What is the total revenue?", "total_revenue"),
    ("Which products have been ordered most often?", "top_products"),
    ("What items are in order 1001?", "order_items"),
    ("show me the last 5 orders", "recent_orders"),
    ("Who are our top customers?", "top_customers"),
    ("Show top rated products", "top_rated_products"),
    ("show pending orders", "orders_by_status_list"),
    ("please list all products", "list_products"),
])
def test_quick_query_matches_and_is_safe(question, name):
    match = match_quick_query(question)
    assert match is not None and match.name == name
    assert validate_and_limit(match.sql, 100)          # every template must pass the safety validator

@pytest.mark.parametrize("question", [
    "How many customers are from Surat?",
    "Which customers from Ahmedabad placed orders above 2000?",
    "What is the capital of France?",
    "and only the shipped ones?",
])
def test_complex_questions_go_to_the_ai(question):
    assert match_quick_query(question) is None

def test_recent_orders_limit_is_clamped():
    assert "LIMIT 50" in match_quick_query("show the last 9999 orders").sql

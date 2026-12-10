import pytest
from src.database_chat.sql_validator import validate_and_limit, UnsafeQuery

def test_select_is_limited():
    sql = validate_and_limit("SELECT customer_id FROM oc_customer", 25)
    assert "LIMIT 25" in sql.upper()

def test_smaller_limit_is_kept():
    sql = validate_and_limit("SELECT customer_id FROM oc_customer ORDER BY customer_id LIMIT 3", 100)
    assert "LIMIT 3" in sql.upper()

def test_string_agg_numeric_values_are_cast_to_text():
    sql = validate_and_limit("SELECT STRING_AGG(o.order_id, ',') FROM oc_order o")
    assert "STRING_AGG(CAST(o.order_id AS TEXT), ',')" in sql

def test_larger_limit_is_capped():
    sql = validate_and_limit("SELECT customer_id FROM oc_customer LIMIT 5000", 100)
    assert "LIMIT 100" in sql.upper()

def test_new_tables_are_allowed():
    for table in ("oc_review", "oc_coupon", "oc_manufacturer", "oc_order_history", "oc_wishlist"):
        assert validate_and_limit(f"SELECT * FROM {table}", 10)

@pytest.mark.parametrize("sql", [
    "DROP TABLE oc_customer",
    "TRUNCATE TABLE oc_customer",
    "SELECT * FROM users",
    "SELECT * FROM oc_customer; SELECT * FROM oc_order",
    "SELECT * FROM pg_catalog.pg_tables",
])
def test_unsafe_queries_rejected(sql):
    with pytest.raises(UnsafeQuery):
        validate_and_limit(sql)

def test_supported_writes():
    assert "INSERT" in validate_and_limit("INSERT INTO oc_manufacturer (name) VALUES ('Acme') RETURNING manufacturer_id")
    assert "UPDATE" in validate_and_limit("UPDATE oc_customer SET status = false WHERE customer_id = 1")
    assert "DELETE" in validate_and_limit("DELETE FROM oc_wishlist WHERE customer_id = 1")

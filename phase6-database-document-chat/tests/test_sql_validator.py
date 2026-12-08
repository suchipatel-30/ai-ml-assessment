import pytest
from src.database_chat.sql_validator import validate_and_limit, UnsafeQuery

def test_select_is_limited():
    sql = validate_and_limit("SELECT customer_id FROM oc_customer", 25)
    assert "LIMIT 25" in sql.upper()

@pytest.mark.parametrize("sql", [
    "DELETE FROM oc_customer",
    "UPDATE oc_customer SET status = false",
    "DROP TABLE oc_customer",
    "SELECT * FROM users",
    "SELECT * FROM oc_customer; SELECT * FROM oc_order",
])
def test_unsafe_queries_rejected(sql):
    with pytest.raises(UnsafeQuery):
        validate_and_limit(sql)

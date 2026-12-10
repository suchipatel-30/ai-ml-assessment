from src.database_chat.service import DatabaseChatService, format_query_response
from src.database_chat.sql_generator import clean_sql

class _FakeSelf:
    class settings:
        max_question_chars = 500

def pre(text):
    return DatabaseChatService._precheck(_FakeSelf(), " ".join(text.split()))

def test_guards():
    assert pre("").status == "invalid"
    assert pre("???").status == "invalid"
    assert pre("hii").status == "greeting"
    assert pre("thanks!").status == "greeting"
    assert pre("help").status == "help"
    assert pre("delete all orders") is None
    assert pre("drop table oc_customer").status == "blocked"
    assert pre("x" * 600).status == "invalid"

def test_real_questions_pass_the_guards():
    for q in ("How many orders are pending?", "update me on pending orders", "what is the best selling product"):
        assert pre(q) is None

def test_clean_sql_strips_fences_and_chatter():
    assert clean_sql("```sql\nSELECT 1;\n```") == "SELECT 1"
    assert clean_sql("Here is the query: SELECT * FROM oc_order;") == "SELECT * FROM oc_order"
    assert clean_sql("NOT_RELEVANT") == "NOT_RELEVANT"

def test_query_response_uses_exact_database_values():
    assert format_query_response(["count"], [{"count": 12}], 100) == "**Result:** 12"
    answer = format_query_response(["name"], [{"name": "A"}, {"name": "B"}], 100)
    assert answer == "**name — 2 result(s):** A, B."
    answer = format_query_response(["name", "city"], [{"name": "A", "city": "Pune"}], 100)
    assert "one matching record" in answer

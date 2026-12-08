import re
import sqlglot
from sqlglot import exp
from src.database_chat.schema import ALLOWED_TABLES

class UnsafeQuery(ValueError):
    pass

FORBIDDEN = (exp.Insert, exp.Update, exp.Delete, exp.Drop, exp.Alter, exp.Create,
             exp.Command, exp.Merge, exp.Transaction, exp.Commit, exp.Rollback)

def validate_and_limit(sql: str, max_rows: int = 100) -> str:
    if not sql or len(sql) > 12000:
        raise UnsafeQuery("Query is empty or too long.")
    candidate = sql.strip().rstrip(";").strip()
    if ";" in candidate:
        raise UnsafeQuery("Only one SQL statement is permitted.")
    if re.search(r"(--|/\*|\*/)", candidate):
        raise UnsafeQuery("SQL comments are not permitted.")
    try:
        statements = sqlglot.parse(candidate, read="postgres")
    except Exception as exc:
        raise UnsafeQuery("The generated SQL could not be parsed safely.") from exc
    if len(statements) != 1 or statements[0] is None:
        raise UnsafeQuery("Only one SQL statement is permitted.")
    tree = statements[0]
    if not isinstance(tree, (exp.Select, exp.Subquery, exp.Union, exp.Intersect, exp.Except)):
        raise UnsafeQuery("Only SELECT queries are allowed.")
    for node in tree.walk():
        if isinstance(node, FORBIDDEN):
            raise UnsafeQuery("This SQL operation is not allowed.")
        if isinstance(node, exp.Into):
            raise UnsafeQuery("SELECT INTO is not allowed.")
        if isinstance(node, exp.Lock):
            raise UnsafeQuery("Row-locking clauses are not allowed.")
        if isinstance(node, exp.Table):
            name = node.name.lower()
            db = (node.db or "").lower()
            catalog = (node.catalog or "").lower()
            if name not in ALLOWED_TABLES or db not in ("", "public") or catalog:
                raise UnsafeQuery(f"Table is not allowed: {name}")
    # A root-level LIMIT is added/overwritten to guarantee a bounded result.
    tree = tree.limit(max_rows, copy=False)
    return tree.sql(dialect="postgres")

import re
import sqlglot
from sqlglot import exp
from src.database_chat.schema import ALLOWED_TABLES

class UnsafeQuery(ValueError):
    pass

FORBIDDEN = (exp.Drop, exp.Alter, exp.Create, exp.Command, exp.Merge,
             exp.Transaction, exp.Commit, exp.Rollback, exp.Copy)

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
    if not isinstance(tree, (exp.Select, exp.Subquery, exp.Union, exp.Intersect, exp.Except,
                             exp.Insert, exp.Update, exp.Delete)):
        raise UnsafeQuery("Only SELECT, INSERT, UPDATE, and DELETE statements are allowed.")
    is_read = isinstance(tree, (exp.Select, exp.Subquery, exp.Union, exp.Intersect, exp.Except))
    if not is_read:
        target = tree.this
        if isinstance(target, exp.Schema):
            target = target.this
        if not isinstance(target, exp.Table) or target.name.lower() not in ALLOWED_TABLES:
            raise UnsafeQuery("Writes must target an allowed application table.")
        if target.db or target.catalog:
            raise UnsafeQuery("Writes to non-public schemas are not allowed.")
    # PostgreSQL STRING_AGG accepts text; SQL generators often forget to cast numeric IDs.
    # Normalize the first argument before execution so a common type error does not trigger a slow LLM repair.
    for node in tree.find_all(exp.GroupConcat):
        value = node.this
        if not isinstance(value, exp.Cast):
            node.set("this", exp.Cast(this=value.copy(), to=exp.DataType.build("TEXT")))
    for node in tree.walk():
        if isinstance(node, FORBIDDEN):
            raise UnsafeQuery("This SQL operation is not allowed.")
        if is_read and isinstance(node, (exp.Insert, exp.Update, exp.Delete)):
            raise UnsafeQuery("Writes inside a read query are not allowed.")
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
    # Guarantee a bounded result. A smaller LIMIT written by the query ("top 5") is kept;
    # a missing or larger LIMIT is replaced with the application maximum.
    if not is_read:
        return tree.sql(dialect="postgres")
    existing = tree.args.get("limit")
    keep = False
    if existing is not None:
        value = existing.args.get("expression")
        if isinstance(value, exp.Literal) and not value.is_string:
            try:
                keep = 0 < int(value.name) <= max_rows
            except ValueError:
                keep = False
    if not keep:
        tree = tree.limit(max_rows, copy=False)
    return tree.sql(dialect="postgres")

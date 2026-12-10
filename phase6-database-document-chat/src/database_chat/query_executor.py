import logging
from decimal import Decimal
from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError
from sqlglot import exp, parse_one
from src.common.config import get_settings
from src.database_chat.sql_validator import validate_and_limit

class QueryExecutionError(RuntimeError):
    pass

class ReadOnlyQueryExecutor:
    def __init__(self):
        self.settings = get_settings()
        self.engine = create_engine(
            self.settings.database_url,
            pool_pre_ping=True,
            pool_size=3,
            max_overflow=2,
            connect_args={"options": f"-c statement_timeout={self.settings.sql_timeout_ms}"},
        )

    def ping(self) -> bool:
        try:
            with self.engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            return True
        except SQLAlchemyError:
            return False

    def run(self, sql: str, validated: bool = False) -> tuple[list[str], list[dict]]:
        safe_sql = sql if validated else validate_and_limit(sql, self.settings.sql_max_rows)
        statement = parse_one(safe_sql, read="postgres")
        is_write = isinstance(statement, (exp.Insert, exp.Update, exp.Delete))
        try:
            with self.engine.connect() as conn:
                with conn.begin():
                    if not is_write:
                        conn.execute(text("SET TRANSACTION READ ONLY"))
                    conn.execute(text(f"SET LOCAL statement_timeout = {int(self.settings.sql_timeout_ms)}"))
                    result = conn.execute(text(safe_sql))
                    columns = list(result.keys()) if result.returns_rows else []
                    rows = [dict(row._mapping) for row in result.fetchmany(self.settings.sql_max_rows)] if result.returns_rows else []
                    if not result.returns_rows:
                        columns, rows = ["affected_rows"], [{"affected_rows": max(0, result.rowcount)}]
                    # Money -> float (sortable/chartable); dates and other types -> text.
                    for row in rows:
                        for key, value in row.items():
                            if isinstance(value, Decimal):
                                row[key] = float(value)
                            elif value is not None and not isinstance(value, (str, int, float, bool)):
                                row[key] = str(value)
                return columns, rows
        except SQLAlchemyError as exc:
            logging.warning("PostgreSQL query failed: %s", getattr(exc, "orig", exc))
            raise QueryExecutionError(f"PostgreSQL error: {exc}") from exc

    def list_tables(self) -> list[dict]:
        """Return application tables and exact row estimates for the table browser."""
        query = text("""
            SELECT c.relname AS name, c.reltuples::bigint AS estimated_rows
            FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
            WHERE n.nspname = 'public' AND c.relkind = 'r' AND c.relname LIKE 'oc_%'
            ORDER BY c.relname
        """)
        with self.engine.connect() as conn:
            return [dict(row._mapping) for row in conn.execute(query)]

    def table_columns(self, table: str) -> list[dict]:
        from src.database_chat.schema import ALLOWED_TABLES
        if table not in ALLOWED_TABLES:
            raise ValueError("Unknown application table")
        query = text("""
            SELECT column_name, data_type, is_nullable, column_default
            FROM information_schema.columns
            WHERE table_schema = 'public' AND table_name = :table
            ORDER BY ordinal_position
        """)
        with self.engine.connect() as conn:
            return [dict(row._mapping) for row in conn.execute(query, {"table": table})]

    def table_page(self, table: str, limit: int = 100, offset: int = 0) -> tuple[list[str], list[dict]]:
        from src.database_chat.schema import ALLOWED_TABLES
        if table not in ALLOWED_TABLES:
            raise ValueError("Unknown application table")
        limit = max(1, min(int(limit), 500))
        offset = max(0, int(offset))
        query = text(f'SELECT * FROM public."{table}" LIMIT :limit OFFSET :offset')
        with self.engine.connect() as conn:
            result = conn.execute(query, {"limit": limit, "offset": offset})
            columns = list(result.keys())
            rows = [dict(row._mapping) for row in result.fetchall()]
        for row in rows:
            for key, value in row.items():
                if isinstance(value, Decimal):
                    row[key] = float(value)
                elif value is not None and not isinstance(value, (str, int, float, bool)):
                    row[key] = str(value)
        return columns, rows

from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError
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

    def run(self, sql: str) -> tuple[list[str], list[dict]]:
        safe_sql = validate_and_limit(sql, self.settings.sql_max_rows)
        try:
            with self.engine.connect() as conn:
                with conn.begin():
                    # PostgreSQL enforces this at transaction level too.
                    conn.execute(text("SET TRANSACTION READ ONLY"))
                    conn.execute(text(f"SET LOCAL statement_timeout = {int(self.settings.sql_timeout_ms)}"))
                    result = conn.execute(text(safe_sql))
                    columns = list(result.keys())
                    rows = [dict(row._mapping) for row in result.fetchmany(self.settings.sql_max_rows)]
                    # Convert Decimal/date values to strings for Streamlit JSON-like display.
                    for row in rows:
                        for key, value in row.items():
                            if value is not None and not isinstance(value, (str, int, float, bool)):
                                row[key] = str(value)
                return columns, rows
        except SQLAlchemyError as exc:
            import logging

            logging.exception("PostgreSQL query execution failed")
            raise QueryExecutionError(
                f"PostgreSQL error: {exc}"
            ) from exc

import re
from src.llm.ollama_client import OllamaClient
from src.database_chat.schema import SCHEMA_DESCRIPTION

NOT_RELEVANT = "NOT_RELEVANT"

SYSTEM = '''You write ONE PostgreSQL statement for an ecommerce database assistant.
Return ONLY the SQL (no markdown fences, no explanation).
Rules:
- Exactly one SELECT, INSERT, UPDATE, or DELETE statement. WITH ... SELECT is acceptable.
- Use only the tables and columns in the schema. Never invent columns.
- For data changes, use INSERT, UPDATE, or DELETE only. Never use DDL, COPY, CALL, DO, SELECT INTO, or multiple statements.
- Never create, alter, drop, or truncate tables, schemas, roles, or database objects.
- Use a WHERE clause for UPDATE and DELETE unless the user explicitly asks to change every row.
- Use RETURNING * for INSERT, UPDATE, and DELETE so the user can inspect affected records.
- Never query system catalogs, information_schema, or other schemas.
- Use explicit JOINs with short aliases. Product names come from oc_product_description.name.
- PostgreSQL STRING_AGG requires text input. Cast numeric IDs explicitly, e.g. STRING_AGG(o.order_id::text, ',').
- Only add LIMIT when the user asks for "top N" / "first N" / "latest N" (N must be 100 or less). Otherwise omit LIMIT.
- If the request cannot be performed from this schema (general knowledge, weather, coding help, opinions,
  chit-chat, or data this database does not store such as shipping tracking or supplier info), reply with exactly: NOT_RELEVANT

Examples:
Q: Which customers from Ahmedabad have placed an order?
SQL: SELECT DISTINCT c.firstname, c.lastname, c.email FROM oc_customer c JOIN oc_address a ON a.customer_id = c.customer_id JOIN oc_order o ON o.customer_id = c.customer_id WHERE a.city ILIKE 'Ahmedabad'
Q: Average rating per brand
SQL: SELECT m.name AS brand, ROUND(AVG(r.rating), 2) AS avg_rating FROM oc_review r JOIN oc_product p ON p.product_id = r.product_id JOIN oc_manufacturer m ON m.manufacturer_id = p.manufacturer_id GROUP BY m.name ORDER BY avg_rating DESC
Q: Orders placed in the last 7 days
SQL: SELECT order_id, firstname, lastname, total, order_status, date_added FROM oc_order WHERE date_added >= NOW() - INTERVAL '7 days' ORDER BY date_added DESC
Q: Which coupon was used the most?
SQL: SELECT cp.code, COUNT(*) AS times_used FROM oc_order o JOIN oc_coupon cp ON cp.coupon_id = o.coupon_id GROUP BY cp.code ORDER BY times_used DESC LIMIT 1
Q: What is the capital of France?
SQL: NOT_RELEVANT
'''


def clean_sql(raw: str) -> str:
    """Strip code fences / chatter the model sometimes adds around the SQL."""
    text = raw.strip()
    if text.upper().startswith(NOT_RELEVANT):
        return NOT_RELEVANT
    text = re.sub(r"```(?:sql|postgresql|postgres)?", "", text, flags=re.IGNORECASE).replace("`", "").strip()
    text = re.sub(r"^\s*sql\s*:\s*", "", text, flags=re.IGNORECASE)
    m = re.search(r"\b(with|select|insert|update|delete)\b", text, flags=re.IGNORECASE)
    if m and m.start() > 0:
        text = text[m.start():]          # drop any leading explanation
    return text.strip().rstrip(";").strip()


class SQLGenerator:
    def __init__(self):
        self.llm = OllamaClient()

    @staticmethod
    def _history_block(history: list[dict] | None) -> str:
        if not history:
            return ""
        lines = ["Previous questions in this chat (oldest first):"]
        for turn in history:
            lines.append(f"Q: {turn['question']}\nSQL: {turn['sql']}")
        lines.append(
            "If the new question refers to earlier results (them, those, that customer, 'what about ...', "
            "'and for ...'), reuse the relevant filters from the previous SQL and write one complete, standalone query.\n"
        )
        return "\n".join(lines) + "\n"

    def generate(self, question: str, history: list[dict] | None = None, correction: str | None = None) -> str:
        prompt = self._history_block(history) + f"New question: {question}"
        if correction:
            prompt += (
                f"\n\nYour previous SQL failed: {correction}\n"
                "Write a corrected query using only the exact table and column names in the schema. Return SQL only."
            )
        raw = self.llm.chat([
            {"role": "system", "content": SYSTEM + "\nDATABASE SCHEMA:\n" + SCHEMA_DESCRIPTION},
            {"role": "user", "content": prompt},
        ], temperature=0, max_tokens=1200)
        return clean_sql(raw)

from src.llm.ollama_client import OllamaClient
from src.database_chat.schema import SCHEMA_DESCRIPTION

SYSTEM = '''You generate one PostgreSQL query for a read-only ecommerce analytics assistant.
Return ONLY SQL, with no markdown fences or explanation.
Rules:
- Generate exactly one SELECT statement (WITH ... SELECT is acceptable).
- Use only tables and columns listed in the supplied schema.
- Never use INSERT, UPDATE, DELETE, MERGE, DDL, COPY, CALL, DO, or multiple statements.
- Never query system catalogs, information_schema, or other schemas.
- Do not use SELECT INTO, row locking clauses, or data-modifying CTEs.
- Do not invent columns. Use explicit joins and aliases.
- Do not include a LIMIT; the application applies a mandatory maximum row limit.
'''

class SQLGenerator:
    def __init__(self):
        self.llm = OllamaClient()

    def generate(self, question: str, correction: str | None = None) -> str:
        prompt = question
        if correction:
            prompt += (
                "\n\nYour previous SQL was rejected: " + correction
                + "\nRewrite the query using only the exact table names in the supplied schema. "
                "For a customer count, query oc_customer; customer_count is not a table. Return SQL only."
            )
        answer = self.llm.chat([
            {"role": "system", "content": SYSTEM + "\nDATABASE SCHEMA:\n" + SCHEMA_DESCRIPTION},
            {"role": "user", "content": prompt},
        ], temperature=0)
        return answer.strip().strip("`")

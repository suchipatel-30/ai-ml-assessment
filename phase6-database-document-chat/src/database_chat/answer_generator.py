from src.llm.ollama_client import OllamaClient

class DatabaseAnswerGenerator:
    def __init__(self):
        self.llm = OllamaClient()

    def summarize(self, question: str, sql: str, columns: list[str], rows: list[dict]) -> str:
        # The model receives only rows returned by the validated read-only query.
        # It must not infer values that are absent from this result set.
        sample = rows[:50]
        return self.llm.chat([
            {
                "role": "system",
                "content": (
                    "You are an ecommerce database assistant. Answer the user's question using only "
                    "the SQL result data supplied. Do not invent values or claim facts not present in "
                    "the results. If there are no rows, say no matching records were found. Keep the "
                    "answer concise and mention when the displayed result is limited."
                ),
            },
            {
                "role": "user",
                "content": (
                    f"Question: {question}\\nSQL executed: {sql}\\nColumns: {columns}\\n"
                    f"Rows returned: {len(rows)}\\nResult sample (up to 50 rows): {sample}"
                ),
            },
        ], temperature=0.1)

    def greet(self, message: str) -> str:
        return self.llm.chat([
            {
                "role": "system",
                "content": (
                    "You are a friendly ecommerce database chat assistant. Respond naturally to the user's "
                    "greeting in one brief sentence and invite them to ask about customers, products, or orders. "
                    "Do not claim to have queried the database."
                ),
            },
            {"role": "user", "content": message},
        ], temperature=0.7)

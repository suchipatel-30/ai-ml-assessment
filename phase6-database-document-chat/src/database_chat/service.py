import re

from src.database_chat.sql_generator import SQLGenerator
from src.database_chat.query_executor import ReadOnlyQueryExecutor
from src.database_chat.answer_generator import DatabaseAnswerGenerator
from src.database_chat.sql_validator import UnsafeQuery, validate_and_limit
from src.common.config import get_settings

class DatabaseChatService:
    def __init__(self):
        self.generator = SQLGenerator()
        self.executor = ReadOnlyQueryExecutor()
        self.answerer = DatabaseAnswerGenerator()
        self.settings = get_settings()

    def ask(self, question: str):
        if self.is_greeting(question):
            return "", [], [], self.answerer.greet(question)
        correction = None
        for attempt in range(2):
            sql = self.generator.generate(question, correction=correction)
            try:
                # Reject unsafe or hallucinated table names before execution, then
                # give the model one chance to correct its SQL from validator feedback.
                validate_and_limit(sql, self.settings.sql_max_rows)
                break
            except UnsafeQuery as exc:
                if attempt == 1:
                    raise UnsafeQuery(
                        "I couldn't build a valid query for that question. "
                        "Please try asking with a familiar subject, such as customers, products, or orders."
                    ) from exc
                correction = str(exc)
        columns, rows = self.executor.run(sql)
        answer = self.answerer.summarize(question, sql, columns, rows)
        return sql, columns, rows, answer

    @staticmethod
    def is_greeting(message: str) -> bool:
        normalized = " ".join(re.sub(r"[,.!?]+", " ", message.lower()).split())
        return bool(re.fullmatch(
            r"(?:h+i+|he+y+|hello+|howdy|greetings?)"
            r"(?: there| how are you(?: doing)?| how is it going| what(?:'s| is) up)?",
            normalized,
        ))

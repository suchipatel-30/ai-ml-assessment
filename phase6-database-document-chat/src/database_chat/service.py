"""Database chat pipeline.

question -> guards -> quick-query match OR (cache / LLM writes SQL) -> validate -> read/write execute
         -> read or write execution -> deterministic, data-backed response formatting.
"""
import logging
import re
import time
from dataclasses import dataclass, field
from typing import Callable

from src.common.cache import TTLCache
from src.common.config import get_settings
from src.database_chat.query_executor import QueryExecutionError, ReadOnlyQueryExecutor
from src.database_chat.quick_queries import match_quick_query, normalize
from src.database_chat.sql_generator import NOT_RELEVANT, SQLGenerator
from src.database_chat.sql_validator import UnsafeQuery, validate_and_limit
from src.llm.ollama_client import OllamaClient, OllamaError

MAX_ATTEMPTS = 2

HELP_TEXT = (
    "I can answer questions about this store's database in plain English:\n\n"
    "- **Customers** — counts, cities, who spends the most\n"
    "- **Products** — stock levels, prices, brands, categories, ratings\n"
    "- **Orders** — status, revenue, items in an order, payment methods, coupons\n\n"
    "Try: *How many orders are pending?*, *Which products are out of stock?* or "
    "*What is the average rating per brand?* — you can also ask follow-ups like *and only the shipped ones?*"
)
GREETING_TEXT = "Hi there! 👋 I'm your store data assistant. Ask me about customers, products or orders — or type **help** for ideas."
THANKS_TEXT = "You're welcome! Ask me anything else about customers, products or orders. 😊"
BYE_TEXT = "Goodbye! 👋 Come back any time you want to explore the store data."
OUT_OF_SCOPE_TEXT = (
    "That doesn't look like something I can answer from the store database. 🤔\n\n"
    "I can help with **customers, products, categories, brands, reviews, coupons and orders**. "
    "Try rephrasing, or type **help** to see examples."
)
DDL_BLOCKED_TEXT = "🔒 Schema and permission changes are not supported. I can query and change records in the approved application tables."
EMPTY_TEXT = "Please type a question about customers, products or orders. 🙂"
UNCLEAR_TEXT = "I couldn't make sense of that. Could you rephrase it as a question about customers, products or orders?"
NO_ROWS_TEXT = (
    "I ran the query successfully, but **no matching records** were found. "
    "Try loosening a filter (a different status, name or date range)."
)
QUERY_FAILED_TEXT = (
    "I wasn't able to build a reliable query for that. Please try rephrasing it, "
    "or use one of the example questions."
)
@dataclass
class ChatResult:
    status: str                      # ok | empty | greeting | help | out_of_scope | blocked | invalid | error
    message: str = ""                # ready-to-show text for non-data results
    sql: str = ""
    columns: list = field(default_factory=list)
    rows: list = field(default_factory=list)
    source: str = ""                 # "quick: <name>" | "ai" | "cached sql"
    timings: dict = field(default_factory=dict)


def _simple(text: str) -> str:
    return " ".join(re.sub(r"[^\w' ]+", " ", text.lower()).split())


_GREETING = re.compile(
    r"(?:h+i+|he+y+|hello+|howdy|yo|greetings?|good (?:morning|afternoon|evening))"
    r"(?: there| everyone| team| how are you(?: doing)?| how is it going| what(?:'s| is) up)?")
_THANKS = re.compile(r"(?:thanks?|thank you|thx|ty|cheers)(?: a lot| so much| very much)?(?: bot| assistant)?")
_BYE = re.compile(r"(?:bye+|goodbye|see you|see ya|cya|good night)(?: later| soon)?")
_HELP = re.compile(r"(?:help|help me|what can you do|what can you answer|what can i ask|what should i ask|"
                   r"how does this work|how do you work|examples?|show examples|menu)")
_DDL_REQUEST = re.compile(r"\b(?:drop|truncate|alter)\s+(?:table|schema|database|role)|"
                          r"\bcreate\s+(?:table|schema|database|role)|\b(?:grant|revoke)\b")


def format_query_response(columns: list[str], rows: list[dict], max_rows: int) -> str:
    """Describe the exact database result without asking a second model to paraphrase it."""
    if not rows:
        return NO_ROWS_TEXT
    if len(rows) == 1 and len(columns) == 1:
        value = rows[0].get(columns[0])
        return f"**Result:** {value if value is not None else '—'}"
    if len(columns) == 1:
        values = [str(row.get(columns[0], "—")) for row in rows[:10]]
        preview = ", ".join(values)
        extra = f" and {len(rows) - len(values)} more" if len(rows) > len(values) else ""
        capped = f" The result reached the {max_rows}-row display limit." if len(rows) >= max_rows else ""
        return f"**{columns[0]} — {len(rows)} result(s):** {preview}{extra}.{capped}"
    if len(rows) == 1:
        return "**Found one matching record.** Its fields are shown in the result table below."
    count = len(rows)
    noun = "record" if count == 1 else "records"
    visible = ", ".join(f"`{column}`" for column in columns[:8])
    suffix = " …" if len(columns) > 8 else ""
    capped = f" The result reached the {max_rows}-row display limit." if count >= max_rows else ""
    return f"**Found {count} matching {noun}.** The result includes {visible}{suffix}.{capped} See the table below for the returned values."


class DatabaseChatService:
    def __init__(self):
        self.settings = get_settings()
        self.generator = SQLGenerator()
        self.executor = ReadOnlyQueryExecutor()
        self.sql_cache = TTLCache(ttl_seconds=3600, maxsize=256)   # (question, context) -> SQL
        self.result_cache = TTLCache(ttl_seconds=self.settings.sql_cache_ttl_s, maxsize=128)

    # ---- helpers used by the UI -------------------------------------------------
    def warmup(self) -> None:
        """Open the DB connection and load the Ollama models in the background."""
        try:
            self.executor.ping()
        except Exception:
            logging.exception("Database warm-up failed")
        OllamaClient().warmup()

    def db_ok(self) -> bool:
        return self.executor.ping()

    @staticmethod
    def is_greeting(message: str) -> bool:
        return bool(_GREETING.fullmatch(_simple(message)))

    # ---- guards: cheap checks that need no LLM and no database -------------------
    def _precheck(self, question: str) -> ChatResult | None:
        if not question:
            return ChatResult("invalid", EMPTY_TEXT)
        if len(question) > self.settings.max_question_chars:
            return ChatResult("invalid", f"That's a bit long — please keep your question under "
                                         f"{self.settings.max_question_chars} characters.")
        if not re.search(r"[^\W\d_]{2,}|\d", question):
            return ChatResult("invalid", UNCLEAR_TEXT)
        s = _simple(question)
        if _GREETING.fullmatch(s):
            return ChatResult("greeting", GREETING_TEXT)
        if _THANKS.fullmatch(s):
            return ChatResult("greeting", THANKS_TEXT)
        if _BYE.fullmatch(s):
            return ChatResult("greeting", BYE_TEXT)
        if _HELP.fullmatch(s):
            return ChatResult("help", HELP_TEXT)
        if _DDL_REQUEST.search(s):
            return ChatResult("blocked", DDL_BLOCKED_TEXT)
        return None

    # ---- main entry point ---------------------------------------------------------
    def ask(self, question: str, history: list[dict] | None = None,
            on_step: Callable[[str], None] | None = None) -> ChatResult:
        step = on_step or (lambda text: None)
        t_start = time.perf_counter()
        question = " ".join((question or "").split())

        early = self._precheck(question)
        if early:
            return early

        step("🧭 Understanding your question")
        history = [h for h in (history or []) if h.get("sql")][-self.settings.db_history_turns:]
        timings: dict = {}

        candidate: str | None = None
        source = "ai"
        cache_key = (normalize(question), history[-1]["sql"] if history else "")

        quick = match_quick_query(question)
        if quick:
            candidate, source = quick.sql, f"quick: {quick.label}"
            step(f"⚡ Recognised a common question (**{quick.label}**) — skipped the AI SQL step")
        else:
            cached_sql = self.sql_cache.get(cache_key)
            if cached_sql:
                candidate, source = cached_sql, "cached sql"
                step("💾 Reused the SQL from an identical earlier question")

        correction: str | None = None
        safe_sql, columns, rows = "", [], []
        for attempt in range(MAX_ATTEMPTS):
            if candidate is None:
                t0 = time.perf_counter()
                try:
                    candidate = self.generator.generate(question, history, correction)
                except OllamaError:
                    logging.exception("SQL generation failed")
                    return ChatResult("error", "Qwen is unavailable, so I couldn't translate this request into SQL. Please check Ollama and try again.")
                timings["sql_generation_s"] = timings.get("sql_generation_s", 0) + time.perf_counter() - t0
                if candidate == NOT_RELEVANT:
                    return ChatResult("out_of_scope", OUT_OF_SCOPE_TEXT)
                source = "ai"
                step(f"🤖 {self.settings.ollama_chat_model} wrote the SQL ({time.perf_counter() - t0:.1f}s)"
                     + (" — retry after a fix" if attempt else ""))
            try:
                safe_sql = validate_and_limit(candidate, self.settings.sql_max_rows)
                is_write = bool(re.match(r"^(INSERT|UPDATE|DELETE)\b", safe_sql, re.I))
                step("🛡️ Checked: one allowed SQL statement; reads are row-limited" if not is_write
                     else "🛡️ Checked: one data-change statement on an allowed table")
                cached = self.result_cache.get(safe_sql) if not is_write else None
                if cached:
                    columns, rows = cached
                    timings["db_ms"] = 0
                    step(f"💾 Reused a fresh result from the last {self.settings.sql_cache_ttl_s}s — {len(rows)} row(s)")
                else:
                    t1 = time.perf_counter()
                    columns, rows = self.executor.run(safe_sql, validated=True)
                    timings["db_ms"] = round((time.perf_counter() - t1) * 1000)
                    if not is_write:
                        self.result_cache.set(safe_sql, (columns, rows))
                    step(f"🗄️ Ran it on PostgreSQL in {timings['db_ms']} ms — {len(rows)} row(s)")
                if is_write:
                    self.result_cache.clear()
                    self.sql_cache.clear()
                    affected = rows[0].get("affected_rows", len(rows)) if rows else 0
                    step(f"✅ Committed the change; {affected} row(s) affected")
                    base = dict(sql=safe_sql, columns=columns, rows=rows, source=source, timings=timings)
                    return ChatResult("ok", f"✅ Database change completed. **{affected} row(s) affected.**", **base)
                if source == "ai":
                    self.sql_cache.set(cache_key, candidate)
                break
            except UnsafeQuery as exc:
                logging.warning("SQL rejected by validator: %s", exc)
                correction = str(exc)
            except QueryExecutionError as exc:
                correction = str(exc).splitlines()[0][:300]
            candidate = None            # force the AI to rewrite the query
            step("🔁 That query didn't work — asking the AI to fix it")
        else:
            return ChatResult("error", QUERY_FAILED_TEXT)

        timings["total_query_s"] = round(time.perf_counter() - t_start, 2)
        base = dict(sql=safe_sql, columns=columns, rows=rows, source=source, timings=timings)
        if not rows:
            return ChatResult("empty", NO_ROWS_TEXT, **base)
        return ChatResult("ok", format_query_response(columns, rows, self.settings.sql_max_rows), **base)

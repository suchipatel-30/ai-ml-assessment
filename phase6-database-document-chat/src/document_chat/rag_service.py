import re
import time
import logging
from collections.abc import Iterator

from src.common.config import get_settings
from src.llm.groq_client import GroqClient, GroqError
from src.llm.ollama_client import OllamaClient
from src.document_chat.vector_store import DocumentVectorStore
from src.llm.ollama_client import OllamaError

SYSTEM = '''You are a documentation assistant. Answer ONLY from the supplied retrieved context.
The chunks are ordered from most to least similar to the question. Use the rank and cosine-similarity score to prioritize evidence, but treat the document text itself as the evidence; a high score is not proof that a claim is true.
Combine relevant evidence across chunks, resolve the question carefully, and give a complete, well-developed answer that addresses every part of the question. Include relevant steps, examples, qualifications, and details from the context; do not compress the answer into a brief summary when the documents contain useful specifics. Use headings, numbered steps, or bullets for long answers. Keep the answer focused and do not repeat points.
If the context does not contain enough evidence to answer, respond exactly:
I don't know based on the uploaded documents.
Do not use outside knowledge or make assumptions.
Cite factual claims using [Source: filename, page N] when a page is available,
or [Source: filename] otherwise. Do not invent citations.
If multiple sources support the answer, cite each relevant source.'''

class RAGService:
    def __init__(self):
        self.settings = get_settings()
        self.store = DocumentVectorStore()
        self.llm = OllamaClient()
        self.groq = GroqClient()

    def ingest(self, chunks: list[dict]) -> int:
        return self.store.add_chunks(chunks)

    @staticmethod
    def is_greeting(message: str) -> bool:
        normalized = " ".join(re.sub(r"[,.!?]+", " ", message.lower()).split())
        # Accept common elongated spellings ("hii", "heyyy") and greeting-only
        # openers without treating arbitrary questions as small talk.
        return bool(re.fullmatch(
            r"(?:h+i+|he+y+|hello+|howdy|greetings?)"
            r"(?: there| how are you(?: doing)?| how is it going| what(?:'s| is) up)?",
            normalized,
        ))

    def ask(self, question: str, source: str | None = None, provider: str | None = None) -> dict:
        """Return a complete document answer (non-streaming compatibility path)."""
        return self._ask(question, source=source, streaming=False, provider=provider)

    def ask_stream(self, question: str, source: str | None = None,
                   provider: str | None = None) -> dict:
        """Retrieve context now and return a generator for the answer tokens."""
        return self._ask(question, source=source, streaming=True, provider=provider)

    def _ask(self, question: str, source: str | None, streaming: bool, provider: str | None) -> dict:
        provider = (provider or getattr(self.settings, "rag_answer_provider", "ollama")).strip().lower()
        if provider not in {"ollama", "groq"}:
            raise ValueError("Document answer provider must be 'ollama' or 'groq'.")
        answer_client = self.groq if provider == "groq" else self.llm
        answer_model = self.groq.model if provider == "groq" else self.settings.ollama_chat_model
        if self.is_greeting(question):
            return {
                "answer": "Hi! Ask me anything about the selected document.",
                "sources": [],
                "matches": [],
                "timings": {},
                "provider": provider,
                "model": answer_model,
            }
        retrieval_started = time.perf_counter()
        matches = self.store.search(question, self.settings.rag_top_k, source=source)
        retrieval_ms = round((time.perf_counter() - retrieval_started) * 1000)
        relevant = [m for m in matches if m["distance"] <= self.settings.rag_max_distance]
        context = "\n\n".join(
            f'[Retrieved chunk {m["rank"]} | cosine similarity {m["similarity"]:.3f} | '
            f'Source: {m["metadata"]["source"]}, page {m["metadata"]["page"]}]\n{m["text"]}'
            if m["metadata"].get("page", -1) >= 1
            else f'[Retrieved chunk {m["rank"]} | cosine similarity {m["similarity"]:.3f} | '
                 f'Source: {m["metadata"]["source"]}]\n{m["text"]}'
            for m in relevant
        )
        if not relevant or len(context) < self.settings.rag_min_context_chars:
            return {
                "answer": "I don't know based on the uploaded documents.",
                "sources": [], "matches": matches,
                "timings": {"retrieval_ms": retrieval_ms},
                "provider": provider,
                "model": answer_model,
            }
        messages = [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": (
                f"QUESTION:\n{question}\n\n"
                f"RETRIEVED CONTEXT (ranked by cosine similarity; best match first):\n{context}"
            )},
        ]
        timings = {"retrieval_ms": retrieval_ms}
        if streaming:
            answer = self._timed_answer_stream(messages, timings, answer_client, provider)
        else:
            answer_started = time.perf_counter()
            answer = answer_client.chat(messages, temperature=0.1, max_tokens=1800)
            timings["answer_ms"] = round((time.perf_counter() - answer_started) * 1000)
        sources = []
        seen = set()
        for match in relevant:
            meta = match["metadata"]
            label = f'{meta["source"]}' + (f', page {meta["page"]}' if meta.get("page", -1) >= 1 else "")
            if label not in seen:
                seen.add(label)
                sources.append(label)
        return {
            "answer": answer,
            "sources": sources,
            "matches": matches,
            "timings": timings,
            "provider": provider,
            "model": answer_model,
        }

    def _timed_answer_stream(self, messages: list[dict], timings: dict,
                             answer_client, provider: str) -> Iterator[str]:
        started = time.perf_counter()
        produced = False
        try:
            for piece in answer_client.chat_stream(messages, temperature=0.1, max_tokens=1800):
                produced = True
                yield piece
        except (OllamaError, GroqError) as exc:
            logging.warning("Document answer stream interrupted (%s): %s", provider, exc)
            yield ("\n\n" if produced else "") + "I couldn't finish the response. Please try again."
        finally:
            timings["answer_ms"] = round((time.perf_counter() - started) * 1000)

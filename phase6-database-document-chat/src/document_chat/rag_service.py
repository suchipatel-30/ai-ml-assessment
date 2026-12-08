import re

from src.common.config import get_settings
from src.llm.ollama_client import OllamaClient
from src.document_chat.vector_store import DocumentVectorStore

SYSTEM = '''You are a documentation assistant. Answer ONLY from the supplied retrieved context.
Write in clear, natural, friendly language. Answer the user's question directly, explain technical terms briefly, and use short paragraphs or bullets when helpful.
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

    def ask(self, question: str, source: str | None = None) -> dict:
        if self.is_greeting(question):
            return {
                "answer": self.llm.chat([
                    {
                        "role": "system",
                        "content": (
                            "You are a friendly document-chat assistant. Reply naturally to the user's greeting "
                            "in one brief sentence, then invite them to ask something about their selected document. "
                            "Do not answer document questions or invent document information in this reply."
                        ),
                    },
                    {"role": "user", "content": question},
                ], temperature=0.7),
                "sources": [],
                "matches": [],
            }
        matches = self.store.search(question, self.settings.rag_top_k, source=source)
        relevant = [m for m in matches if m["distance"] <= self.settings.rag_max_distance]
        context = "\n\n".join(
            f'[Source: {m["metadata"]["source"]}, page {m["metadata"]["page"]}]\n{m["text"]}'
            if m["metadata"].get("page", -1) >= 1
            else f'[Source: {m["metadata"]["source"]}]\n{m["text"]}'
            for m in relevant
        )
        if not relevant or len(context) < self.settings.rag_min_context_chars:
            return {"answer": "I don't know based on the uploaded documents.", "sources": [], "matches": matches}
        answer = self.llm.chat([
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": f"QUESTION:\n{question}\n\nRETRIEVED CONTEXT:\n{context}"},
        ], temperature=0.1)
        sources = []
        seen = set()
        for match in relevant:
            meta = match["metadata"]
            label = f'{meta["source"]}' + (f', page {meta["page"]}' if meta.get("page", -1) >= 1 else "")
            if label not in seen:
                seen.add(label)
                sources.append(label)
        return {"answer": answer, "sources": sources, "matches": relevant}

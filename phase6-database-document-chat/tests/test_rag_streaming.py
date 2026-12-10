from types import SimpleNamespace

from src.document_chat.rag_service import RAGService


class _Store:
    def search(self, question, top_k, source=None):
        assert question == "What is the return window?"
        assert top_k == 10
        return [{
            "text": "Returns are accepted within 30 days.",
            "metadata": {"source": "policy.pdf", "page": 3},
            "distance": 0.2,
            "similarity": 0.8,
            "rank": 1,
        }]


class _LLM:
    model = "openai/gpt-oss-20b"

    def chat_stream(self, messages, temperature, max_tokens):
        assert "cosine similarity 0.800" in messages[1]["content"]
        assert temperature == 0.1
        assert max_tokens == 500
        yield "Returns are accepted "
        yield "within 30 days."


def test_rag_answer_streams_after_retrieval_and_records_citations():
    service = object.__new__(RAGService)
    service.settings = SimpleNamespace(
        rag_top_k=10, rag_max_distance=0.55, rag_min_context_chars=10,
        rag_answer_provider="ollama", ollama_chat_model="qwen-local",
    )
    service.store = _Store()
    service.llm = _LLM()
    service.groq = _LLM()

    result = service.ask_stream("What is the return window?", source="policy.pdf")

    assert not isinstance(result["answer"], str)
    answer = "".join(result["answer"])
    assert answer == "Returns are accepted within 30 days."
    assert result["sources"] == ["policy.pdf, page 3"]
    assert result["timings"]["answer_ms"] >= 0


def test_rag_can_stream_from_groq_without_changing_ollama_embeddings():
    service = object.__new__(RAGService)
    service.settings = SimpleNamespace(
        rag_top_k=10, rag_max_distance=0.55, rag_min_context_chars=10,
        rag_answer_provider="ollama", ollama_chat_model="qwen-local",
    )
    service.store = _Store()
    service.llm = _LLM()
    service.groq = _LLM()

    result = service.ask_stream("What is the return window?", source="policy.pdf", provider="groq")

    assert "".join(result["answer"]) == "Returns are accepted within 30 days."
    assert result["provider"] == "groq"
    assert result["model"] == "openai/gpt-oss-20b"

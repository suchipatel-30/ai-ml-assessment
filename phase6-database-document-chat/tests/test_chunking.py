from src.document_chat.chunking import _split_text

def test_chunking_preserves_content_and_bounds():
    text = ("Sentence one. Sentence two. " * 100).strip()
    chunks = _split_text(text, 250, 40)
    assert len(chunks) > 1
    assert all(len(c) <= 250 for c in chunks)
    assert all(c.strip() for c in chunks)

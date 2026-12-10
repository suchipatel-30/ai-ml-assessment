from src.document_chat.chunking import _split_text, chunk_pages

def test_chunking_preserves_content_and_bounds():
    text = ("Sentence one. Sentence two. " * 100).strip()
    chunks = _split_text(text, 250, 40)
    assert len(chunks) > 1
    assert all(len(c) <= 250 for c in chunks)
    assert all(c.strip() for c in chunks)


def test_chunk_boundaries_do_not_break_words():
    text = ("extraordinaryword boundary-safe sentences contain complete words. " * 25).strip()
    expected = set(text.split())
    chunks = _split_text(text, 90, 20)
    assert len(chunks) > 1
    assert all(token in expected for chunk in chunks for token in chunk.split())


def test_heading_hierarchy_is_repeated_with_section_chunks():
    body = "This section explains the return policy in careful detail. " * 40
    pages = [{"page": 1, "text": f"# Store Guide\n\n## Returns\n\n{body}"}]
    chunks = chunk_pages(pages, "guide.md")
    assert len(chunks) > 1
    assert all("Section: Store Guide > Returns" in chunk["text"] for chunk in chunks)
    assert all(chunk["heading"] == "Store Guide > Returns" for chunk in chunks)


def test_heading_context_carries_to_next_page():
    pages = [
        {"page": 1, "text": "# Handbook\n\n## Accounts\n\nAccount rules begin here."},
        {"page": 2, "text": "Additional account rules continue on this page."},
    ]
    chunks = chunk_pages(pages, "handbook.pdf")
    second_page = next(chunk for chunk in chunks if chunk["page"] == 2)
    assert second_page["heading"] == "Handbook > Accounts"
    assert "Section: Handbook > Accounts" in second_page["text"]

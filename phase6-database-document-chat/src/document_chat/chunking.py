import re
from src.common.config import get_settings

def _split_text(text: str, size: int, overlap: int) -> list[str]:
    # Character-based, sentence-aware chunking. The overlap preserves boundary context.
    text = re.sub(r"\s+", " ", text).strip()
    if not text:
        return []
    chunks, start, n = [], 0, len(text)
    while start < n:
        end = min(start + size, n)
        if end < n:
            boundary = max(text.rfind(". ", start, end), text.rfind("? ", start, end),
                           text.rfind("! ", start, end), text.rfind("; ", start, end))
            if boundary > start + int(size * 0.55):
                end = boundary + 1
        piece = text[start:end].strip()
        if piece:
            chunks.append(piece)
        if end >= n:
            break
        start = max(end - overlap, start + 1)
    return chunks

def chunk_pages(pages: list[dict], filename: str) -> list[dict]:
    settings = get_settings()
    output = []
    for page in pages:
        for index, chunk in enumerate(_split_text(page["text"], settings.chunk_size, settings.chunk_overlap)):
            output.append({
                "text": chunk,
                "source": filename,
                "page": page.get("page"),
                "chunk_index": index,
            })
    return output

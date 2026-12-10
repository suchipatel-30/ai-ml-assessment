import re

from src.common.config import get_settings


def _split_text(text: str, size: int, overlap: int) -> list[str]:
    """Split long prose near sentence/word boundaries and overlap only whole words."""
    text = "\n".join(" ".join(line.split()) for line in text.splitlines()).strip()
    if not text:
        return []
    size = max(1, int(size))
    overlap = max(0, min(int(overlap), size - 1))
    chunks: list[str] = []
    start = 0
    while start < len(text):
        limit = min(start + size, len(text))
        end = limit
        if limit < len(text):
            floor = start + max(1, int(size * 0.55))
            sentence_matches = list(re.finditer(r"[.!?;](?:\s+|$)", text[start:limit]))
            sentence_end = start + sentence_matches[-1].end() if sentence_matches else -1
            if sentence_end >= floor:
                end = sentence_end
            else:
                boundaries = list(re.finditer(r"\s", text[start + 1:limit + 1]))
                word_boundary = start + 1 + boundaries[-1].start() if boundaries else -1
                if word_boundary >= floor:
                    end = word_boundary
                elif word_boundary <= start:
                    # A single unusually long token is kept intact, even if it exceeds size.
                    next_match = re.search(r"\s", text[limit:])
                    next_boundary = limit + next_match.start() if next_match else -1
                    end = next_boundary if next_boundary >= 0 else len(text)
                else:
                    end = word_boundary
        piece = text[start:end].strip()
        if piece:
            chunks.append(piece)
        if end >= len(text):
            break
        next_start = max(start + 1, end - overlap)
        # Never begin the next chunk in the middle of a word.
        next_space = re.search(r"\s", text[next_start:end])
        next_start = next_start + next_space.start() + 1 if next_space else end
        if next_start >= end:
            next_start = end
        start = next_start
    return chunks


def _heading(line: str) -> tuple[int, str] | None:
    line = line.strip()
    markdown = re.match(r"^(#{1,6})\s+(.+?)\s*#*\s*$", line)
    if markdown:
        return len(markdown.group(1)), markdown.group(2).strip()
    named = re.match(r"^(chapter|section|part)\s+\d+(?:\.\d+)*\s*[:.)-]?\s+(.+)$", line, re.I)
    if named and len(line) <= 140:
        return (1 if named.group(1).lower() in {"chapter", "part"} else 2), line
    # Layout-aware PDF extraction marks likely headings with ##; this catches simple
    # headings in plain text and Markdown that omitted heading markers.
    if (len(line) <= 100 and len(line.split()) <= 14 and not re.search(r"[.!?;:]$", line)
            and re.fullmatch(r"[A-Z0-9][A-Z0-9 &'’(),:/-]*", line)):
        return 2, line
    return None


def _sections(text: str, initial_headings: list[str] | None = None) -> tuple[list[tuple[list[str], str]], list[str]]:
    sections: list[tuple[list[str], str]] = []
    heading_stack: list[tuple[int, str]] = [
        (level, title) for level, title in enumerate(initial_headings or [], start=1)
    ]
    paragraph_lines: list[str] = []

    def flush() -> None:
        body = " ".join(line.strip() for line in paragraph_lines if line.strip()).strip()
        if body:
            headings = [title for _, title in heading_stack]
            if sections and sections[-1][0] == headings:
                sections[-1] = (headings, sections[-1][1] + "\n" + body)
            else:
                sections.append((headings, body))
        paragraph_lines.clear()

    for line in text.splitlines():
        found = _heading(line)
        if found:
            flush()
            level, title = found
            heading_stack = [(old_level, old_title) for old_level, old_title in heading_stack
                             if old_level < level]
            heading_stack.append((level, title))
        elif line.strip():
            paragraph_lines.append(line)
        else:
            flush()
    flush()
    return sections, [title for _, title in heading_stack]


def _heading_context(headings: list[str]) -> str:
    if not headings:
        return ""
    return "Section: " + " > ".join(headings) + "\n"


def chunk_pages(pages: list[dict], filename: str) -> list[dict]:
    """Keep heading hierarchies with their section text in every embedded chunk."""
    settings = get_settings()
    output = []
    active_headings: list[str] = []
    for page in pages:
        page_chunks = []
        sections, active_headings = _sections(page["text"], active_headings)
        for headings, body in sections:
            prefix = _heading_context(headings)
            body_size = max(1, settings.chunk_size - len(prefix))
            for text in _split_text(body, body_size, settings.chunk_overlap):
                page_chunks.append({
                    "text": f"{prefix}{text}" if prefix else text,
                    "source": filename,
                    "page": page.get("page"),
                    "chunk_index": len(page_chunks),
                    "heading": " > ".join(headings),
                })
        output.extend(page_chunks)
    return output

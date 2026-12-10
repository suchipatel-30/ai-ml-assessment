from pathlib import Path
from io import BytesIO
import re
import statistics
import pymupdf
from docx import Document

class ExtractionError(ValueError):
    pass


def _pdf_page_text(page) -> str:
    """Keep likely PDF headings marked so chunking can bind them to their content."""
    blocks = [block for block in page.get_text("dict").get("blocks", []) if block.get("type") == 0]
    sizes = [span.get("size", 0) for block in blocks for line in block.get("lines", [])
             for span in line.get("spans", []) if span.get("text", "").strip()]
    body_size = statistics.median(sizes) if sizes else 0
    output = []
    for block in blocks:
        lines = ["".join(span.get("text", "") for span in line.get("spans", [])).strip()
                 for line in block.get("lines", [])]
        content = " ".join(line for line in lines if line)
        if not content:
            continue
        spans = [span for line in block.get("lines", []) for span in line.get("spans", [])
                 if span.get("text", "").strip()]
        max_size = max((span.get("size", 0) for span in spans), default=0)
        bold_ratio = sum(bool(span.get("flags", 0) & 16) for span in spans) / max(1, len(spans))
        compact = len(content) <= 120 and len(content.split()) <= 18
        likely_heading = compact and not re.search(r"[.!?;:]$", content) and (
            (body_size and max_size >= body_size * 1.16) or bold_ratio >= 0.8
        )
        output.append(("## " if likely_heading else "") + content)
    return "\n".join(output)

def extract_document(filename: str, data: bytes) -> list[dict]:
    ext = Path(filename).suffix.lower()
    pages = []
    if ext == ".pdf":
        with pymupdf.open(stream=data, filetype="pdf") as pdf:
            for index, page in enumerate(pdf):
                text = _pdf_page_text(page).strip()
                if text:
                    pages.append({"text": text, "page": index + 1})
    elif ext == ".docx":
        doc = Document(BytesIO(data))
        paragraphs = []
        for paragraph in doc.paragraphs:
            content = paragraph.text.strip()
            if not content:
                continue
            style = paragraph.style.name if paragraph.style else ""
            heading_match = re.match(r"Heading\s+(\d+)", style, flags=re.IGNORECASE)
            if heading_match:
                content = f"{'#' * min(6, int(heading_match.group(1)))} {content}"
            elif style.lower() == "title":
                content = f"# {content}"
            paragraphs.append(content)
        text = "\n\n".join(paragraphs)
        if text:
            pages.append({"text": text, "page": None})
    elif ext in {".txt", ".md"}:
        text = data.decode("utf-8", errors="replace").strip()
        if text:
            pages.append({"text": text, "page": None})
    else:
        raise ExtractionError("Supported formats: PDF, DOCX, TXT and Markdown.")
    if not pages:
        raise ExtractionError("No readable text was extracted from this document.")
    return pages

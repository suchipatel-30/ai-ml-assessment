from pathlib import Path
from io import BytesIO
import fitz
from docx import Document

class ExtractionError(ValueError):
    pass

def extract_document(filename: str, data: bytes) -> list[dict]:
    ext = Path(filename).suffix.lower()
    pages = []
    if ext == ".pdf":
        with fitz.open(stream=data, filetype="pdf") as pdf:
            for index, page in enumerate(pdf):
                text = page.get_text("text").strip()
                if text:
                    pages.append({"text": text, "page": index + 1})
    elif ext == ".docx":
        doc = Document(BytesIO(data))
        text = "\n".join(p.text for p in doc.paragraphs if p.text.strip())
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

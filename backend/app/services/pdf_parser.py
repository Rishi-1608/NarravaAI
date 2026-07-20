"""
PDF text extraction + chunking.
Uses PyMuPDF (fitz) since it handles novel-style PDFs (running text,
page breaks, hyphenation artifacts) more cleanly than PyPDF2.
"""
import re

import fitz  # PyMuPDF

from app.core.config import settings


def extract_text_from_pdf(file_bytes: bytes) -> str:
    """Extract raw text from a PDF's bytes, joining pages with a marker
    so we can still trace which page a chunk came from later if needed."""
    doc = fitz.open(stream=file_bytes, filetype="pdf")
    pages_text = []
    for page in doc:
        pages_text.append(page.get_text("text"))
    doc.close()
    raw_text = "\n".join(pages_text)
    return _clean_text(raw_text)


def _clean_text(text: str) -> str:
    # Collapse excessive whitespace/newlines that PDF extraction tends to leave behind
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    # Fix common hyphenation-at-line-break artifact: "some-\nthing" -> "something"
    text = re.sub(r"(\w)-\n(\w)", r"\1\2", text)
    return text.strip()


def _hard_split(paragraph: str, chunk_size: int) -> list[str]:
    """Fallback for a single paragraph/line longer than chunk_size on its
    own (e.g. PDFs with no blank-line paragraph breaks) — split on
    sentence boundaries where possible, else just by length."""
    if len(paragraph) <= chunk_size:
        return [paragraph]

    sentences = re.split(r"(?<=[.!?])\s+", paragraph)
    pieces: list[str] = []
    current = ""
    for sentence in sentences:
        if len(current) + len(sentence) + 1 <= chunk_size:
            current = f"{current} {sentence}".strip()
        else:
            if current:
                pieces.append(current)
            # sentence itself longer than chunk_size: hard character split
            if len(sentence) > chunk_size:
                for i in range(0, len(sentence), chunk_size):
                    pieces.append(sentence[i : i + chunk_size])
                current = ""
            else:
                current = sentence
    if current:
        pieces.append(current)
    return pieces


def chunk_text(
    text: str,
    chunk_size: int = None,
    overlap: int = None,
) -> list[str]:
    """Sliding-window chunker with overlap, splitting on paragraph
    boundaries where possible so we don't cut mid-sentence.

    Falls back to splitting on single newlines if the PDF didn't preserve
    blank-line paragraph breaks, and hard-splits any paragraph that's
    still longer than chunk_size on its own.
    """
    chunk_size = chunk_size or settings.CHUNK_SIZE_CHARS
    overlap = overlap or settings.CHUNK_OVERLAP_CHARS

    paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()]
    if len(paragraphs) <= 1:
        # No blank-line breaks detected — fall back to single newlines
        paragraphs = [p.strip() for p in text.split("\n") if p.strip()]

    # Ensure no single paragraph exceeds chunk_size on its own
    normalized_paragraphs: list[str] = []
    for para in paragraphs:
        normalized_paragraphs.extend(_hard_split(para, chunk_size))
    paragraphs = normalized_paragraphs

    chunks: list[str] = []
    current = ""
    for para in paragraphs:
        if len(current) + len(para) + 2 <= chunk_size:
            current = f"{current}\n\n{para}" if current else para
        else:
            if current:
                chunks.append(current)
            # start new chunk, carrying overlap from the tail of the previous one
            tail = current[-overlap:] if current else ""
            current = f"{tail}\n\n{para}" if tail else para
    if current:
        chunks.append(current)

    return chunks

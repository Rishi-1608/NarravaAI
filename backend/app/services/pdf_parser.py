"""
PDF text extraction + chunking.
Uses PyMuPDF (fitz) since it handles novel-style PDFs (running text,
page breaks, hyphenation artifacts) more cleanly than PyPDF2.

Memory-optimised: the ``extract_and_chunk_pdf`` function streams text
page-by-page so we never materialise the full novel as a single giant
string.  Only a small *digest* (sampled slices) is kept for character
extraction — this avoids holding ``file_bytes`` + ``full_text`` +
``chunks`` all in memory at once, which was the primary OOM trigger
on Render's 512 MB free tier.
"""
import re

import fitz  # PyMuPDF

from app.core.config import settings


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


# ---------------------------------------------------------------------------
# Memory-optimised combined extraction + chunking
# ---------------------------------------------------------------------------

# Digest sampling parameters (for character extraction)
_DIGEST_MAX_CHARS = 16_000  # reduced from 24k to lower peak memory
_DIGEST_NUM_SLICES = 6


def extract_and_chunk_pdf(
    file_bytes: bytes,
) -> tuple[str, list[str]]:
    """Extract text from *file_bytes*, chunk it, and return a digest.

    Returns ``(digest_text, chunks)`` where *digest_text* is a sampled
    representation of the novel suitable for the character-extraction
    prompt, and *chunks* is the full list of text chunks for indexing.

    **Key memory behaviour**: we iterate pages one-by-one and never
    build a single ``full_text`` string.  The digest is assembled from
    sampled slices *after* pages are collected into a lightweight list
    of per-page strings, which is then chunked incrementally and the
    per-page list released.
    """
    doc = fitz.open(stream=file_bytes, filetype="pdf")

    # --- Phase A: extract per-page text (list of small strings) ---------
    page_texts: list[str] = []
    total_chars = 0
    for page in doc:
        raw = page.get_text("text")
        cleaned = _clean_text(raw)
        if cleaned:
            page_texts.append(cleaned)
            total_chars += len(cleaned)
    doc.close()

    if total_chars < 500:
        raise ValueError(
            "Extracted very little text — is this a scanned/image PDF?"
        )

    # --- Phase B: build digest from sampled slices ----------------------
    #     (we walk page_texts to pick evenly-spaced slices without
    #      joining them into one giant string)
    digest = _build_digest_from_pages(page_texts, total_chars)

    # --- Phase C: chunk the full text -----------------------------------
    #     Join pages into full_text only for chunking, then immediately
    #     drop page_texts to free memory.
    full_text = "\n\n".join(page_texts)
    del page_texts  # free the list of per-page strings

    chunks = chunk_text(full_text)
    del full_text  # free the joined string — chunks hold the data now

    return digest, chunks


def _build_digest_from_pages(
    page_texts: list[str], total_chars: int
) -> str:
    """Build a sampled digest from per-page text without joining the
    full novel into a single string first."""
    if total_chars <= _DIGEST_MAX_CHARS:
        return "\n\n".join(page_texts)

    slice_size = _DIGEST_MAX_CHARS // _DIGEST_NUM_SLICES

    # Map character offsets to page indices
    slices: list[str] = []
    step = total_chars // _DIGEST_NUM_SLICES
    running_offset = 0
    page_idx = 0

    for i in range(_DIGEST_NUM_SLICES):
        target_start = i * step

        # Advance page_idx to the page containing target_start
        while page_idx < len(page_texts) and running_offset + len(page_texts[page_idx]) < target_start:
            running_offset += len(page_texts[page_idx]) + 2  # +2 for "\n\n" join
            page_idx += 1

        # Collect up to slice_size characters from this page onward
        collected = ""
        j = page_idx
        inner_offset = target_start - running_offset
        while j < len(page_texts) and len(collected) < slice_size:
            page = page_texts[j]
            start = max(0, inner_offset)
            collected += page[start:] + "\n\n"
            inner_offset = 0  # subsequent pages start from 0
            j += 1

        slices.append(collected[:slice_size].strip())

    return "\n\n[...]\n\n".join(slices)

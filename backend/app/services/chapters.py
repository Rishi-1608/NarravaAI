"""
Split a book into sections (chapters) so every part of it gets read.

Detection, best first:
  1. The PDF outline (bookmarks): leaf entries are chapters; a parent's own
     pages before its first child become an intro section for that part.
  2. "Chapter N" / "Part N" / roman-numeral headings at the top of pages.
  3. Fixed ~15-page sections.

Each section is classified:
  content  — the story itself (characters are extracted from it)
  frame    — the author's own voice (introduction, preface…): read, but the
             author is not a character
  skip     — contents, copyright, acknowledgements… (not read, not indexed)
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from app.services import pdf_parser

FIXED_SECTION_PAGES = 15
WINDOW_CHARS = 11_000      # one LLM call; fits Groq's 8k TPM and the local 6k context
WINDOW_OVERLAP = 300
MIN_SECTION_CHARS = 400

SKIP_RE = re.compile(
    r"^(title( page)?|half[- ]title|cover|contents|table of contents|copyright|about the (author|publisher)|"
    r"dedication|acknowledg|references|bibliography|notes|endnotes|index|glossary|follow |also by|"
    r"praise|epigraph|other books|newsletter|footnotes?)",
    re.I,
)
FRAME_RE = re.compile(r"^(introduction|preface|foreword|afterword|author'?s note|a note|note from)", re.I)

HEADING_RE = re.compile(
    r"^\s*(chapter|ch\.|part|book)\s+([0-9]{1,3}|[ivxlc]{1,7}|one|two|three|four|five|six|seven|eight|nine|ten|"
    r"eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen|twenty[\w-]*|thirty[\w-]*)\b",
    re.I,
)
ROMAN_LINE_RE = re.compile(r"^\s*[IVXLC]{1,7}\.?\s*$")


@dataclass
class Section:
    idx: int
    title: str
    kind: str                 # content | frame | skip
    start_page: int           # 0-based, inclusive
    end_page: int             # 0-based, exclusive
    part: str = ""            # enclosing part, e.g. "The Indo-Pak War of 1947-48"
    text: str = ""
    summary: str = ""
    windows: list[str] = field(default_factory=list)


def _classify(title: str) -> str:
    t = title.strip()
    if SKIP_RE.match(t):
        return "skip"
    if FRAME_RE.match(t):
        return "frame"
    return "content"


def _from_outline(pages: list[str], outline: list[dict]) -> list[Section]:
    entries = sorted(
        (e for e in outline if 0 <= e["page"] < len(pages)),
        key=lambda e: (e["page"], e["depth"]),
    )
    if len(entries) < 2:
        return []

    sections: list[Section] = []
    parents: dict[int, str] = {}
    for i, e in enumerate(entries):
        parents[e["depth"]] = e["title"]
        for d in [d for d in parents if d > e["depth"]]:
            parents.pop(d)
        start = e["page"]
        end = entries[i + 1]["page"] if i + 1 < len(entries) else len(pages)
        if end <= start:  # a parent starting on the same page as its first child
            continue
        part = parents.get(e["depth"] - 1, "") if e["depth"] > 0 else ""
        title = e["title"].replace("�", "–")
        sections.append(Section(idx=0, title=title, kind=_classify(title), start_page=start, end_page=end, part=part.replace("�", "–")))

    # Pages before the first bookmark (cover, front matter without bookmarks)
    if sections and sections[0].start_page > 0:
        sections.insert(0, Section(idx=0, title="Front matter", kind="skip", start_page=0, end_page=sections[0].start_page))
    return sections


def _from_headings(pages: list[str]) -> list[Section]:
    starts: list[tuple[int, str]] = []
    for i, page in enumerate(pages):
        head = [ln.strip() for ln in page.splitlines()[:4] if ln.strip()]
        for ln in head[:3]:
            if HEADING_RE.match(ln) or ROMAN_LINE_RE.match(ln):
                title = ln if len(ln) > 3 or len(head) < 2 else f"{ln} {head[head.index(ln) + 1]}"
                starts.append((i, title[:120]))
                break
    if len(starts) < 3:
        return []
    sections = []
    if starts[0][0] > 0:
        sections.append(Section(idx=0, title="Opening", kind="content", start_page=0, end_page=starts[0][0]))
    for n, (page, title) in enumerate(starts):
        end = starts[n + 1][0] if n + 1 < len(starts) else len(pages)
        sections.append(Section(idx=0, title=title, kind=_classify(title), start_page=page, end_page=end))
    return sections


def _fixed(pages: list[str]) -> list[Section]:
    return [
        Section(idx=0, title=f"Pages {s + 1}–{min(s + FIXED_SECTION_PAGES, len(pages))}", kind="content",
                start_page=s, end_page=min(s + FIXED_SECTION_PAGES, len(pages)))
        for s in range(0, len(pages), FIXED_SECTION_PAGES)
    ]


def detect_sections(pages: list[str], outline: list[dict]) -> tuple[list[Section], str]:
    """Returns (sections, method) where method is outline | headings | fixed."""
    sections, method = _from_outline(pages, outline), "outline"
    if not [s for s in sections if s.kind == "content"]:
        sections, method = _from_headings(pages), "headings"
    if not [s for s in sections if s.kind == "content"]:
        sections, method = _fixed(pages), "fixed"

    kept: list[Section] = []
    for s in sections:
        s.text = "\n\n".join(p for p in pages[s.start_page:s.end_page] if p).strip()
        if s.kind != "skip" and len(s.text) < MIN_SECTION_CHARS:
            s.kind = "skip"  # image-only divider pages, part titles
        if s.kind != "skip":
            s.windows = pdf_parser.chunk_text(s.text, chunk_size=WINDOW_CHARS, overlap=WINDOW_OVERLAP)
        kept.append(s)
    for i, s in enumerate(kept):
        s.idx = i
    return kept, method

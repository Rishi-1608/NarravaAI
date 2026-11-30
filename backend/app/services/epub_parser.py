"""
EPUB reading, in the same shapes pdf_parser returns, so the rest of ingest
(chapter detection, reading, indexing) is shared:

- read_pages(bytes)    -> one text "page" per document in the reading order (spine)
- read_outline(bytes)  -> the table of contents as [{depth, title, page}]
- read_metadata(bytes) -> {title, author}

An EPUB is a zip of XHTML files plus an OPF manifest. Its table of contents
(EPUB 3 nav document, or EPUB 2 toc.ncx) names the chapters exactly, which is
usually cleaner than anything recovered from a PDF.
"""
from __future__ import annotations

import io
import posixpath
import re
import zipfile
from html.parser import HTMLParser
from urllib.parse import unquote
from xml.etree import ElementTree as ET

MAX_UNCOMPRESSED = 60 * 1024 * 1024   # zip-bomb guard
MAX_FILES = 3000

_BLOCK = {"p", "div", "br", "h1", "h2", "h3", "h4", "h5", "h6", "li", "tr", "section", "blockquote", "pre", "hr"}
_SKIP = {"script", "style", "head", "title", "svg"}


class _Text(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in _SKIP:
            self._skip += 1
        elif tag in _BLOCK:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in _SKIP and self._skip:
            self._skip -= 1
        elif tag in _BLOCK:
            self.parts.append("\n")

    def handle_data(self, data):
        if not self._skip:
            self.parts.append(data)


def _html_text(markup: str) -> str:
    p = _Text()
    p.feed(markup)
    text = "".join(p.parts)
    text = re.sub(r"[ \t\r\f\v]+", " ", text)
    text = re.sub(r" *\n *", "\n", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


class _Book:
    def __init__(self, data: bytes):
        try:
            self.zip = zipfile.ZipFile(io.BytesIO(data))
        except zipfile.BadZipFile as e:
            raise ValueError("This EPUB file is damaged or isn't really an EPUB.") from e
        infos = self.zip.infolist()
        if len(infos) > MAX_FILES or sum(i.file_size for i in infos) > MAX_UNCOMPRESSED:
            raise ValueError("This EPUB is too large to read.")
        container = ET.fromstring(self.zip.read("META-INF/container.xml"))
        rootfile = next(e for e in container.iter() if _local(e.tag) == "rootfile")
        self.opf_path = rootfile.get("full-path")
        self.base = posixpath.dirname(self.opf_path)
        self.opf = ET.fromstring(self.zip.read(self.opf_path))
        self.manifest = {}
        for item in self.opf.iter():
            if _local(item.tag) == "item":
                self.manifest[item.get("id")] = {
                    "href": self._path(item.get("href", "")),
                    "type": item.get("media-type", ""),
                    "props": item.get("properties", ""),
                }
        spine = next(e for e in self.opf.iter() if _local(e.tag) == "spine")
        self.toc_id = spine.get("toc")
        self.spine = [self.manifest[i.get("idref")]["href"] for i in spine
                      if _local(i.tag) == "itemref" and i.get("idref") in self.manifest]

    def _path(self, href: str, base: str | None = None) -> str:
        href = unquote(href.split("#", 1)[0])
        return posixpath.normpath(posixpath.join(self.base if base is None else base, href)) if href else ""

    def read(self, path: str) -> str:
        return self.zip.read(path).decode("utf-8", errors="replace")


def read_pages(data: bytes, on_page=None) -> list[str]:
    book = _Book(data)
    pages = []
    for i, path in enumerate(book.spine):
        try:
            pages.append(_html_text(book.read(path)))
        except KeyError:
            pages.append("")
        if on_page:
            on_page(i + 1, len(book.spine))
    if not any(pages):
        raise ValueError("This EPUB has no readable text.")
    return pages


def read_metadata(data: bytes) -> dict:
    try:
        book = _Book(data)
    except Exception:
        return {"title": "", "author": ""}
    found = {"title": "", "creator": ""}
    for e in book.opf.iter():
        name = _local(e.tag)
        if name in found and not found[name] and (e.text or "").strip():
            found[name] = e.text.strip()
    return {"title": found["title"], "author": found["creator"]}


def read_outline(data: bytes) -> list[dict]:
    """[{depth, title, page}] with page = index in the spine; [] if there is no TOC."""
    try:
        book = _Book(data)
    except Exception:
        return []
    page_of = {p: i for i, p in enumerate(book.spine)}
    out: list[dict] = []

    def add(depth: int, title: str, href: str, base: str):
        page = page_of.get(book._path(href, base))
        title = re.sub(r"\s+", " ", title or "").strip()
        if page is not None and title:
            out.append({"depth": depth, "title": title, "page": page})

    # EPUB 3: the nav document
    nav = next((m for m in book.manifest.values() if "nav" in m["props"].split()), None)
    if nav:
        try:
            root = ET.fromstring(book.zip.read(nav["href"]))
            base = posixpath.dirname(nav["href"])
            for navel in root.iter():
                if _local(navel.tag) == "nav" and "toc" in (navel.get("{http://www.idpf.org/2007/ops}type") or navel.get("type") or "toc"):
                    def walk(ol, depth):
                        for li in ol:
                            if _local(li.tag) != "li":
                                continue
                            a = next((c for c in li if _local(c.tag) in ("a", "span")), None)
                            if a is not None and a.get("href"):
                                add(depth, "".join(a.itertext()), a.get("href"), base)
                            for sub in li:
                                if _local(sub.tag) == "ol":
                                    walk(sub, depth + 1)
                    for ol in navel:
                        if _local(ol.tag) == "ol":
                            walk(ol, 0)
                    break
        except Exception:
            out = []
    # EPUB 2: toc.ncx
    if not out:
        ncx = book.manifest.get(book.toc_id) if book.toc_id else None
        ncx = ncx or next((m for m in book.manifest.values() if m["type"] == "application/x-dtbncx+xml"), None)
        if ncx:
            try:
                root = ET.fromstring(book.zip.read(ncx["href"]))
                base = posixpath.dirname(ncx["href"])

                def walk_np(node, depth):
                    for np_ in node:
                        if _local(np_.tag) != "navPoint":
                            continue
                        label = next((t for t in np_.iter() if _local(t.tag) == "text"), None)
                        content = next((c for c in np_ if _local(c.tag) == "content"), None)
                        if label is not None and content is not None:
                            add(depth, label.text or "", content.get("src", ""), base)
                        walk_np(np_, depth + 1)

                navmap = next(e for e in root.iter() if _local(e.tag) == "navMap")
                walk_np(navmap, 0)
            except Exception:
                out = []
    return out


def looks_like_epub(data: bytes) -> bool:
    return data[:2] == b"PK" and b"mimetypeapplication/epub+zip" in data[:100]

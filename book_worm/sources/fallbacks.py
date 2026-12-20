"""Fallback ebook sources: Gutendex, Open Library/Internet Archive, Standard Ebooks, OPDS."""

import urllib.error
import urllib.parse
import xml.etree.ElementTree as ET

from book_worm.models import BookResult
from book_worm.sources.http import get_json, get_text, make_opener

ATOM_NS = {"atom": "http://www.w3.org/2005/Atom"}


class GutendexSource:
    """Project Gutenberg via Gutendex JSON API (free, public domain)."""

    name = "gutendex"

    def __init__(self) -> None:
        self.opener = make_opener()

    def search(self, query: str, lang: str = "en") -> list[BookResult]:
        params = {"search": query}
        if lang:
            params["languages"] = lang
        url = "https://gutendex.com/books?" + urllib.parse.urlencode(params)
        try:
            data = get_json(self.opener, url, timeout=15)
        except (urllib.error.URLError, TimeoutError, ValueError):
            return []

        results: list[BookResult] = []
        for item in data.get("results", [])[:10]:
            formats: dict[str, str] = item.get("formats", {})
            epub_url = formats.get("application/epub+zip")
            if not epub_url:
                continue
            authors = ", ".join(a.get("name", "") for a in item.get("authors", []) if a.get("name"))
            cover = formats.get("image/jpeg")
            results.append(
                BookResult(
                    title=item.get("title", ""),
                    author=authors or "Unknown",
                    fmt="epub",
                    source=self.name,
                    url=epub_url,
                    language=lang,
                    cover_url=cover,
                    download_urls=[epub_url],
                )
            )
        return results


class OpenLibrarySource:
    """Open Library search + Internet Archive public-domain EPUB/PDF links + covers."""

    name = "openlibrary"

    def __init__(self) -> None:
        self.opener = make_opener()

    def search(self, query: str, lang: str = "en") -> list[BookResult]:
        url = "https://openlibrary.org/search.json?" + urllib.parse.urlencode(
            {"q": query, "limit": 10}
        )
        try:
            data = get_json(self.opener, url, timeout=15)
        except (urllib.error.URLError, TimeoutError, ValueError):
            return []

        results: list[BookResult] = []
        for doc in data.get("docs", []):
            ia_ids = doc.get("ia") or []
            if not ia_ids or not doc.get("public_scan_b"):
                continue
            ia = ia_ids[0]
            cover_i = doc.get("cover_i")
            cover_url = (
                f"https://covers.openlibrary.org/b/id/{cover_i}-L.jpg" if cover_i else None
            )
            title = doc.get("title", "")
            author = ", ".join(doc.get("author_name", [])[:2]) or "Unknown"
            for fmt in ("epub", "pdf"):
                dl = f"https://archive.org/download/{ia}/{ia}.{fmt}"
                results.append(
                    BookResult(
                        title=title,
                        author=author,
                        fmt=fmt,
                        source=self.name,
                        url=dl,
                        language=lang,
                        cover_url=cover_url,
                        download_urls=[dl],
                    )
                )
        return results


class OpdsSource:
    """Generic OPDS 1.x Atom XML catalog source (works with Standard Ebooks, Calibre-Web, etc.)."""

    def __init__(self, base_url: str, name: str = "opds") -> None:
        self.base_url = base_url.rstrip("/")
        self.name = name
        self.opener = make_opener()

    def search(self, query: str, lang: str = "en") -> list[BookResult]:
        sep = "&" if "?" in self.base_url else "?"
        url = f"{self.base_url}{sep}" + urllib.parse.urlencode({"q": query, "query": query})
        try:
            xml_text = get_text(self.opener, url, timeout=15)
            root = ET.fromstring(xml_text)
        except (urllib.error.URLError, TimeoutError, ET.ParseError):
            return []

        results: list[BookResult] = []
        for entry in root.findall("atom:entry", ATOM_NS):
            title = (entry.findtext("atom:title", default="", namespaces=ATOM_NS) or "").strip()
            author_el = entry.find("atom:author/atom:name", ATOM_NS)
            author = (author_el.text or "").strip() if author_el is not None else "Unknown"
            cover_url = None
            dl_urls: list[tuple[str, str]] = []

            for link in entry.findall("atom:link", ATOM_NS):
                rel = link.attrib.get("rel", "")
                href = urllib.parse.urljoin(self.base_url + "/", link.attrib.get("href", ""))
                ltype = link.attrib.get("type", "").lower()
                if "image" in rel or ltype.startswith("image/"):
                    if not cover_url:
                        cover_url = href
                elif "acquisition" in rel:
                    if "epub" in ltype:
                        dl_urls.append(("epub", href))
                    elif "mobipocket" in ltype:
                        dl_urls.append(("mobi", href))
                    elif "pdf" in ltype:
                        dl_urls.append(("pdf", href))

            for fmt, href in dl_urls:
                results.append(
                    BookResult(
                        title=title,
                        author=author,
                        fmt=fmt,
                        source=self.name,
                        url=href,
                        language=lang,
                        cover_url=cover_url,
                        download_urls=[href],
                    )
                )
        return results

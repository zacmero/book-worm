"""Library Genesis (LibGen+) mirror source with multi-domain fallback."""

from html import unescape
import re
import urllib.error
import urllib.parse

from book_worm.models import BookResult
from book_worm.sources.http import get_text, make_opener

KNOWN_FORMATS = ("epub", "azw3", "mobi", "kf8", "pdf")


class LibGenSource:
    """Search and download from LibGen mirrors (e.g. libgen.bz, libgen.vg)."""

    name = "libgen"

    def __init__(self, mirrors: tuple[str, ...] = ("https://libgen.bz", "https://libgen.vg")) -> None:
        self.mirrors = mirrors
        self.opener = make_opener()

    def search(self, query: str, lang: str = "en") -> list[BookResult]:
        params = urllib.parse.urlencode({"req": query, "res": 25})
        for mirror in self.mirrors:
            try:
                html = get_text(self.opener, f"{mirror}/index.php?{params}", timeout=20)
            except (urllib.error.URLError, TimeoutError):
                continue
            results = self._parse_search_html(html, mirror, lang=lang)
            if results:
                return results
        return []

    def _parse_search_html(self, html: str, mirror: str, lang: str) -> list[BookResult]:
        results: list[BookResult] = []
        want_lang = "english" if lang.lower().startswith("en") else lang.lower()

        for row in re.findall(r"<tr[^>]*>.*?</tr>", html, re.S):
            md5_m = re.search(r'ads\.php\?md5=([0-9a-f]{32})', row, re.IGNORECASE)
            if not md5_m:
                continue
            md5 = md5_m.group(1).lower()

            cells = re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)
            if len(cells) < 8:
                continue

            # Extract title from edition.php link text or first cell
            title_m = re.search(r'<a[^>]*edition\.php[^>]*>(.*?)</a>', cells[0], re.S)
            raw_title = title_m.group(1) if title_m else cells[0]
            title = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", unescape(raw_title))).strip()
            author = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", unescape(cells[1]))).strip()
            row_lang = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", unescape(cells[4]))).strip().lower()
            size = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", unescape(cells[6]))).strip()
            fmt = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", unescape(cells[7]))).strip().lower()

            if fmt not in KNOWN_FORMATS:
                continue
            if want_lang and row_lang and want_lang not in row_lang:
                continue

            ads_url = f"{mirror}/ads.php?md5={md5}"
            results.append(
                BookResult(
                    title=title,
                    author=author or "Unknown",
                    fmt=fmt,
                    source=f"{self.name} ({urllib.parse.urlparse(mirror).netloc})",
                    url=ads_url,
                    language=lang,
                    size=size,
                    extra={"mirror": mirror, "md5": md5},
                )
            )
        return results

    def resolve_downloads(self, book: BookResult) -> list[str]:
        """Fetch ads.php across mirrors to get direct get.php?md5=...&key=... URL + cover."""
        md5 = book.extra.get("md5", "")
        mirrors = list(self.mirrors)
        preferred = book.extra.get("mirror")
        if preferred and preferred in mirrors:
            mirrors.remove(preferred)
            mirrors.insert(0, preferred)

        for mirror in mirrors:
            ads_url = f"{mirror}/ads.php?md5={md5}" if md5 else book.url
            try:
                html = get_text(self.opener, ads_url, timeout=20)
            except (urllib.error.URLError, TimeoutError):
                continue

            if not book.cover_url:
                cov_m = re.search(r'src=["\']([^"\']*covers[^"\']+)["\']', html)
                if cov_m:
                    book.cover_url = urllib.parse.urljoin(mirror + "/", unescape(cov_m.group(1)))

            urls: list[str] = []
            for m in re.finditer(r'href=["\']([^"\']*get\.php[^"\']+)["\']', html):
                href = urllib.parse.urljoin(mirror + "/", unescape(m.group(1)))
                if href not in urls:
                    urls.append(href)
            if urls:
                return urls
        return []

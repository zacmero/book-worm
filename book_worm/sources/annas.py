"""Anna's Archive scraper/client with multi-mirror fallback."""

from html import unescape
import re
import urllib.error
import urllib.parse
import urllib.request

from book_worm.models import BookResult
from book_worm.sources.http import get_json, get_text, make_opener

KNOWN_FORMATS = ("epub", "azw3", "mobi", "kf8", "pdf")


class AuthRequiredError(RuntimeError):
    """Raised when Anna's Archive requires login or email verification to download."""


class AnnasArchiveSource:
    """Search and download from Anna's Archive with mirror fallback."""

    name = "annas-archive"

    def __init__(
        self,
        mirrors: tuple[str, ...],
        email: str = "",
        password: str = "",
        secret_key: str = "",
    ) -> None:
        self.mirrors = mirrors
        self.email = email
        self.password = password
        self.secret_key = secret_key
        self._openers: dict[str, urllib.request.OpenerDirector] = {}
        self._authed: set[str] = set()

    def _opener_for(self, mirror: str) -> urllib.request.OpenerDirector:
        if mirror not in self._openers:
            self._openers[mirror] = make_opener()
        return self._openers[mirror]

    def _ensure_auth(self, mirror: str) -> None:
        if mirror in self._authed:
            return
        if not (self.secret_key or (self.email and self.password)):
            return
        opener = self._opener_for(mirror)
        try:
            acct_html = get_text(opener, f"{mirror}/account", timeout=15)
        except (urllib.error.URLError, TimeoutError):
            return
        m = re.search(r'name="_token"\s+value="([^"]+)"', acct_html)
        token = m.group(1) if m else ""

        if self.secret_key:
            payload = urllib.parse.urlencode({"_token": token, "key": self.secret_key}).encode()
            endpoint = f"{mirror}/account"
        else:
            payload = urllib.parse.urlencode(
                {
                    "_token": token,
                    "login_email": self.email,
                    "login_password": self.password,
                }
            ).encode()
            endpoint = f"{mirror}/account/email-login"

        req = urllib.request.Request(endpoint, data=payload, method="POST")
        try:
            with opener.open(req, timeout=15):
                self._authed.add(mirror)
        except (urllib.error.URLError, TimeoutError):
            pass

    def search(self, query: str, lang: str = "en") -> list[BookResult]:
        """Search across configured mirrors, returning the first mirror that responds."""
        params = {"q": query}
        if lang:
            params["lang"] = lang
        qs = urllib.parse.urlencode(params)

        for mirror in self.mirrors:
            opener = self._opener_for(mirror)
            try:
                html = get_text(opener, f"{mirror}/search?{qs}", timeout=20)
            except (urllib.error.URLError, TimeoutError):
                continue

            results = self._parse_search_html(html, mirror, lang=lang)
            if results:
                return results
        return []

    def _parse_search_html(self, html: str, mirror: str, lang: str) -> list[BookResult]:
        results: list[BookResult] = []
        seen_urls: set[str] = set()

        # Match both /books/<slug> (annas-archive.is) and /md5/<hash> (classic layout)
        pattern = re.compile(
            r'href=["\']((?:https?://[^"\']+)?/(?:books|md5)/[^"\']+)["\']',
            re.IGNORECASE,
        )
        for m in pattern.finditer(html):
            raw_url = unescape(m.group(1))
            full_url = urllib.parse.urljoin(mirror, raw_url)
            if full_url in seen_urls:
                continue
            seen_urls.add(full_url)

            tag_close = html.find(">", m.end())
            start_idx = tag_close + 1 if tag_close != -1 else m.end()
            card = html[start_idx : min(len(html), start_idx + 2200)]
            cover_m = re.search(r'<img[^>]+src=["\']([^"\']+)["\']', card)
            cover_url = unescape(cover_m.group(1)) if cover_m else None

            text = re.sub(r"<[^>]+>", "\n", card)
            lines = [unescape(ln).strip() for ln in text.splitlines() if ln.strip()]
            title, author, fmt, size = self._extract_card_fields(lines)
            if not fmt or fmt not in KNOWN_FORMATS:
                continue

            results.append(
                BookResult(
                    title=title,
                    author=author,
                    fmt=fmt,
                    source=f"{self.name} ({urllib.parse.urlparse(mirror).netloc})",
                    url=full_url,
                    language=lang,
                    size=size,
                    cover_url=cover_url,
                    extra={"mirror": mirror},
                )
            )
        return results

    @staticmethod
    def _extract_card_fields(lines: list[str]) -> tuple[str, str, str, str]:
        title = ""
        author = ""
        fmt = ""
        size = ""
        for ln in lines:
            if "·" in ln and any(f in ln.lower() for f in KNOWN_FORMATS):
                parts = [p.strip() for p in ln.split("·")]
                if parts and not author:
                    author = parts[0]
                for p in parts:
                    pl = p.lower()
                    if pl in KNOWN_FORMATS:
                        fmt = pl
                    elif re.search(r"\b(?:kb|mb|gb|bytes)\b", pl):
                        size = p
                break
        # Title is typically the first non-empty line before author/metadata
        for ln in lines:
            if ln in (author,) or "·" in ln or ln.startswith("Publisher:"):
                continue
            if len(ln) > 1:
                title = ln
                break
        return title, author, fmt, size

    def resolve_downloads(self, book: BookResult) -> list[str]:
        """Return download URLs for a book page, or raise AuthRequiredError."""
        mirror = book.extra.get("mirror") or self.mirrors[0]
        self._ensure_auth(mirror)
        opener = self._opener_for(mirror)

        # Optional fast_download JSON API if secret_key is set and md5 is in URL
        md5_m = re.search(r"/md5/([0-9a-f]{32})", book.url)
        if md5_m and self.secret_key:
            try:
                api_url = (
                    f"{mirror}/dyn/api/fast_download.json?"
                    + urllib.parse.urlencode({"md5": md5_m.group(1), "key": self.secret_key})
                )
                data = get_json(opener, api_url, timeout=15)
                if data.get("download_url"):
                    return [data["download_url"]]
            except (urllib.error.URLError, TimeoutError, ValueError):
                pass

        html = get_text(opener, book.url, timeout=20)
        if "Verify email to continue" in html:
            raise AuthRequiredError(
                f"Account {self.email or '(unknown)'} must verify its email before downloading from {mirror}."
            )
        if "Log in to access downloads" in html and "/account" in html:
            raise AuthRequiredError(
                f"Login required to download from {mirror}. Set ANNAS_EMAIL/ANNAS_PASSWORD or ANNAS_SECRET_KEY."
            )
        if "Unlock fast downloads" in html and "/donate?src=book_download" in html:
            raise AuthRequiredError(
                f"{mirror} requires a paid/donor membership for downloads (no free download links on this page)."
            )

        urls: list[str] = []
        for m in re.finditer(
            r'<a[^>]*class=["\'][^"\']*archive-download-[^"\']*["\'][^>]*href=["\']([^"\']+)["\']',
            html,
        ):
            href = urllib.parse.urljoin(mirror, unescape(m.group(1)))
            if "/account" not in href and "/donate" not in href and href not in urls:
                urls.append(href)

        # Also check slow_download / direct libgen / ipfs links
        for m in re.finditer(
            r'href=["\']([^"\']*(?:slow_download|fast_download|get\.php|download\.php|ipfs)[^"\']*)["\']',
            html,
            re.IGNORECASE,
        ):
            href = urllib.parse.urljoin(mirror, unescape(m.group(1)))
            if href not in urls:
                urls.append(href)

        return urls

    def get_opener_for_book(self, book: BookResult) -> urllib.request.OpenerDirector:
        mirror = book.extra.get("mirror") or self.mirrors[0]
        self._ensure_auth(mirror)
        return self._opener_for(mirror)

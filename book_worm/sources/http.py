"""Shared HTTP helpers using Python stdlib."""

import http.cookiejar
import json
from pathlib import Path
import urllib.error
import urllib.parse
import urllib.request

DEFAULT_UA = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)


def make_opener() -> urllib.request.OpenerDirector:
    cj = http.cookiejar.CookieJar()
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
    opener.addheaders = [("User-Agent", DEFAULT_UA)]
    return opener


def get_text(
    opener: urllib.request.OpenerDirector,
    url: str,
    timeout: int = 20,
) -> str:
    with opener.open(url, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="replace")


def get_json(
    opener: urllib.request.OpenerDirector,
    url: str,
    timeout: int = 20,
) -> dict:
    return json.loads(get_text(opener, url, timeout=timeout))


def download_to_file(
    opener: urllib.request.OpenerDirector,
    url: str,
    dest: Path,
    timeout: int = 60,
) -> tuple[bool, str]:
    """Stream URL to dest. Returns (ok, content_type_or_error)."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(url)
    try:
        with opener.open(req, timeout=timeout) as resp:
            ctype = resp.headers.get("Content-Type", "")
            # Guard against downloading an HTML login/error page as an ebook
            if "text/html" in ctype.lower():
                return False, f"unexpected text/html response from {url}"
            with dest.open("wb") as f:
                while True:
                    chunk = resp.read(65536)
                    if not chunk:
                        break
                    f.write(chunk)
        return True, ctype
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        if dest.exists():
            dest.unlink(missing_ok=True)
        return False, str(exc)

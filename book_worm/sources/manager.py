"""Search ranking and multi-source fallback coordinator."""

import re

from book_worm.config import Config
from book_worm.models import BookResult, format_rank
from book_worm.sources.annas import AnnasArchiveSource
from book_worm.sources.fallbacks import GutendexSource, OpdsSource, OpenLibrarySource
from book_worm.sources.libgen import LibGenSource


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()


def score_result(book: BookResult, query_title: str, query_author: str = "") -> tuple:
    """Lower tuple = better match. Ranks title/author relevance first, then Kindle format."""
    qt = _norm(query_title)
    bt = _norm(book.title)
    title_exact = 0 if bt == qt else (1 if qt and qt in bt else 2)

    qa = _norm(query_author)
    ba = _norm(book.author)
    if not qa:
        author_miss = 0
    else:
        author_tokens = [t for t in qa.split() if len(t) > 1]
        author_miss = 0 if all(t in ba for t in author_tokens) else 1

    # Prefer free-downloadable sources (LibGen / open catalogs) before paywalled mirrors when no secret_key
    source_tier = 0 if not book.source.startswith("annas-archive") else 1
    return (author_miss, title_exact, format_rank(book.fmt), source_tier)


class SourceManager:
    """Coordinates search and downloads across Anna's Archive and fallback sources."""

    def __init__(self, config: Config) -> None:
        self.config = config
        self.annas = AnnasArchiveSource(
            mirrors=config.annas_mirrors,
            email=config.annas_email,
            password=config.annas_password,
            secret_key=config.annas_secret_key,
        )
        self.libgen = LibGenSource(mirrors=config.libgen_mirrors)
        self.fallbacks: list = [
            self.libgen,
            GutendexSource(),
            OpenLibrarySource(),
            *(OpdsSource(url, name=f"opds:{i}") for i, url in enumerate(config.opds_urls, 1)),
        ]

    def search(
        self,
        title: str,
        author: str = "",
        lang: str = "en",
        include_fallbacks: bool = True,
        preferred_format: str = "",
    ) -> list[BookResult]:
        query = f"{title} {author}".strip()
        results: list[BookResult] = self.annas.search(title, lang=lang)
        if not results and author:
            results = self.annas.search(query, lang=lang)

        if include_fallbacks:
            for src in self.fallbacks:
                results.extend(src.search(query, lang=lang))

        results = [r for r in results if r.is_supported_format]
        if preferred_format:
            want = preferred_format.lower().strip().lstrip(".")
            results = [r for r in results if r.fmt.lower() == want]
        results.sort(key=lambda r: score_result(r, title, author))
        return results

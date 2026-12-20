"""Data models and format ranking constants for book-worm."""

from dataclasses import dataclass, field
from pathlib import Path

# Kindle-compatible ebook formats first; PDF only as last resort.
FORMAT_PRIORITY: tuple[str, ...] = ("epub", "azw3", "mobi", "kf8", "pdf")


def format_rank(fmt: str) -> int:
    """Return lower rank for preferred Kindle formats (0 = best)."""
    norm = fmt.lower().strip().lstrip(".")
    try:
        return FORMAT_PRIORITY.index(norm)
    except ValueError:
        return len(FORMAT_PRIORITY)


@dataclass
class BookResult:
    """A candidate book returned by a search source."""

    title: str
    author: str
    fmt: str
    source: str
    url: str
    language: str = "en"
    size: str = ""
    cover_url: str | None = None
    download_urls: list[str] = field(default_factory=list)
    extra: dict[str, str] = field(default_factory=dict)

    @property
    def is_supported_format(self) -> bool:
        return self.fmt.lower().strip().lstrip(".") in FORMAT_PRIORITY


@dataclass
class VerificationResult:
    """Result of validating a downloaded book file."""

    ok: bool
    fmt: str
    reason: str
    has_cover: bool = False


@dataclass
class ProcessReport:
    """End-to-end outcome for a single requested book."""

    query_title: str
    query_author: str
    status: str  # "sent", "downloaded", "auth_required", "not_found", "failed"
    file_path: Path | None = None
    source: str | None = None
    fmt: str | None = None
    message: str = ""

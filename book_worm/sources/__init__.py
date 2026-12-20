"""Ebook source adapters."""

from book_worm.sources.annas import AnnasArchiveSource, AuthRequiredError
from book_worm.sources.manager import SourceManager

__all__ = ["AnnasArchiveSource", "AuthRequiredError", "SourceManager"]

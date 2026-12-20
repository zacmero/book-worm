"""Filename formatting: Book Title - Author.<ext>."""

from pathlib import Path
import re

INVALID_CHARS = re.compile(r'[\\/:*?"<>|\x00-\x1f]+')


def sanitize_part(text: str) -> str:
    cleaned = INVALID_CHARS.sub(" ", text).strip()
    return re.sub(r"\s+", " ", cleaned) or "Unknown"


def format_book_filename(title: str, author: str, ext: str) -> str:
    """Format strictly as 'Book Title - Author.<ext>'."""
    safe_title = sanitize_part(title)
    safe_author = sanitize_part(author)
    clean_ext = ext.lower().strip().lstrip(".")
    return f"{safe_title} - {safe_author}.{clean_ext}"


def rename_to_standard(path: Path, title: str, author: str) -> Path:
    """Rename an existing book file in-place to 'Book Title - Author.<ext>'."""
    target = path.with_name(format_book_filename(title, author, path.suffix))
    if target == path:
        return path
    path.replace(target)
    return target

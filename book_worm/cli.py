"""CLI entry point for book-worm."""

import argparse
from pathlib import Path
import sys

from book_worm.config import Config
from book_worm.cover import embed_cover_in_epub, fetch_cover_bytes
from book_worm.kindle import send_to_kindle
from book_worm.models import BookResult, ProcessReport
from book_worm.naming import format_book_filename
from book_worm.presets import SERIES_PRESETS
from book_worm.sources import AuthRequiredError, SourceManager
from book_worm.sources.http import download_to_file, make_opener
from book_worm.verify import verify_book


def _load_books_file(path: Path) -> list[tuple[str, str]]:
    """Parse lines of 'Book Title - Author' or 'Book Title' from a text file."""
    books: list[tuple[str, str]] = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if " - " in line:
            t, a = line.split(" - ", 1)
            books.append((t.strip(), a.strip()))
        else:
            books.append((line, ""))
    return books


def process_book(
    title: str,
    author: str,
    lang: str,
    config: Config,
    manager: SourceManager,
    send: bool = False,
    preferred_format: str = "",
) -> ProcessReport:
    candidates = manager.search(
        title,
        author=author,
        lang=lang,
        preferred_format=preferred_format,
    )
    if not candidates:
        return ProcessReport(
            query_title=title,
            query_author=author,
            status="not_found",
            message="No matching candidates found across Anna's Archive or fallbacks.",
        )

    last_err = ""
    for book in candidates[:8]:
        dl_urls = list(book.download_urls)
        opener = make_opener()
        if book.source.startswith("annas-archive"):
            try:
                dl_urls = manager.annas.resolve_downloads(book)
                opener = manager.annas.get_opener_for_book(book)
            except AuthRequiredError as exc:
                last_err = str(exc)
                continue
        elif book.source.startswith("libgen"):
            dl_urls = manager.libgen.resolve_downloads(book)
            opener = manager.libgen.opener

        if not dl_urls:
            continue

        dest = config.download_dir / format_book_filename(title, author or book.author, book.fmt)
        for dl_url in dl_urls:
            ok, info = download_to_file(opener, dl_url, dest)
            if not ok:
                last_err = info
                continue

            ver = verify_book(dest)
            if not ver.ok:
                dest.unlink(missing_ok=True)
                last_err = f"verification failed ({ver.reason})"
                continue

            if ver.fmt == "epub" and not ver.has_cover:
                cover = fetch_cover_bytes(title, author or book.author, cover_url=book.cover_url)
                if cover:
                    embed_cover_in_epub(dest, *cover)

            if send:
                try:
                    send_to_kindle(
                        file_path=dest,
                        sender_email=config.smtp_user,
                        kindle_email=config.kindle_email,
                        smtp_host=config.smtp_host,
                        smtp_port=config.smtp_port,
                        smtp_user=config.smtp_user,
                        smtp_password=config.smtp_password,
                    )
                    return ProcessReport(
                        query_title=title,
                        query_author=author,
                        status="sent",
                        file_path=dest,
                        source=book.source,
                        fmt=book.fmt,
                        message=f"Sent to {config.kindle_email}",
                    )
                except ValueError as exc:
                    return ProcessReport(
                        query_title=title,
                        query_author=author,
                        status="downloaded",
                        file_path=dest,
                        source=book.source,
                        fmt=book.fmt,
                        message=f"Downloaded & verified ({ver.reason}); not sent: {exc}",
                    )

            return ProcessReport(
                query_title=title,
                query_author=author,
                status="downloaded",
                file_path=dest,
                source=book.source,
                fmt=book.fmt,
                message=ver.reason,
            )

    status = "auth_required" if "verify" in last_err.lower() or "login" in last_err.lower() else "failed"
    return ProcessReport(
        query_title=title,
        query_author=author,
        status=status,
        message=last_err or "All candidate downloads failed.",
    )


def _print_candidates(results: list[BookResult], limit: int = 10) -> None:
    if not results:
        print("No results found.")
        return
    for idx, r in enumerate(results[:limit], 1):
        size_part = f" ({r.size})" if r.size else ""
        print(f"{idx:2d}. [{r.fmt.upper()}{size_part}] {r.title} - {r.author} | {r.source}")
        print(f"    {r.url}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="book-worm")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_search = sub.add_parser("search", help="Search for a book across sources")
    p_search.add_argument("title")
    p_search.add_argument("--author", default="")
    p_search.add_argument("--lang", default="en")
    p_search.add_argument("--format", dest="fmt", default="", help="Filter by format (epub, azw3, mobi, pdf)")
    p_search.add_argument("--limit", type=int, default=10)

    p_get = sub.add_parser("get", help="Download, verify, cover-tag, and optionally send a book")
    p_get.add_argument("title")
    p_get.add_argument("--author", default="")
    p_get.add_argument("--lang", default="en")
    p_get.add_argument("--format", dest="fmt", default="", help="Require format (epub, azw3, mobi, pdf)")
    p_get.add_argument("--send", action="store_true")

    p_series = sub.add_parser("series", help="Download/test a series preset or a books text file")
    p_series.add_argument("name", nargs="?", default="", help=f"Preset name ({', '.join(SERIES_PRESETS)})")
    p_series.add_argument("--file", type=Path, help="Text file with 'Book Title - Author' lines")
    p_series.add_argument("--lang", default="en")
    p_series.add_argument("--format", dest="fmt", default="", help="Require format (epub, azw3, mobi, pdf)")
    p_series.add_argument("--send", action="store_true")
    p_series.add_argument("--search-only", action="store_true")

    p_verify = sub.add_parser("verify", help="Verify an existing ebook file")
    p_verify.add_argument("file", type=Path)

    p_send = sub.add_parser("send", help="Send an existing ebook file to Kindle")
    p_send.add_argument("file", type=Path)

    p_cover = sub.add_parser("fix-cover", help="Fetch and replace cover image in an EPUB")
    p_cover.add_argument("file", type=Path)
    p_cover.add_argument("--title", required=True)
    p_cover.add_argument("--author", default="")
    p_cover.add_argument("--send", action="store_true")

    args = parser.parse_args(argv)
    config = Config.load()
    manager = SourceManager(config)

    if args.cmd == "search":
        results = manager.search(
            args.title,
            author=args.author,
            lang=args.lang,
            preferred_format=args.fmt,
        )
        _print_candidates(results, limit=args.limit)
        return 0

    if args.cmd == "get":
        rep = process_book(
            args.title,
            args.author,
            args.lang,
            config,
            manager,
            send=args.send,
            preferred_format=args.fmt,
        )
        print(f"[{rep.status}] {rep.query_title} - {rep.query_author}: {rep.message}")
        return 0 if rep.status in ("downloaded", "sent") else 1

    if args.cmd == "series":
        if args.file:
            books = _load_books_file(args.file)
        elif args.name in SERIES_PRESETS:
            books = list(SERIES_PRESETS[args.name])
        else:
            print(f"Specify a preset ({', '.join(SERIES_PRESETS)}) or --file <path>", file=sys.stderr)
            return 2
        exit_code = 0
        for title, author in books:
            if args.search_only:
                res = manager.search(
                    title,
                    author=author,
                    lang=args.lang,
                    preferred_format=args.fmt,
                )
                top = res[0] if res else None
                if top:
                    print(f"[OK] {title} - {author} -> [{top.fmt.upper()}] {top.source} | {top.url}")
                else:
                    print(f"[MISS] {title} - {author}")
                    exit_code = 1
            else:
                rep = process_book(
                    title,
                    author,
                    args.lang,
                    config,
                    manager,
                    send=args.send,
                    preferred_format=args.fmt,
                )
                print(f"[{rep.status}] {title} - {author}: {rep.message}")
                if rep.status not in ("downloaded", "sent"):
                    exit_code = 1
        return exit_code

    if args.cmd == "verify":
        ver = verify_book(args.file)
        print(f"ok={ver.ok} fmt={ver.fmt} has_cover={ver.has_cover} reason={ver.reason}")
        return 0 if ver.ok else 1

    if args.cmd == "send":
        send_to_kindle(
            file_path=args.file,
            sender_email=config.smtp_user,
            kindle_email=config.kindle_email,
            smtp_host=config.smtp_host,
            smtp_port=config.smtp_port,
            smtp_user=config.smtp_user,
            smtp_password=config.smtp_password,
        )
        print(f"Sent {args.file} to {config.kindle_email}")
        return 0

    if args.cmd == "fix-cover":
        cover = fetch_cover_bytes(args.title, args.author)
        if not cover:
            print(f"Could not find cover for {args.title}", file=sys.stderr)
            return 1
        if not embed_cover_in_epub(args.file, *cover, replace_existing=True):
            print(f"Failed to embed cover into {args.file}", file=sys.stderr)
            return 1
        ver = verify_book(args.file)
        print(f"Updated cover in {args.file} (ok={ver.ok}, has_cover={ver.has_cover})")
        if args.send:
            send_to_kindle(
                file_path=args.file,
                sender_email=config.smtp_user,
                kindle_email=config.kindle_email,
                smtp_host=config.smtp_host,
                smtp_port=config.smtp_port,
                smtp_user=config.smtp_user,
                smtp_password=config.smtp_password,
            )
            print(f"Sent {args.file} to {config.kindle_email}")
        return 0 if ver.ok else 1

    return 1


if __name__ == "__main__":
    sys.exit(main())

# book-worm

Search, download, verify, cover-tag, rename (`Book Title - Author.<ext>`), and email ebooks to Kindle from the command line.

Built with **Python 3.10+ standard library only** (zero third-party runtime dependencies).

---

## Quick Start

1. Copy `.env.example` to `.env` and fill in your credentials:

```bash
cp .env.example .env
```

Key `.env` variables:
- `KINDLE_EMAIL`: target Kindle address (e.g. `manuel_melo81_ytbyqv@kindle.com`)
- `SMTP_HOST` / `SMTP_PORT` / `SMTP_USER`: sender SMTP settings (default: `smtp.gmail.com` / `587` / `z4cmero@gmail.com`)
- `SMTP_PASSWORD` (or `PASS`): 16-character Google App Password (requires 2-Step Verification; sender email must be in Amazon's *Approved Personal Document E-mail List*)
- `ANNAS_MIRRORS`: comma-separated Anna's Archive mirrors (default: `https://annas-archive.is`)
- `ANNAS_EMAIL` / `ANNAS_PASSWORD` / `ANNAS_SECRET_KEY`: optional Anna's Archive credentials
- `LIBGEN_MIRRORS`: comma-separated LibGen mirrors (default: `https://libgen.bz,https://libgen.vg`)
- `OPDS_URLS`: optional comma-separated OPDS Atom feed URLs
- `DOWNLOAD_DIR`: output directory (default: `./downloads`)

2. Run directly with `python3 -m book_worm.cli` (or install editable with `pip install -e .` to use `book-worm`).

---

## CLI Usage

```bash
# Search across all sources & rank by format (EPUB > AZW3 > MOBI > KF8 > PDF)
python3 -m book_worm.cli search "The Player of Games" --author "Iain M. Banks" --lang en

# Filter to a specific format (e.g. pdf, mobi, azw3, epub)
python3 -m book_worm.cli get "Use of Weapons" --author "Iain M. Banks" --format mobi --send

# Download, verify, embed cover if missing, rename, and send to Kindle
python3 -m book_worm.cli get "Use of Weapons" --author "Iain M. Banks" --lang en --send

# Download only (no email)
python3 -m book_worm.cli get "Excession" --author "Iain M. Banks"

# Batch process a preset (culture) or any text file of "Book Title - Author" lines
python3 -m book_worm.cli series culture --lang en --send
python3 -m book_worm.cli series --file my_books.txt --format epub --send
python3 -m book_worm.cli series culture --search-only

# Verify an existing ebook file
python3 -m book_worm.cli verify "downloads/Matter - Iain M. Banks.epub"

# Replace/fix an existing EPUB's cover from Open Library and optionally re-send
python3 -m book_worm.cli fix-cover "downloads/Matter - Iain M. Banks.epub" --title "Matter" --author "Iain M. Banks" --send

# Send an already-downloaded file to Kindle
python3 -m book_worm.cli send "downloads/Excession - Iain M. Banks.epub"
```

---

## Architecture

```
book_worm/
├── cli.py          # CLI commands & end-to-end process_book() pipeline
├── config.py       # .env + environment variable loader
├── models.py       # BookResult, VerificationResult, ProcessReport, FORMAT_PRIORITY
├── naming.py       # Sanitizes filenames to "Book Title - Author.<ext>"
├── verify.py       # Structural validation (EPUB ZIP/OPF/manifest, PDF header/EOF, MOBI/AZW3)
├── cover.py        # Cover lookup (book page / Open Library) & EPUB OPF/ZIP embedding/replacement
├── kindle.py       # STARTTLS SMTP attachment delivery to Kindle
└── sources/
    ├── http.py     # Shared stdlib HTTP/cookie-jar helpers & HTML-guard downloader
    ├── annas.py    # Anna's Archive mirror search, login, and download/paywall detection
    ├── libgen.py   # LibGen mirror search (index.php) & direct download resolver (ads.php -> get.php)
    ├── fallbacks.py# Public-domain & catalog fallbacks: Gutendex, Open Library/IA, generic OPDS
    └── manager.py  # Multi-source search aggregator, deduplication, and relevance/format ranker
```

---

## Sources, Format Priority & Fallbacks

1. **Format Priority:** `epub` → `azw3` → `mobi` → `kf8` → `pdf` (PDF is only chosen if no ebook format is available).
2. **Source & Fallback Chain (`SourceManager`):**
   - **LibGen Mirrors (`LibGenSource`):** Queries `LIBGEN_MIRRORS` (`libgen.bz`, falling back to `libgen.vg`), parses edition rows, filters by language, and resolves `ads.php` → `get.php` direct downloads + covers.
   - **Anna's Archive (`AnnasArchiveSource`):** Queries `ANNAS_MIRRORS` (`annas-archive.is`), supports `/account/email-login` and `/dyn/api/fast_download.json` (if `ANNAS_SECRET_KEY` is provided), and cleanly reports paywall/login gates (`AuthRequiredError`) so the pipeline falls through to free mirrors.
   - **Open/Public-Domain Fallbacks:**
     - `GutendexSource` (Project Gutenberg JSON API)
     - `OpenLibrarySource` (Open Library + Internet Archive public scans)
     - `OpdsSource` (any Atom/OPDS 1.x catalogs configured in `OPDS_URLS`)
3. **Integrity & Cover Pipeline:**
   - Every download rejects unexpected `text/html` error/login pages before saving.
   - `verify_book()` checks EPUB ZIP integrity, `mimetype`, `META-INF/container.xml`, and OPF manifest; PDF `%PDF-` / `%%EOF`; MOBI/AZW3 `BOOKMOBI` / `TPZ` signatures.
   - If an EPUB lacks a cover (or via `fix-cover`), `cover.py` fetches a JPEG/PNG/WEBP cover from Open Library and writes it into the EPUB preserving uncompressed `mimetype` first in the ZIP.

---

## Tests

```bash
python3 -m unittest discover -s tests -v
```

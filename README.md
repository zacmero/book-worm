# book-worm

Search, download, verify, cover-tag, rename (`Book Title - Author.<ext>`), and email ebooks to Kindle from the command line.

Built with **Python 3.10+ standard library only** (zero third-party runtime dependencies).

---

## Cheat Sheet (Quick Commands)

```bash
# 1. Search for a book across all sources (ranked: EPUB > AZW3 > MOBI > KF8 > PDF)
python3 -m book_worm.cli search "The Player of Games" --author "Iain M. Banks" --lang en

# 2. Download, verify, auto-cover, rename ("Book Title - Author.<ext>"), and send to Kindle
python3 -m book_worm.cli get "The Player of Games" --author "Iain M. Banks" --lang en --send

# 3. Download only (without emailing to Kindle)
python3 -m book_worm.cli get "Excession" --author "Iain M. Banks"

# 4. Request a specific file format (epub, azw3, mobi, kf8, pdf)
python3 -m book_worm.cli get "Use of Weapons" --author "Iain M. Banks" --format mobi --send
python3 -m book_worm.cli search "Excession" --format pdf

# 5. Batch download/send from a text file ("Book Title - Author", one per line)
python3 -m book_worm.cli series --file my_books.txt --lang en --send

# 6. Batch download/send a built-in preset (e.g. culture)
python3 -m book_worm.cli series culture --lang en --send
python3 -m book_worm.cli series culture --search-only

# 7. Fix or replace a missing/bad cover in an EPUB (fetches from Open Library) & re-send
python3 -m book_worm.cli fix-cover "downloads/Matter - Iain M. Banks.epub" --title "Matter" --author "Iain M. Banks" --send

# 8. Verify an existing ebook file (integrity + formatting + cover check)
python3 -m book_worm.cli verify "downloads/Matter - Iain M. Banks.epub"

# 9. Send an already-downloaded file to Kindle
python3 -m book_worm.cli send "downloads/Excession - Iain M. Banks.epub"
```

---

## Setup & Configuration

1. Copy `.env.example` to `.env` and fill in your credentials:

```bash
cp .env.example .env
```

2. Configure `.env`:
- `KINDLE_EMAIL`: target Kindle address (e.g. `manuel_melo81_ytbyqv@kindle.com`)
- `SMTP_HOST` / `SMTP_PORT` / `SMTP_USER`: sender SMTP settings (default: `smtp.gmail.com` / `587` / `z4cmero@gmail.com`)
- `SMTP_PASSWORD` (or `PASS`): 16-character Google App Password (requires 2-Step Verification; sender email must be in Amazon's *Approved Personal Document E-mail List*)
- `LIBGEN_MIRRORS`: comma-separated LibGen mirrors (default: `https://libgen.bz,https://libgen.vg`)
- `ANNAS_MIRRORS`: comma-separated Anna's Archive mirrors (default: `https://annas-archive.is`)
- `ANNAS_EMAIL` / `ANNAS_PASSWORD` / `ANNAS_SECRET_KEY`: optional Anna's Archive credentials
- `OPDS_URLS`: optional comma-separated OPDS Atom feed URLs
- `DOWNLOAD_DIR`: output directory (default: `./downloads`)

3. Optional editable install so you can run `book-worm` directly instead of `python3 -m book_worm.cli`:

```bash
pip install -e .
```

---

## Architecture

```
book_worm/
├── cli.py          # CLI commands & end-to-end process_book() pipeline
├── config.py       # .env + environment variable loader
├── models.py       # BookResult, VerificationResult, ProcessReport, FORMAT_PRIORITY
├── presets.py      # Optional series presets (separate from CLI logic)
├── naming.py       # Sanitizes filenames to "Book Title - Author.<ext>"
├── verify.py       # Structural & text-wrap validation (EPUB, PDF, MOBI/AZW3)
├── cover.py        # Cover lookup (book page / Open Library) & EPUB OPF/ZIP embedding/replacement
├── kindle.py       # STARTTLS SMTP attachment delivery to Kindle
└── sources/
    ├── http.py     # Shared stdlib HTTP/cookie-jar helpers & HTML-guard downloader
    ├── libgen.py   # LibGen mirror search (index.php) & direct download resolver (ads.php -> get.php)
    ├── annas.py    # Anna's Archive mirror search, login, and download/paywall detection
    ├── fallbacks.py# Public-domain & catalog fallbacks: Gutendex, Open Library/IA, generic OPDS
    └── manager.py  # Multi-source search aggregator, format filtering, and relevance/format ranker
```

---

## Sources, Format Priority & Fallbacks

1. **Format Priority:** `epub` → `azw3` → `mobi` → `kf8` → `pdf` (PDF is only chosen if no ebook format is available, unless overridden with `--format`).
2. **Source & Fallback Chain (`SourceManager`):**
   - **LibGen Mirrors (`LibGenSource`):** Queries `LIBGEN_MIRRORS` (`libgen.bz`, falling back to `libgen.vg`), parses edition rows, filters by language, and resolves `ads.php` → `get.php` direct downloads + covers.
   - **Anna's Archive (`AnnasArchiveSource`):** Queries `ANNAS_MIRRORS` (`annas-archive.is`), supports `/account/email-login` and `/dyn/api/fast_download.json` (if `ANNAS_SECRET_KEY` is provided), and cleanly reports paywall/login gates (`AuthRequiredError`) so the pipeline falls through to free mirrors.
   - **Open/Public-Domain Fallbacks:**
     - `GutendexSource` (Project Gutenberg JSON API)
     - `OpenLibrarySource` (Open Library + Internet Archive public scans)
     - `OpdsSource` (any Atom/OPDS 1.x catalogs configured in `OPDS_URLS`)
3. **Verification & Cover Pipeline ([verify.py](book_worm/verify.py), [cover.py](book_worm/cover.py)):**
   - Rejects unexpected `text/html` error/login pages before saving.
   - **EPUB checks:** valid ZIP (`testzip() is None`), exact `application/epub+zip` mimetype, valid `META-INF/container.xml` & `.opf` XML, non-empty manifest, broken hard-line-wrap detection, and cover presence check.
   - **PDF checks:** `%PDF-` header, `%%EOF` trailer, minimum file size.
   - **MOBI / AZW3 / KF8 checks:** `BOOKMOBI` or `TPZ` binary signature, minimum file size.
   - **Covers:** If an EPUB lacks a cover (or via `fix-cover`), `cover.py` fetches a JPEG/PNG/WEBP cover from Open Library and embeds/replaces it cleanly while keeping `mimetype` uncompressed first in the ZIP.

---

## Tests

```bash
python3 -m unittest discover -s tests -v
```

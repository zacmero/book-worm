"""Ebook file integrity verification (EPUB, PDF, MOBI/AZW3)."""

from pathlib import Path
import re
import xml.etree.ElementTree as ET
import zipfile

from book_worm.models import VerificationResult

MIN_FILE_BYTES = 1024
MAX_BAD_WRAP_RATIO = 0.35


def verify_book(path: Path) -> VerificationResult:
    """Verify that a downloaded ebook file is structurally valid and non-corrupt."""
    if not path.is_file():
        return VerificationResult(ok=False, fmt="", reason="file does not exist")
    size = path.stat().st_size
    if size < MIN_FILE_BYTES:
        return VerificationResult(ok=False, fmt="", reason=f"file too small ({size} bytes)")

    ext = path.suffix.lower().lstrip(".")
    if ext == "epub":
        return _verify_epub(path)
    if ext == "pdf":
        return _verify_pdf(path)
    if ext in ("mobi", "azw3", "kf8"):
        return _verify_mobi(path, ext)
    return VerificationResult(ok=False, fmt=ext, reason=f"unsupported format: {ext}")


def _verify_epub(path: Path) -> VerificationResult:
    try:
        with zipfile.ZipFile(path, "r") as zf:
            bad = zf.testzip()
            if bad is not None:
                return VerificationResult(ok=False, fmt="epub", reason=f"corrupt zip entry: {bad}")

            names = set(zf.namelist())
            if "mimetype" not in names:
                return VerificationResult(ok=False, fmt="epub", reason="missing mimetype entry")
            if zf.read("mimetype").decode("ascii", errors="ignore").strip() != "application/epub+zip":
                return VerificationResult(ok=False, fmt="epub", reason="invalid epub mimetype")

            if "META-INF/container.xml" not in names:
                return VerificationResult(ok=False, fmt="epub", reason="missing META-INF/container.xml")

            container = ET.fromstring(zf.read("META-INF/container.xml"))
            rootfile = container.find(".//{*}rootfile")
            if rootfile is None or "full-path" not in rootfile.attrib:
                return VerificationResult(ok=False, fmt="epub", reason="missing OPF rootfile in container.xml")

            opf_path = rootfile.attrib["full-path"]
            if opf_path not in names:
                return VerificationResult(ok=False, fmt="epub", reason=f"missing OPF file: {opf_path}")

            opf = ET.fromstring(zf.read(opf_path))
            opf_dir = opf_path.rsplit("/", 1)[0] + "/" if "/" in opf_path else ""
            has_cover = _opf_has_cover(opf, names, opf_dir)

            # Ensure at least one spine/manifest item exists
            items = opf.findall(".//{*}manifest/{*}item")
            if not items:
                return VerificationResult(ok=False, fmt="epub", reason="empty OPF manifest")

            wrap_ratio = _epub_bad_wrap_ratio(zf)
            if wrap_ratio > MAX_BAD_WRAP_RATIO:
                return VerificationResult(
                    ok=False,
                    fmt="epub",
                    reason=f"broken line-wrapping detected ({wrap_ratio:.0%} mid-sentence paragraph breaks)",
                    has_cover=has_cover,
                )

            return VerificationResult(ok=True, fmt="epub", reason="valid epub", has_cover=has_cover)
    except (zipfile.BadZipFile, ET.ParseError, KeyError, OSError) as exc:
        return VerificationResult(ok=False, fmt="epub", reason=f"epub error: {exc}")


def _epub_bad_wrap_ratio(zf: zipfile.ZipFile) -> float:
    """Detect PDF/TXT hard-wrapped conversions where most <p> tags end mid-sentence."""
    total = 0
    bad = 0
    for name in zf.namelist():
        if not name.lower().endswith((".html", ".xhtml", ".htm")):
            continue
        raw = zf.read(name).decode("utf-8", errors="ignore")
        for p in re.findall(r"<p[^>]*>(.*?)</p>", raw, re.S | re.IGNORECASE):
            txt = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", p)).strip()
            if len(txt) < 35:
                continue
            total += 1
            if re.search(r"[a-zA-Z,]\s*$", txt):
                bad += 1
    if total < 50:
        return 0.0
    return bad / total


def _opf_has_cover(opf: ET.Element, names: set[str], opf_dir: str) -> bool:
    for item in opf.findall(".//{*}manifest/{*}item"):
        props = item.attrib.get("properties", "")
        if "cover-image" in props.split():
            href = item.attrib.get("href", "")
            if (opf_dir + href) in names or href in names:
                return True
    for meta in opf.findall(".//{*}metadata/{*}meta"):
        if meta.attrib.get("name") == "cover" and meta.attrib.get("content"):
            cid = meta.attrib["content"]
            for item in opf.findall(".//{*}manifest/{*}item"):
                if item.attrib.get("id") == cid:
                    href = item.attrib.get("href", "")
                    if (opf_dir + href) in names or href in names:
                        return True
    return False


def _verify_pdf(path: Path) -> VerificationResult:
    try:
        with path.open("rb") as f:
            head = f.read(16)
            f.seek(max(0, path.stat().st_size - 2048))
            tail = f.read()
        if not head.startswith(b"%PDF-"):
            return VerificationResult(ok=False, fmt="pdf", reason="missing %PDF- header")
        if b"%%EOF" not in tail:
            return VerificationResult(ok=False, fmt="pdf", reason="missing %%EOF trailer")
        return VerificationResult(ok=True, fmt="pdf", reason="valid pdf", has_cover=True)
    except OSError as exc:
        return VerificationResult(ok=False, fmt="pdf", reason=f"pdf error: {exc}")


def _verify_mobi(path: Path, ext: str) -> VerificationResult:
    try:
        with path.open("rb") as f:
            header = f.read(128)
        if len(header) < 68:
            return VerificationResult(ok=False, fmt=ext, reason="truncated header")
        if b"BOOKMOBI" in header or header.startswith(b"TPZ"):
            return VerificationResult(ok=True, fmt=ext, reason=f"valid {ext}", has_cover=True)
        return VerificationResult(ok=False, fmt=ext, reason=f"missing BOOKMOBI/TPZ signature")
    except OSError as exc:
        return VerificationResult(ok=False, fmt=ext, reason=f"{ext} error: {exc}")

"""Cover lookup and EPUB thumbnail embedding."""

import json
from pathlib import Path
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
import zipfile

from book_worm.sources.http import make_opener

OPF_NS = "http://www.idpf.org/2007/opf"


def _detect_image_ext(data: bytes) -> tuple[str, str] | None:
    if data.startswith(b"\xff\xd8\xff"):
        return ("jpg", "image/jpeg")
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return ("png", "image/png")
    if data.startswith(b"RIFF") and data[8:12] == b"WEBP":
        return ("webp", "image/webp")
    return None


def fetch_cover_bytes(
    title: str,
    author: str = "",
    cover_url: str | None = None,
) -> tuple[bytes, str, str] | None:
    """Try candidate cover URL, then Open Library, returning (bytes, ext, mime) or None."""
    opener = make_opener()
    candidates: list[str] = []
    if cover_url:
        candidates.append(cover_url)

    # Open Library search for cover_i
    try:
        ol_url = "https://openlibrary.org/search.json?" + urllib.parse.urlencode(
            {"title": title, "author": author, "limit": 3}
        )
        with opener.open(ol_url, timeout=15) as r:
            data = json.loads(r.read().decode("utf-8", errors="replace"))
        for doc in data.get("docs", []):
            cid = doc.get("cover_i")
            if cid:
                candidates.append(f"https://covers.openlibrary.org/b/id/{cid}-L.jpg")
                break
    except (urllib.error.URLError, TimeoutError, ValueError):
        pass

    for url in candidates:
        try:
            with opener.open(url, timeout=15) as r:
                raw = r.read()
            detected = _detect_image_ext(raw)
            if detected and len(raw) > 1000:
                ext, mime = detected
                return raw, ext, mime
        except (urllib.error.URLError, TimeoutError):
            continue
    return None


def embed_cover_in_epub(
    epub_path: Path,
    cover_bytes: bytes,
    ext: str = "jpg",
    mime: str = "image/jpeg",
    replace_existing: bool = True,
) -> bool:
    """Embed or replace the cover image in an EPUB's OPF manifest & metadata."""
    tmp_path = epub_path.with_suffix(".tmp.epub")
    try:
        with zipfile.ZipFile(epub_path, "r") as zin:
            container = ET.fromstring(zin.read("META-INF/container.xml"))
            rootfile = container.find(".//{*}rootfile")
            if rootfile is None:
                return False
            opf_path = rootfile.attrib["full-path"]
            opf_dir = opf_path.rsplit("/", 1)[0] + "/" if "/" in opf_path else ""
            cover_href = f"cover.{ext}"
            cover_zip_path = f"{opf_dir}{cover_href}"

            ET.register_namespace("", OPF_NS)
            opf = ET.fromstring(zin.read(opf_path))

            manifest = opf.find(".//{*}manifest")
            metadata = opf.find(".//{*}metadata")
            if manifest is None or metadata is None:
                return False

            existing_cover_id = None
            for meta in metadata.findall(".//{*}meta"):
                if meta.attrib.get("name") == "cover" and meta.attrib.get("content"):
                    existing_cover_id = meta.attrib["content"]
                    break

            replaced = False
            if replace_existing:
                for item in manifest.findall(".//{*}item"):
                    props = item.attrib.get("properties", "")
                    if item.attrib.get("id") == existing_cover_id or "cover-image" in props.split():
                        cover_href = item.attrib.get("href", cover_href)
                        cover_zip_path = f"{opf_dir}{cover_href}"
                        item.set("media-type", mime)
                        if "cover-image" not in props.split():
                            item.set("properties", (props + " cover-image").strip())
                        replaced = True
                        break

            if not replaced:
                ET.SubElement(
                    manifest,
                    f"{{{OPF_NS}}}item",
                    {
                        "id": "book-worm-cover",
                        "href": cover_href,
                        "media-type": mime,
                        "properties": "cover-image",
                    },
                )
                ET.SubElement(
                    metadata,
                    f"{{{OPF_NS}}}meta",
                    {"name": "cover", "content": "book-worm-cover"},
                )

            new_opf = ET.tostring(opf, encoding="utf-8", xml_declaration=True)

            with zipfile.ZipFile(tmp_path, "w") as zout:
                # EPUB spec requires mimetype first and uncompressed
                if "mimetype" in zin.namelist():
                    zout.writestr(
                        "mimetype",
                        zin.read("mimetype"),
                        compress_type=zipfile.ZIP_STORED,
                    )
                for info in zin.infolist():
                    if info.filename in ("mimetype", opf_path, cover_zip_path):
                        continue
                    zout.writestr(info, zin.read(info.filename), compress_type=zipfile.ZIP_DEFLATED)
                zout.writestr(opf_path, new_opf, compress_type=zipfile.ZIP_DEFLATED)
                zout.writestr(cover_zip_path, cover_bytes, compress_type=zipfile.ZIP_DEFLATED)

        tmp_path.replace(epub_path)
        return True
    except (zipfile.BadZipFile, ET.ParseError, KeyError, OSError):
        tmp_path.unlink(missing_ok=True)
        return False

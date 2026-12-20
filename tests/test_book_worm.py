"""Unit tests for book-worm."""

from pathlib import Path
import tempfile
import unittest
import zipfile

from book_worm.cover import embed_cover_in_epub
from book_worm.models import BookResult
from book_worm.naming import format_book_filename
from book_worm.sources.annas import AnnasArchiveSource
from book_worm.sources.libgen import LibGenSource
from book_worm.sources.manager import score_result
from book_worm.verify import verify_book


def _make_minimal_epub(path: Path) -> None:
    container_xml = (
        '<?xml version="1.0"?>'
        '<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">'
        "<rootfiles>"
        '<rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/>'
        "</rootfiles>"
        "</container>"
    )
    opf_xml = (
        '<?xml version="1.0" encoding="utf-8"?>'
        '<package xmlns="http://www.idpf.org/2007/opf" version="3.0">'
        '<metadata xmlns:dc="http://purl.org/dc/elements/1.1/">'
        "<dc:title>Test Book</dc:title>"
        "</metadata>"
        "<manifest>"
        '<item id="chap1" href="chap1.xhtml" media-type="application/xhtml+xml"/>'
        "</manifest>"
        "<spine><itemref idref=\"chap1\"/></spine>"
        "</package>"
    )
    chap = "<html xmlns='http://www.w3.org/1999/xhtml'><body>" + ("x" * 1200) + "</body></html>"
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("mimetype", "application/epub+zip", compress_type=zipfile.ZIP_STORED)
        zf.writestr("META-INF/container.xml", container_xml)
        zf.writestr("OEBPS/content.opf", opf_xml)
        zf.writestr("OEBPS/chap1.xhtml", chap)


class TestBookWorm(unittest.TestCase):
    def test_naming_format(self) -> None:
        self.assertEqual(
            format_book_filename("The Player of Games", "Iain M. Banks", "epub"),
            "The Player of Games - Iain M. Banks.epub",
        )
        self.assertEqual(
            format_book_filename("Matter: A/Novel?", "Iain M. Banks", ".PDF"),
            "Matter A Novel - Iain M. Banks.pdf",
        )

    def test_format_ranking_prefers_ebook_over_pdf(self) -> None:
        pdf = BookResult("Excession", "Iain M. Banks", "pdf", "annas-archive (is)", "https://x/1")
        epub = BookResult("Excession", "Iain M. Banks", "epub", "annas-archive (is)", "https://x/2")
        mobi = BookResult("Excession", "Iain M. Banks", "mobi", "annas-archive (is)", "https://x/3")
        ranked = sorted([pdf, mobi, epub], key=lambda b: score_result(b, "Excession", "Iain M. Banks"))
        self.assertEqual([b.fmt for b in ranked], ["epub", "mobi", "pdf"])

    def test_epub_verify_and_embed_cover(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            epub = Path(td) / "test.epub"
            _make_minimal_epub(epub)
            res = verify_book(epub)
            self.assertTrue(res.ok, res.reason)
            self.assertFalse(res.has_cover)

            fake_jpg = b"\xff\xd8\xff\xe0" + (b"\x00" * 1500)
            self.assertTrue(embed_cover_in_epub(epub, fake_jpg, "jpg", "image/jpeg"))
            res2 = verify_book(epub)
            self.assertTrue(res2.ok, res2.reason)
            self.assertTrue(res2.has_cover)

    def test_epub_rejects_broken_line_wraps(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            epub = Path(td) / "wrapped.epub"
            _make_minimal_epub(epub)
            bad_chap = (
                "<html xmlns='http://www.w3.org/1999/xhtml'><body>"
                + "".join(
                    f"<p>Paragraph {i}: this line was hard wrapped in the middle of a sentence without</p>"
                    for i in range(80)
                )
                + "</body></html>"
            )
            with zipfile.ZipFile(epub, "r") as zin:
                entries = {n: zin.read(n) for n in zin.namelist()}
            entries["OEBPS/chap1.xhtml"] = bad_chap.encode("utf-8")
            with zipfile.ZipFile(epub, "w") as zout:
                zout.writestr("mimetype", entries["mimetype"], compress_type=zipfile.ZIP_STORED)
                for k, v in entries.items():
                    if k != "mimetype":
                        zout.writestr(k, v, compress_type=zipfile.ZIP_DEFLATED)
            res = verify_book(epub)
            self.assertFalse(res.ok)
            self.assertIn("broken line-wrapping", res.reason)

    def test_pdf_and_mobi_verify(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            pdf = Path(td) / "ok.pdf"
            pdf.write_bytes(b"%PDF-1.7\n" + (b"0" * 1200) + b"\n%%EOF\n")
            self.assertTrue(verify_book(pdf).ok)

            bad_pdf = Path(td) / "bad.pdf"
            bad_pdf.write_bytes(b"NOTPDF" + (b"0" * 1200))
            self.assertFalse(verify_book(bad_pdf).ok)

            mobi = Path(td) / "ok.mobi"
            mobi.write_bytes((b"\x00" * 60) + b"BOOKMOBI" + (b"\x00" * 1200))
            self.assertTrue(verify_book(mobi).ok)

    def test_annas_search_parser(self) -> None:
        sample = '''
        <a href="https://annas-archive.is/books/189264-the-player-of-games">
          <img src="https://isbncoverdb.com/images/book-cover-the-player-of-games.webp" />
          <div>The Player of Games</div>
          <div>Iain M. Banks · 2008 · EPUB · 600.5 KB · Books catalog</div>
        </a>
        '''
        src = AnnasArchiveSource(("https://annas-archive.is",))
        items = src._parse_search_html(sample, "https://annas-archive.is", "en")
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0].title, "The Player of Games")
        self.assertEqual(items[0].author, "Iain M. Banks")
        self.assertEqual(items[0].fmt, "epub")

    def test_libgen_search_parser(self) -> None:
        sample = '''
        <table><tr>
          <td><a href="edition.php?id=1981053">The Player of Games</a></td>
          <td>Iain M. Banks</td><td>Orbit</td><td>2008</td><td>English</td>
          <td>309</td><td>337 kB</td><td>epub</td>
          <td><a href="ads.php?md5=539b11239a6b5de834534bb9bcb31640">1</a></td>
        </tr></table>
        '''
        src = LibGenSource(("https://libgen.bz",))
        items = src._parse_search_html(sample, "https://libgen.bz", "en")
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0].title, "The Player of Games")
        self.assertEqual(items[0].fmt, "epub")
        self.assertEqual(items[0].extra["md5"], "539b11239a6b5de834534bb9bcb31640")


if __name__ == "__main__":
    unittest.main()

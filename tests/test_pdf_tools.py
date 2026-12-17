import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import pymupdf
from PIL import Image

import pdf_tools


def make_pdf(path: Path, pages: int = 3) -> Path:
    doc = pymupdf.open()
    for i in range(1, pages + 1):
        page = doc.new_page()
        page.insert_text((72, 72), f"Halaman {i} - contoh isi PDF", fontsize=16)
    doc.set_metadata({"title": "Contoh", "author": "PDFKu"})
    doc.save(str(path))
    doc.close()
    return path


class PdfToolsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.pdf = make_pdf(self.dir / "contoh.pdf", 3)
        self.pdf2 = make_pdf(self.dir / "contoh2.pdf", 2)

    def tearDown(self):
        self.tmp.cleanup()

    def test_merge_split_extract_rotate(self):
        merged = pdf_tools.merge_pdfs([self.pdf, self.pdf2], self.dir / "gabung.pdf")
        self.assertEqual(pdf_tools.pdf_info(merged)["pages"], 5)

        parts = pdf_tools.split_each_page(self.pdf, self.dir / "pisah")
        self.assertEqual(len(parts), 3)

        extracted = pdf_tools.extract_pages(self.pdf, self.dir / "ambil.pdf", "3,1")
        self.assertEqual(pdf_tools.pdf_info(extracted)["pages"], 2)

        rotated = pdf_tools.rotate_pdf(self.pdf, self.dir / "putar.pdf", 90)
        doc = pymupdf.open(str(rotated))
        self.assertEqual(doc[0].rotation, 90)
        doc.close()

    def test_convert_and_edit(self):
        images = pdf_tools.pdf_to_images(self.pdf, self.dir / "gambar", "jpg", 120)
        self.assertEqual(len(images), 3)
        self.assertTrue(all(p.exists() and p.stat().st_size > 0 for p in images))

        img = self.dir / "foto.png"
        Image.new("RGB", (800, 600), (220, 40, 40)).save(img)
        made = pdf_tools.images_to_pdf([img], self.dir / "dari-gambar.pdf")
        self.assertEqual(pdf_tools.pdf_info(made)["pages"], 1)

        text = pdf_tools.pdf_to_text(self.pdf, self.dir / "isi.txt")
        self.assertIn("Halaman 1", text.read_text(encoding="utf-8"))

        marked = pdf_tools.add_watermark(self.pdf, self.dir / "wm.pdf", "RAHASIA")
        numbered = pdf_tools.add_page_numbers(marked, self.dir / "nomor.pdf")
        compressed = pdf_tools.compress_pdf(numbered, self.dir / "kecil.pdf")
        self.assertEqual(pdf_tools.pdf_info(compressed)["pages"], 3)

    def test_protect_unlock(self):
        locked = pdf_tools.protect_pdf(self.pdf, self.dir / "terkunci.pdf", "rahasia123")
        doc = pymupdf.open(str(locked))
        self.assertTrue(doc.needs_pass)
        doc.close()
        unlocked = pdf_tools.unlock_pdf(locked, self.dir / "terbuka.pdf", "rahasia123")
        self.assertEqual(pdf_tools.pdf_info(unlocked)["pages"], 3)


if __name__ == "__main__":
    unittest.main()

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import pymupdf

import ocr_tools


def make_scanned_pdf(path: Path) -> Path:
    """Buat PDF yang isinya hanya gambar, seperti hasil pindaian."""
    source = pymupdf.open()
    page = source.new_page(width=595, height=842)
    page.insert_text((56, 90), "Laporan Penjualan Bulan Desember",
                     fontsize=22, fontname="hebo")
    page.insert_text((56, 135),
                     "Total pendapatan mencapai dua belas juta rupiah.",
                     fontsize=13)
    page.insert_text((56, 165),
                     "Dokumen ini adalah contoh hasil pindaian.",
                     fontsize=13)
    pix = page.get_pixmap(matrix=pymupdf.Matrix(200 / 72, 200 / 72))
    source.close()

    scanned = pymupdf.open()
    scan_page = scanned.new_page(width=595, height=842)
    scan_page.insert_image(scan_page.rect, stream=pix.tobytes("jpeg", jpg_quality=88))
    scanned.save(str(path))
    scanned.close()
    return path


class OcrToolsTest(unittest.TestCase):
    def test_ocr_searchable_pdf_and_text(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            scanned = make_scanned_pdf(folder / "scan.pdf")

            # PDF pindaian awalnya tidak punya lapisan teks.
            doc = pymupdf.open(str(scanned))
            self.assertEqual(doc[0].get_text("text").strip(), "")
            doc.close()

            searchable = ocr_tools.ocr_pdf_to_searchable_pdf(
                scanned, folder / "scan-ocr.pdf", dpi=300)
            doc = pymupdf.open(str(searchable))
            text = doc[0].get_text("text")
            doc.close()
            self.assertIn("Laporan Penjualan", text)
            self.assertIn("pendapatan", text)

            txt = ocr_tools.ocr_pdf_to_text(scanned, folder / "scan.txt", dpi=300)
            self.assertIn("pindaian", txt.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()

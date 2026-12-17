import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import pymupdf
from docx import Document
from openpyxl import load_workbook
from pptx import Presentation

import office_convert


def make_sample_pdf(path: Path) -> Path:
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    page.insert_text((56, 70), "Laporan Penjualan", fontsize=22, fontname="hebo")
    page.insert_text((56, 105), "Dokumen contoh untuk pengujian konversi.", fontsize=12)
    # Tabel bergaris agar terdeteksi sebagai tabel.
    headers = ["Produk", "Jumlah", "Harga"]
    rows = [["Kopi", "12", "15000"], ["Teh", "8", "9000"]]
    x0, y0, col_w, row_h = 56, 150, 150, 28
    for r, row in enumerate([headers] + rows):
        for c, value in enumerate(row):
            x, y = x0 + c * col_w, y0 + r * row_h
            page.draw_rect(pymupdf.Rect(x, y, x + col_w, y + row_h), color=(0, 0, 0))
            page.insert_text((x + 8, y + 19), value, fontsize=11,
                             fontname="hebo" if r == 0 else "helv")
    page2 = doc.new_page(width=595, height=842)
    page2.insert_text((56, 70), "Halaman Kedua", fontsize=20, fontname="hebo")
    page2.insert_text((56, 105), "Isi halaman kedua.", fontsize=12)
    doc.save(str(path))
    doc.close()
    return path


class OfficeConvertTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.pdf = make_sample_pdf(self.dir / "laporan.pdf")

    def tearDown(self):
        self.tmp.cleanup()

    def test_pdf_to_word(self):
        out = office_convert.pdf_to_docx(self.pdf, self.dir / "laporan.docx")
        text = "\n".join(p.text for p in Document(str(out)).paragraphs)
        self.assertIn("Laporan Penjualan", text)
        self.assertIn("Halaman Kedua", text)

    def test_pdf_to_excel(self):
        out = office_convert.pdf_to_xlsx(self.pdf, self.dir / "laporan.xlsx")
        workbook = load_workbook(str(out))
        values = []
        for sheet in workbook.worksheets:
            for row in sheet.iter_rows(values_only=True):
                values.extend(str(v) for v in row if v is not None)
        self.assertIn("Produk", values)
        self.assertIn("Kopi", values)
        self.assertTrue(any(v in {"12", "12.0"} for v in values))

    def test_pdf_to_powerpoint_both_modes(self):
        for mode in ("editable", "gambar"):
            out = office_convert.pdf_to_pptx(self.pdf, self.dir / f"laporan-{mode}.pptx", mode)
            prs = Presentation(str(out))
            self.assertEqual(len(prs.slides.__iter__.__self__._sldIdLst), 2)
            if mode == "editable":
                texts = []
                for slide in prs.slides:
                    for shape in slide.shapes:
                        if shape.has_text_frame:
                            texts.append(shape.text_frame.text)
                self.assertTrue(any("Laporan Penjualan" in t for t in texts))


if __name__ == "__main__":
    unittest.main()

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import pymupdf
from docx import Document
from openpyxl import Workbook
from pptx import Presentation
from pptx.util import Inches, Pt

import office_to_pdf


def pdf_text(path: Path) -> str:
    doc = pymupdf.open(str(path))
    try:
        return "\n".join(page.get_text("text") for page in doc)
    finally:
        doc.close()


class OfficeToPdfTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_word_to_pdf_fallback(self):
        source = self.dir / "surat.docx"
        doc = Document()
        doc.add_heading("Surat Undangan", level=1)
        doc.add_paragraph("Dengan hormat, kami mengundang Bapak/Ibu hadir.")
        table = doc.add_table(rows=2, cols=2)
        table.rows[0].cells[0].text = "Hari"
        table.rows[0].cells[1].text = "Senin"
        table.rows[1].cells[0].text = "Tempat"
        table.rows[1].cells[1].text = "Aula Utama"
        doc.save(str(source))
        out, engine = office_to_pdf.office_to_pdf(
            source, self.dir / "surat.pdf", prefer_libreoffice=False)
        text = pdf_text(out)
        self.assertIn("Surat Undangan", text)
        self.assertIn("Aula Utama", text)
        self.assertIn("bawaan", engine)

    def test_excel_to_pdf_fallback(self):
        source = self.dir / "data.xlsx"
        workbook = Workbook()
        sheet = workbook.active
        sheet.title = "Penjualan"
        sheet.append(["Produk", "Jumlah"])
        sheet.append(["Kopi", 12])
        sheet.append(["Teh", 8])
        workbook.save(str(source))
        out, _engine = office_to_pdf.office_to_pdf(
            source, self.dir / "data.pdf", prefer_libreoffice=False)
        text = pdf_text(out)
        self.assertIn("Produk", text)
        self.assertIn("Kopi", text)

    def test_powerpoint_to_pdf_fallback(self):
        source = self.dir / "presentasi.pptx"
        prs = Presentation()
        slide = prs.slides.add_slide(prs.slide_layouts[6])
        box = slide.shapes.add_textbox(Inches(1), Inches(1), Inches(8), Inches(1))
        run = box.text_frame.paragraphs[0].add_run()
        run.text = "Judul Presentasi"
        run.font.size = Pt(32)
        run.font.bold = True
        prs.save(str(source))
        out, _engine = office_to_pdf.office_to_pdf(
            source, self.dir / "presentasi.pdf", prefer_libreoffice=False)
        self.assertIn("Judul Presentasi", pdf_text(out))

    @unittest.skipUnless(office_to_pdf.find_libreoffice(),
                         "LibreOffice tidak terpasang")
    def test_libreoffice_engine_when_available(self):
        source = self.dir / "uji.docx"
        doc = Document()
        doc.add_heading("Uji LibreOffice", level=1)
        doc.add_paragraph("Isi dokumen pengujian.")
        doc.save(str(source))
        out, engine = office_to_pdf.office_to_pdf(source, self.dir / "uji.pdf")
        self.assertEqual(engine, "LibreOffice")
        self.assertIn("Uji LibreOffice", pdf_text(out))


if __name__ == "__main__":
    unittest.main()

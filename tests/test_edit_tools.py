import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import pymupdf
from PIL import Image
import io

import edit_tools
from edit_tools import EditOp

try:
    from test_pdf_tools import make_pdf
except ImportError:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from test_pdf_tools import make_pdf


class EditToolsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.pdf = make_pdf(self.dir / "dokumen.pdf", 2)

    def tearDown(self):
        self.tmp.cleanup()

    def test_signature_strokes_to_png(self):
        strokes = [[(10, 80), (60, 30), (110, 80), (160, 40)],
                   [(20, 95), (170, 95)]]
        png = edit_tools.signature_strokes_to_png(strokes, 560, 220, "biru")
        image = Image.open(io.BytesIO(png))
        self.assertEqual(image.mode, "RGBA")
        self.assertLess(image.width, 560 * 3)  # terpotong rapat
        with self.assertRaises(ValueError):
            edit_tools.signature_strokes_to_png([], 560, 220)

    def test_apply_all_edit_kinds(self):
        signature = edit_tools.signature_strokes_to_png(
            [[(10, 80), (80, 20), (150, 80)]], 560, 220)
        logo = io.BytesIO()
        Image.new("RGB", (120, 60), (220, 40, 40)).save(logo, format="PNG")
        ops = [
            EditOp("text", 0, 56, 300, text="Disetujui oleh manajer", font_size=13),
            EditOp("typed_signature", 0, 56, 340, text="Shimada", font_size=26, color="biru"),
            EditOp("signature", 0, 300, 320, width=170, image_bytes=signature),
            EditOp("image", 1, 56, 200, width=120, image_bytes=logo.getvalue()),
            EditOp("rect", 0, 50, 290, 280, 380, color="merah"),
            EditOp("highlight", 0, 56, 60, 320, 85),
            EditOp("line", 0, 56, 400, 320, 400),
            EditOp("freehand", 1, 80, 80,
                   points=[(80, 80), (140, 60), (200, 90), (260, 70)]),
        ]
        out = edit_tools.apply_edits(self.pdf, self.dir / "dokumen-edit.pdf", ops)
        doc = pymupdf.open(str(out))
        page0_text = doc[0].get_text("text")
        self.assertIn("Disetujui oleh manajer", page0_text)
        self.assertIn("Shimada", page0_text)
        self.assertGreaterEqual(len(doc[0].get_images()), 1)  # tanda tangan
        self.assertGreaterEqual(len(doc[1].get_images()), 1)  # logo
        self.assertGreater(len(doc[0].get_drawings()), 0)  # persegi/garis/stabilo
        doc.close()

        # File asli tidak berubah.
        original = pymupdf.open(str(self.pdf))
        self.assertNotIn("Disetujui", original[0].get_text("text"))
        original.close()

    def test_apply_edits_rejects_empty_and_bad_page(self):
        with self.assertRaises(ValueError):
            edit_tools.apply_edits(self.pdf, self.dir / "x.pdf", [])
        with self.assertRaises(ValueError):
            edit_tools.apply_edits(
                self.pdf, self.dir / "x.pdf",
                [EditOp("text", 99, 10, 10, text="halo")])


if __name__ == "__main__":
    unittest.main()

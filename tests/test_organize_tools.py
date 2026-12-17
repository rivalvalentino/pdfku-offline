import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import pymupdf

import organize_tools

try:
    from test_pdf_tools import make_pdf
except ImportError:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from test_pdf_tools import make_pdf


def page_texts(path):
    doc = pymupdf.open(str(path))
    try:
        return [page.get_text("text") for page in doc], [p.rotation for p in doc]
    finally:
        doc.close()


class OrganizeToolsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.pdf = make_pdf(self.dir / "utama.pdf", 4)
        self.other = make_pdf(self.dir / "lain.pdf", 2)

    def tearDown(self):
        self.tmp.cleanup()

    def test_move_single_and_group(self):
        items = organize_tools.items_from_pdf(self.pdf)
        moved = organize_tools.move_items(items, {items[0].uid}, 3)
        self.assertEqual([i.page_index for i in moved], [1, 2, 0, 3])
        group = organize_tools.move_items(
            items, {items[2].uid, items[3].uid}, 0)
        self.assertEqual([i.page_index for i in group], [2, 3, 0, 1])
        to_end = organize_tools.move_items(items, {items[1].uid}, len(items))
        self.assertEqual([i.page_index for i in to_end], [0, 2, 3, 1])

    def test_save_reorder_rotate_duplicate_add_other(self):
        items = organize_tools.items_from_pdf(self.pdf)
        other = organize_tools.items_from_pdf(self.other)
        # Urutan akhir: halaman 3 (diputar), halaman 1, duplikat halaman 1,
        # lalu halaman 2 dari PDF lain.
        items[2].rotation = 90
        arranged = [items[2], items[0], items[0].clone(), other[1]]
        out = organize_tools.save_organized(arranged, self.dir / "hasil.pdf")
        texts, rotations = page_texts(out)
        self.assertEqual(len(texts), 4)
        self.assertIn("Halaman 3", texts[0])
        self.assertEqual(rotations[0], 90)
        self.assertIn("Halaman 1", texts[1])
        self.assertIn("Halaman 1", texts[2])
        self.assertIn("Halaman 2", texts[3])

    def test_save_rejects_empty(self):
        with self.assertRaises(ValueError):
            organize_tools.save_organized([], self.dir / "x.pdf")


if __name__ == "__main__":
    unittest.main()

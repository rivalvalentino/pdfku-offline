import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import pymupdf

import batch_tools
import pdf_tools
try:
    from test_pdf_tools import make_pdf
except ImportError:  # saat dijalankan sebagai tests.test_batch_tools
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from test_pdf_tools import make_pdf


class BatchToolsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.out = self.dir / "hasil"
        self.good1 = make_pdf(self.dir / "satu.pdf", 2)
        self.good2 = make_pdf(self.dir / "dua.pdf", 1)
        self.broken = self.dir / "rusak.pdf"
        self.broken.write_bytes(b"ini bukan pdf")

    def tearDown(self):
        self.tmp.cleanup()

    def test_batch_continues_after_failure_and_writes_report(self):
        progress = []
        report = batch_tools.run_batch(
            "rotate",
            [self.good1, self.broken, self.good2],
            self.out,
            lambda src, dst: (pdf_tools.rotate_pdf(src, dst, 90), "Diputar 90 derajat.")[1],
            on_progress=lambda i, total, src: progress.append((i, total, src.name)),
        )
        self.assertEqual(report.succeeded, 2)
        self.assertEqual(report.failed, 1)
        self.assertTrue((self.out / "satu-putar.pdf").exists())
        self.assertTrue((self.out / "dua-putar.pdf").exists())
        self.assertEqual(progress[-1], (3, 3, "dua.pdf"))

        report_path = batch_tools.write_report(report, "Putar PDF", self.out)
        text = report_path.read_text(encoding="utf-8")
        self.assertIn("2 berhasil, 1 gagal", text)
        self.assertIn("rusak.pdf", text)

    def test_batch_never_overwrites_existing_files(self):
        self.out.mkdir(parents=True)
        existing = self.out / "satu-putar.pdf"
        existing.write_bytes(b"file lama")
        report = batch_tools.run_batch(
            "rotate", [self.good1], self.out,
            lambda src, dst: (pdf_tools.rotate_pdf(src, dst, 90), "ok")[1])
        self.assertEqual(existing.read_bytes(), b"file lama")
        self.assertTrue((self.out / "satu-putar (2).pdf").exists())
        self.assertEqual(report.succeeded, 1)

    def test_batch_cancel_between_files(self):
        calls = {"count": 0}

        def process(src, dst):
            calls["count"] += 1
            pdf_tools.rotate_pdf(src, dst, 90)
            return "ok"

        report = batch_tools.run_batch(
            "rotate", [self.good1, self.good2], self.out, process,
            should_cancel=lambda: calls["count"] >= 1)
        self.assertTrue(report.cancelled)
        self.assertEqual(len(report.items), 1)

    def test_batch_folder_output_for_split(self):
        report = batch_tools.run_batch(
            "split", [self.good1], self.out,
            lambda src, dst: f"{len(pdf_tools.split_each_page(src, dst))} file")
        self.assertEqual(report.succeeded, 1)
        self.assertEqual(len(list((self.out / "satu-pisah").glob("*.pdf"))), 2)


if __name__ == "__main__":
    unittest.main()

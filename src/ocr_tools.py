"""OCR offline untuk PDF hasil pindaian.

Mesin yang dipakai adalah RapidOCR (model ONNX yang ikut terbundel di dalam
paket Python), sehingga pengguna Windows tidak perlu memasang Tesseract atau
program lain, dan tidak ada data yang dikirim ke internet.

Dua hasil yang didukung:
- PDF yang bisa dicari: tampilan halaman asli dipertahankan, lalu lapisan
  teks tak terlihat ditambahkan tepat di posisi teks hasil OCR.
- File teks (.txt): isi hasil OCR per halaman.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pymupdf

from pdf_tools import _open

_engine = None


def _get_engine():
    global _engine
    if _engine is None:
        try:
            from rapidocr_onnxruntime import RapidOCR
        except ImportError as exc:
            raise RuntimeError(
                "Mesin OCR belum terpasang. Jalankan ulang run_windows.bat "
                "agar dependensi rapidocr-onnxruntime terunduh."
            ) from exc
        _engine = RapidOCR()
    return _engine


@dataclass
class OcrLine:
    text: str
    confidence: float
    # Kotak pembatas dalam point PDF: (x0, y0, x1, y1)
    bbox: tuple[float, float, float, float]


def ocr_page(page: pymupdf.Page, dpi: int = 300,
             min_confidence: float = 0.5) -> list[OcrLine]:
    """OCR satu halaman dan kembalikan baris teks beserta posisinya."""
    dpi = max(150, min(400, dpi))
    pix = page.get_pixmap(matrix=pymupdf.Matrix(dpi / 72, dpi / 72), alpha=False)
    engine = _get_engine()
    # RapidOCR menerima array gambar; gunakan bytes PNG agar tidak perlu numpy
    # secara eksplisit di kode aplikasi.
    result, _elapsed = engine(pix.tobytes("png"))
    lines: list[OcrLine] = []
    if not result:
        return lines
    scale = 72 / dpi
    for polygon, text, confidence in result:
        text = (text or "").strip()
        if not text or confidence < min_confidence:
            continue
        xs = [point[0] * scale for point in polygon]
        ys = [point[1] * scale for point in polygon]
        lines.append(OcrLine(
            text=text,
            confidence=float(confidence),
            bbox=(min(xs), min(ys), max(xs), max(ys)),
        ))
    lines.sort(key=lambda line: (round(line.bbox[1] / 8), line.bbox[0]))
    return lines


def _insert_invisible_text(page: pymupdf.Page, line: OcrLine) -> None:
    x0, y0, x1, y1 = line.bbox
    height = max(6.0, y1 - y0)
    font_size = height * 0.85
    # Kecilkan font bila teks lebih lebar daripada kotak hasil deteksi,
    # supaya lapisan teks tetap sejajar dengan gambar aslinya.
    text_width = pymupdf.get_text_length(line.text, fontname="helv", fontsize=font_size)
    box_width = max(10.0, x1 - x0)
    if text_width > box_width:
        font_size *= box_width / text_width
    page.insert_text(
        pymupdf.Point(x0, y1 - height * 0.12),
        line.text,
        fontsize=max(4.0, font_size),
        fontname="helv",
        render_mode=3,  # tak terlihat, tetapi bisa dicari dan disalin
        overlay=True,
    )


def ocr_pdf_to_searchable_pdf(input_path: str | Path, output: str | Path,
                              dpi: int = 300, min_confidence: float = 0.5,
                              skip_pages_with_text: bool = True) -> Path:
    """Tambahkan lapisan teks OCR ke PDF pindaian.

    Halaman yang sudah memiliki lapisan teks dilewati (tidak di-OCR ulang),
    kecuali skip_pages_with_text=False.
    """
    doc = _open(input_path)
    try:
        for page in doc:
            if skip_pages_with_text and len(page.get_text("text").strip()) > 20:
                continue
            for line in ocr_page(page, dpi=dpi, min_confidence=min_confidence):
                _insert_invisible_text(page, line)
        doc.save(str(output), garbage=4, deflate=True)
        return Path(output)
    finally:
        doc.close()


def ocr_pdf_to_text(input_path: str | Path, output: str | Path,
                    dpi: int = 300, min_confidence: float = 0.5) -> Path:
    doc = _open(input_path)
    chunks: list[str] = []
    try:
        for index, page in enumerate(doc, start=1):
            existing = page.get_text("text").strip()
            if len(existing) > 20:
                text = existing
            else:
                text = "\n".join(
                    line.text for line in ocr_page(page, dpi, min_confidence))
            chunks.append(f"--- Halaman {index} ---\n{text}")
    finally:
        doc.close()
    Path(output).write_text("\n\n".join(chunks), encoding="utf-8")
    return Path(output)

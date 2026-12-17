"""Mesin edit PDF dan tanda tangan visual.

Operasi edit disimpan dulu sebagai daftar EditOp (koordinat dalam point PDF),
baru diterapkan sekaligus saat pengguna menyimpan. Dengan begitu editor bisa
menyediakan undo dan pratinjau tanpa mengubah file asli.

Catatan: tanda tangan di sini adalah tanda tangan visual (gambar coretan
tangan atau nama yang diketik), seperti menempelkan tanda tangan di atas
dokumen kertas. Ini bukan tanda tangan digital kriptografis bersertifikat
(PAdES) yang membuktikan identitas dan mendeteksi perubahan dokumen.
"""
from __future__ import annotations

import io
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pymupdf
from PIL import Image, ImageDraw

from pdf_tools import _open

COLORS = {
    "hitam": (0.05, 0.05, 0.08),
    "merah": (0.85, 0.12, 0.12),
    "biru": (0.08, 0.25, 0.85),
    "hijau": (0.05, 0.55, 0.25),
    "kuning": (1.0, 0.85, 0.1),
}


@dataclass
class EditOp:
    kind: str  # text, typed_signature, image, signature, rect, highlight, line, freehand
    page: int  # indeks halaman berbasis 0
    x: float
    y: float
    x2: float = 0.0
    y2: float = 0.0
    text: str = ""
    font_size: float = 14
    color: str = "hitam"
    width: float = 160  # lebar gambar/tanda tangan dalam point
    image_bytes: bytes | None = None
    points: list[tuple[float, float]] = field(default_factory=list)
    stroke_width: float = 2.0


def signature_strokes_to_png(
    strokes: list[list[tuple[float, float]]],
    canvas_width: int,
    canvas_height: int,
    color: str = "hitam",
    supersample: int = 3,
) -> bytes:
    """Ubah coretan pad tanda tangan menjadi PNG transparan, dipotong rapat."""
    if not strokes:
        raise ValueError("Tanda tangan masih kosong.")
    scale = supersample
    image = Image.new("RGBA", (canvas_width * scale, canvas_height * scale), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    rgb = tuple(int(c * 255) for c in COLORS.get(color, COLORS["hitam"]))
    line_width = max(2, 3 * scale)
    for stroke in strokes:
        points = [(x * scale, y * scale) for x, y in stroke]
        if len(points) == 1:
            x, y = points[0]
            r = line_width / 2
            draw.ellipse([x - r, y - r, x + r, y + r], fill=rgb + (255,))
        elif len(points) > 1:
            draw.line(points, fill=rgb + (255,), width=line_width, joint="curve")
            for x, y in (points[0], points[-1]):
                r = line_width / 2
                draw.ellipse([x - r, y - r, x + r, y + r], fill=rgb + (255,))
    bbox = image.getbbox()
    if bbox is None:
        raise ValueError("Tanda tangan masih kosong.")
    pad = 6 * scale
    bbox = (max(0, bbox[0] - pad), max(0, bbox[1] - pad),
            min(image.width, bbox[2] + pad), min(image.height, bbox[3] + pad))
    image = image.crop(bbox)
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def _image_height(image_bytes: bytes, width_pt: float) -> float:
    pix = pymupdf.Pixmap(image_bytes)
    return width_pt * pix.height / max(1, pix.width)


def apply_edits(input_path: str | Path, output: str | Path,
                ops: list[EditOp]) -> Path:
    if not ops:
        raise ValueError("Belum ada edit yang dibuat.")
    doc = _open(input_path)
    try:
        for op in ops:
            if op.page < 0 or op.page >= doc.page_count:
                raise ValueError(f"Halaman {op.page + 1} tidak ada di dokumen ini.")
            page = doc[op.page]
            color = COLORS.get(op.color, COLORS["hitam"])
            if op.kind == "text":
                page.insert_text((op.x, op.y + op.font_size), op.text,
                                 fontsize=op.font_size, fontname="helv",
                                 color=color, overlay=True)
            elif op.kind == "typed_signature":
                page.insert_text((op.x, op.y + op.font_size), op.text,
                                 fontsize=op.font_size, fontname="heit",
                                 color=color, overlay=True)
            elif op.kind in {"image", "signature"}:
                if not op.image_bytes:
                    raise ValueError("Gambar untuk ditempel tidak ditemukan.")
                height = _image_height(op.image_bytes, op.width)
                rect = pymupdf.Rect(op.x, op.y, op.x + op.width, op.y + height)
                page.insert_image(rect, stream=op.image_bytes, overlay=True,
                                  keep_proportion=True)
            elif op.kind == "rect":
                page.draw_rect(pymupdf.Rect(op.x, op.y, op.x2, op.y2),
                               color=color, width=op.stroke_width)
            elif op.kind == "highlight":
                page.draw_rect(pymupdf.Rect(op.x, op.y, op.x2, op.y2),
                               color=None, fill=COLORS["kuning"],
                               fill_opacity=0.35)
            elif op.kind == "line":
                page.draw_line(pymupdf.Point(op.x, op.y),
                               pymupdf.Point(op.x2, op.y2),
                               color=color, width=op.stroke_width)
            elif op.kind == "freehand":
                if len(op.points) > 1:
                    shape = page.new_shape()
                    shape.draw_polyline([pymupdf.Point(x, y) for x, y in op.points])
                    shape.finish(color=color, width=op.stroke_width,
                                 lineCap=1, lineJoin=1)
                    shape.commit(overlay=True)
            else:
                raise ValueError(f"Jenis edit tidak dikenal: {op.kind}")
        doc.save(str(output), garbage=4, deflate=True)
        return Path(output)
    finally:
        doc.close()


def render_page_png(input_path: str | Path, page_index: int, dpi: int = 150) -> tuple[bytes, float, float]:
    """Render halaman untuk pratinjau. Mengembalikan (png, lebar_pt, tinggi_pt)."""
    doc = _open(input_path)
    try:
        page = doc[page_index]
        pix = page.get_pixmap(matrix=pymupdf.Matrix(dpi / 72, dpi / 72), alpha=False)
        return pix.tobytes("png"), page.rect.width, page.rect.height
    finally:
        doc.close()


def page_count(input_path: str | Path) -> int:
    doc = _open(input_path)
    try:
        return doc.page_count
    finally:
        doc.close()

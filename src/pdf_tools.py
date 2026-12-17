"""Mesin fitur PDFKu Offline.

Semua fungsi bekerja lokal/offline. Modul ini sengaja dipisah dari GUI
supaya mudah diuji dan dikembangkan (misalnya ditambah OCR atau konversi
Office pada tahap berikutnya).
"""
from __future__ import annotations

import io
import os
from pathlib import Path
from typing import Iterable, Sequence

import pymupdf
from PIL import Image
from pypdf import PdfReader, PdfWriter


def _open(path: str | Path, password: str | None = None) -> pymupdf.Document:
    doc = pymupdf.open(str(path))
    if doc.needs_pass:
        if not password or not doc.authenticate(password):
            doc.close()
            raise ValueError("PDF terkunci. Masukkan kata sandi yang benar.")
    return doc


def parse_pages(text: str, total: int) -> list[int]:
    """Ubah teks seperti '1,3,5-7' menjadi indeks halaman berbasis 0."""
    text = (text or "").strip()
    if not text:
        return list(range(total))
    pages: list[int] = []
    for part in text.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            start_s, end_s = part.split("-", 1)
            start, end = int(start_s), int(end_s)
            step = 1 if end >= start else -1
            pages.extend(range(start - 1, end - 1 + step, step))
        else:
            pages.append(int(part) - 1)
    invalid = [p + 1 for p in pages if p < 0 or p >= total]
    if invalid:
        raise ValueError(f"Halaman di luar jangkauan: {invalid}. Total halaman: {total}.")
    if not pages:
        raise ValueError("Tidak ada halaman yang dipilih.")
    return pages


def pdf_info(path: str | Path) -> dict:
    doc = _open(path)
    try:
        return {
            "pages": doc.page_count,
            "metadata": dict(doc.metadata or {}),
            "encrypted": bool(doc.needs_pass),
            "size_bytes": os.path.getsize(path),
        }
    finally:
        doc.close()


def merge_pdfs(inputs: Sequence[str | Path], output: str | Path) -> Path:
    if len(inputs) < 2:
        raise ValueError("Pilih minimal dua file PDF untuk digabungkan.")
    writer = PdfWriter()
    for item in inputs:
        reader = PdfReader(str(item))
        if reader.is_encrypted:
            raise ValueError(f"{Path(item).name} terkunci. Buka kuncinya terlebih dahulu.")
        for page in reader.pages:
            writer.add_page(page)
    output = Path(output)
    with output.open("wb") as fh:
        writer.write(fh)
    return output


def split_each_page(input_path: str | Path, output_dir: str | Path) -> list[Path]:
    doc = _open(input_path)
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    stem = Path(input_path).stem
    results: list[Path] = []
    try:
        for i in range(doc.page_count):
            out = pymupdf.open()
            out.insert_pdf(doc, from_page=i, to_page=i)
            target = output_dir / f"{stem}-halaman-{i + 1}.pdf"
            out.save(str(target), garbage=4, deflate=True)
            out.close()
            results.append(target)
    finally:
        doc.close()
    return results


def extract_pages(input_path: str | Path, output: str | Path, pages_text: str) -> Path:
    doc = _open(input_path)
    try:
        pages = parse_pages(pages_text, doc.page_count)
        out = pymupdf.open()
        for page_no in pages:
            out.insert_pdf(doc, from_page=page_no, to_page=page_no)
        out.save(str(output), garbage=4, deflate=True)
        out.close()
        return Path(output)
    finally:
        doc.close()


def delete_pages(input_path: str | Path, output: str | Path, pages_text: str) -> Path:
    doc = _open(input_path)
    try:
        remove = set(parse_pages(pages_text, doc.page_count))
        keep = [i for i in range(doc.page_count) if i not in remove]
        if not keep:
            raise ValueError("Tidak bisa menghapus semua halaman.")
        out = pymupdf.open()
        for page_no in keep:
            out.insert_pdf(doc, from_page=page_no, to_page=page_no)
        out.save(str(output), garbage=4, deflate=True)
        out.close()
        return Path(output)
    finally:
        doc.close()


def reorder_pages(input_path: str | Path, output: str | Path, order_text: str) -> Path:
    """Urutkan halaman, contoh order_text='3,1,2'."""
    return extract_pages(input_path, output, order_text)


def rotate_pdf(input_path: str | Path, output: str | Path, degrees: int = 90,
               pages_text: str = "") -> Path:
    if degrees % 90 != 0:
        raise ValueError("Rotasi harus kelipatan 90 derajat.")
    doc = _open(input_path)
    try:
        for page_no in parse_pages(pages_text, doc.page_count):
            page = doc[page_no]
            page.set_rotation((page.rotation + degrees) % 360)
        doc.save(str(output), garbage=4, deflate=True)
        return Path(output)
    finally:
        doc.close()


def compress_pdf(input_path: str | Path, output: str | Path, image_quality: int = 72) -> Path:
    """Kompresi dasar: buang objek tak terpakai, deflate stream, dan
    kompres ulang gambar besar sebagai JPEG bila memungkinkan."""
    doc = _open(input_path)
    try:
        seen: set[int] = set()
        for page in doc:
            for image in page.get_images(full=True):
                xref = image[0]
                if xref in seen:
                    continue
                seen.add(xref)
                try:
                    pix = pymupdf.Pixmap(doc, xref)
                    if pix.width * pix.height < 400_000:
                        continue
                    if pix.n > 4:
                        pix = pymupdf.Pixmap(pymupdf.csRGB, pix)
                    pil = Image.frombytes(
                        "RGBA" if pix.alpha else "RGB",
                        (pix.width, pix.height),
                        pix.samples,
                    ).convert("RGB")
                    buf = io.BytesIO()
                    pil.save(buf, format="JPEG", quality=max(30, min(95, image_quality)),
                             optimize=True)
                    page.replace_image(xref, stream=buf.getvalue())
                except Exception:
                    # Gambar yang tidak bisa diproses dibiarkan apa adanya.
                    continue
        doc.save(str(output), garbage=4, deflate=True, deflate_images=True,
                 deflate_fonts=True, clean=True)
        return Path(output)
    finally:
        doc.close()


def pdf_to_images(input_path: str | Path, output_dir: str | Path,
                  image_format: str = "png", dpi: int = 200) -> list[Path]:
    fmt = image_format.lower().lstrip(".")
    if fmt not in {"png", "jpg", "jpeg"}:
        raise ValueError("Format gambar harus PNG atau JPG.")
    doc = _open(input_path)
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    stem = Path(input_path).stem
    zoom = max(72, dpi) / 72
    results: list[Path] = []
    try:
        for i, page in enumerate(doc):
            pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False)
            target = output_dir / f"{stem}-halaman-{i + 1}.{fmt}"
            if fmt == "png":
                pix.save(str(target))
            else:
                Image.frombytes("RGB", (pix.width, pix.height), pix.samples).save(
                    target, format="JPEG", quality=92)
            results.append(target)
    finally:
        doc.close()
    return results


def images_to_pdf(inputs: Sequence[str | Path], output: str | Path) -> Path:
    if not inputs:
        raise ValueError("Pilih minimal satu gambar.")
    doc = pymupdf.open()
    try:
        for item in inputs:
            with Image.open(item) as image:
                image = image.convert("RGB")
                buf = io.BytesIO()
                image.save(buf, format="JPEG", quality=95)
                width, height = image.size
            # A4 dalam point, gambar diskalakan agar muat dengan margin.
            page_w, page_h, margin = 595.28, 841.89, 36
            if width > height:
                page_w, page_h = page_h, page_w
            scale = min((page_w - 2 * margin) / width, (page_h - 2 * margin) / height)
            draw_w, draw_h = width * scale, height * scale
            x = (page_w - draw_w) / 2
            y = (page_h - draw_h) / 2
            page = doc.new_page(width=page_w, height=page_h)
            page.insert_image(pymupdf.Rect(x, y, x + draw_w, y + draw_h),
                              stream=buf.getvalue())
        doc.save(str(output), garbage=4, deflate=True)
        return Path(output)
    finally:
        doc.close()


def extract_images(input_path: str | Path, output_dir: str | Path) -> list[Path]:
    doc = _open(input_path)
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    results: list[Path] = []
    try:
        counter = 0
        for page in doc:
            for image in page.get_images(full=True):
                xref = image[0]
                base = doc.extract_image(xref)
                counter += 1
                target = output_dir / f"gambar-{counter}.{base['ext']}"
                target.write_bytes(base["image"])
                results.append(target)
    finally:
        doc.close()
    return results


def pdf_to_text(input_path: str | Path, output: str | Path) -> Path:
    doc = _open(input_path)
    try:
        text = "\n\n".join(page.get_text("text").strip() for page in doc)
    finally:
        doc.close()
    Path(output).write_text(text, encoding="utf-8")
    return Path(output)


def pdf_to_markdown(input_path: str | Path, output: str | Path) -> Path:
    doc = _open(input_path)
    try:
        chunks = []
        for i, page in enumerate(doc, start=1):
            chunks.append(f"## Halaman {i}\n\n{page.get_text('text').strip()}")
    finally:
        doc.close()
    Path(output).write_text("\n\n".join(chunks), encoding="utf-8")
    return Path(output)


def add_watermark(input_path: str | Path, output: str | Path, text: str,
                  opacity: float = 0.18, font_size: int = 52) -> Path:
    if not text.strip():
        raise ValueError("Teks watermark tidak boleh kosong.")
    doc = _open(input_path)
    try:
        for page in doc:
            rect = page.rect
            center = pymupdf.Point(rect.width / 2, rect.height / 2)
            text_width = pymupdf.get_text_length(text, fontname="hebo", fontsize=font_size)
            page.insert_text(
                pymupdf.Point(center.x - text_width / 2, center.y),
                text,
                fontsize=font_size,
                fontname="hebo",
                color=(0.85, 0.12, 0.12),
                fill_opacity=max(0.03, min(1.0, opacity)),
                morph=(center, pymupdf.Matrix(-35)),
                overlay=True,
            )
        doc.save(str(output), garbage=4, deflate=True)
        return Path(output)
    finally:
        doc.close()


def add_page_numbers(input_path: str | Path, output: str | Path,
                     position: str = "bottom-center", start: int = 1) -> Path:
    doc = _open(input_path)
    try:
        for i, page in enumerate(doc):
            label = str(start + i)
            rect = page.rect
            y = rect.height - 28 if position.startswith("bottom") else 32
            if position.endswith("left"):
                x = 36
            elif position.endswith("right"):
                x = rect.width - 48
            else:
                x = rect.width / 2 - 6
            page.insert_text(pymupdf.Point(x, y), label, fontsize=11,
                             fontname="helv", color=(0.25, 0.25, 0.25))
        doc.save(str(output), garbage=4, deflate=True)
        return Path(output)
    finally:
        doc.close()


def crop_pdf(input_path: str | Path, output: str | Path, margin_points: float = 36) -> Path:
    doc = _open(input_path)
    try:
        for page in doc:
            rect = page.rect
            page.set_cropbox(pymupdf.Rect(
                rect.x0 + margin_points, rect.y0 + margin_points,
                rect.x1 - margin_points, rect.y1 - margin_points))
        doc.save(str(output), garbage=4, deflate=True)
        return Path(output)
    finally:
        doc.close()


def protect_pdf(input_path: str | Path, output: str | Path, password: str) -> Path:
    if len(password) < 4:
        raise ValueError("Kata sandi minimal 4 karakter.")
    doc = _open(input_path)
    try:
        doc.save(
            str(output),
            encryption=pymupdf.PDF_ENCRYPT_AES_256,
            owner_pw=password,
            user_pw=password,
            garbage=4,
            deflate=True,
        )
        return Path(output)
    finally:
        doc.close()


def unlock_pdf(input_path: str | Path, output: str | Path, password: str) -> Path:
    doc = _open(input_path, password=password)
    try:
        doc.save(str(output), encryption=pymupdf.PDF_ENCRYPT_NONE,
                 garbage=4, deflate=True)
        return Path(output)
    finally:
        doc.close()

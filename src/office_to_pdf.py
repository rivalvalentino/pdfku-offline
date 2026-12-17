"""Konversi Word, Excel, dan PowerPoint ke PDF secara offline.

Dua mesin:
1. LibreOffice (bila terpasang di komputer pengguna) - hasil paling mirip
   dokumen asli, termasuk tata letak rumit.
2. Mesin bawaan aplikasi - membaca DOCX/XLSX/PPTX lalu menggambar ulang
   teks, tabel, dan gambar ke PDF. Selalu tersedia tanpa instalasi tambahan,
   tetapi tata letak yang sangat rumit bisa berbeda dari aslinya.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from datetime import date, datetime
from pathlib import Path

import pymupdf
from docx import Document
from docx.table import Table
from docx.text.paragraph import Paragraph
from openpyxl import load_workbook
from openpyxl.utils import get_column_letter
from pptx import Presentation
from pptx.enum.text import PP_ALIGN

SUPPORTED = {".docx", ".xlsx", ".pptx"}


# ------------------------------------------------------------ LibreOffice
def find_libreoffice() -> str | None:
    for name in ("soffice", "libreoffice"):
        found = shutil.which(name)
        if found:
            return found
    candidates = []
    for env in ("ProgramFiles", "ProgramFiles(x86)"):
        base = os.environ.get(env)
        if base:
            candidates.append(Path(base) / "LibreOffice" / "program" / "soffice.exe")
    candidates.append(Path("/Applications/LibreOffice.app/Contents/MacOS/soffice"))
    for candidate in candidates:
        if candidate.exists():
            return str(candidate)
    return None


def _convert_with_libreoffice(soffice: str, input_path: Path, output: Path) -> Path:
    with tempfile.TemporaryDirectory() as tmp:
        profile = Path(tmp) / "profile"
        result = subprocess.run(
            [
                soffice,
                f"-env:UserInstallation=file://{profile.as_posix()}",
                "--headless",
                "--convert-to", "pdf",
                "--outdir", tmp,
                str(input_path),
            ],
            capture_output=True,
            text=True,
            timeout=300,
        )
        produced = Path(tmp) / (input_path.stem + ".pdf")
        if result.returncode != 0 or not produced.exists():
            raise RuntimeError(
                "LibreOffice gagal mengonversi file ini: "
                + (result.stderr or result.stdout or "tidak ada keterangan").strip()[:300]
            )
        output.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(produced), str(output))
    return output


# ------------------------------------------------------------ Mesin bawaan
def _font_name(bold: bool, italic: bool) -> str:
    if bold and italic:
        return "hebi"
    if bold:
        return "hebo"
    if italic:
        return "heit"
    return "helv"


def _wrap(text: str, fontname: str, fontsize: float, max_width: float) -> list[str]:
    lines: list[str] = []
    for raw_line in str(text).split("\n"):
        words = raw_line.split()
        if not words:
            lines.append("")
            continue
        current = words[0]
        for word in words[1:]:
            trial = f"{current} {word}"
            if pymupdf.get_text_length(trial, fontname=fontname, fontsize=fontsize) <= max_width:
                current = trial
            else:
                lines.append(current)
                current = word
        lines.append(current)
    return lines


class _Flow:
    """Penggambar dokumen mengalir (untuk Word dan Excel)."""

    def __init__(self, page_width: float = 595.28, page_height: float = 841.89,
                 margin: float = 56):
        self.doc = pymupdf.open()
        self.page_width = page_width
        self.page_height = page_height
        self.margin = margin
        self.page = self.doc.new_page(width=page_width, height=page_height)
        self.y = margin

    @property
    def content_width(self) -> float:
        return self.page_width - 2 * self.margin

    def new_page(self) -> None:
        self.page = self.doc.new_page(width=self.page_width, height=self.page_height)
        self.y = self.margin

    def ensure(self, height: float) -> None:
        if self.y + height > self.page_height - self.margin:
            self.new_page()

    def add_text(self, text: str, fontsize: float = 11, bold: bool = False,
                 italic: bool = False, color=(0, 0, 0), align: str = "left",
                 space_after: float = 6, indent: float = 0) -> None:
        if not str(text).strip():
            self.y += fontsize * 0.7
            return
        fontname = _font_name(bold, italic)
        width = self.content_width - indent
        for line in _wrap(text, fontname, fontsize, width):
            line_height = fontsize * 1.3
            self.ensure(line_height)
            line_width = pymupdf.get_text_length(line, fontname=fontname, fontsize=fontsize)
            if align == "center":
                x = self.margin + indent + (width - line_width) / 2
            elif align == "right":
                x = self.margin + indent + width - line_width
            else:
                x = self.margin + indent
            self.page.insert_text((x, self.y + fontsize), line, fontsize=fontsize,
                                  fontname=fontname, color=color)
            self.y += line_height
        self.y += space_after

    def add_image(self, image_bytes: bytes, width_pt: float | None = None) -> None:
        try:
            pix = pymupdf.Pixmap(image_bytes)
            ratio = pix.height / max(1, pix.width)
        except Exception:
            return
        width = min(width_pt or self.content_width, self.content_width)
        height = width * ratio
        if height > self.page_height - 2 * self.margin:
            height = self.page_height - 2 * self.margin
            width = height / ratio
        self.ensure(height + 8)
        rect = pymupdf.Rect(self.margin, self.y, self.margin + width, self.y + height)
        self.page.insert_image(rect, stream=image_bytes)
        self.y += height + 8

    def add_table(self, rows: list[list[str]], col_widths: list[float] | None = None,
                  fontsize: float = 10, header: bool = True) -> None:
        if not rows:
            return
        cols = max(len(row) for row in rows)
        if col_widths is None or len(col_widths) != cols:
            col_widths = [self.content_width / cols] * cols
        scale = self.content_width / sum(col_widths)
        col_widths = [w * scale for w in col_widths]
        for row_index, row in enumerate(rows):
            cells = [str(row[i]) if i < len(row) and row[i] is not None else ""
                     for i in range(cols)]
            wrapped = [_wrap(cell, _font_name(header and row_index == 0, False),
                             fontsize, col_widths[i] - 10)
                       for i, cell in enumerate(cells)]
            row_height = max(len(w) for w in wrapped) * fontsize * 1.3 + 8
            self.ensure(row_height)
            x = self.margin
            for col_index, lines in enumerate(wrapped):
                rect = pymupdf.Rect(x, self.y, x + col_widths[col_index],
                                    self.y + row_height)
                fill = (0.98, 0.90, 0.89) if header and row_index == 0 else None
                self.page.draw_rect(rect, color=(0.75, 0.77, 0.80), fill=fill, width=0.6)
                for line_index, line in enumerate(lines):
                    self.page.insert_text(
                        (x + 5, self.y + 5 + fontsize + line_index * fontsize * 1.3),
                        line, fontsize=fontsize,
                        fontname=_font_name(header and row_index == 0, False))
                x += col_widths[col_index]
            self.y += row_height
        self.y += 10

    def save(self, output: Path) -> Path:
        self.doc.save(str(output), garbage=4, deflate=True)
        self.doc.close()
        return output


def _docx_to_pdf(input_path: Path, output: Path) -> Path:
    document = Document(str(input_path))
    flow = _Flow()
    heading_sizes = {"Title": 26, "Heading 1": 20, "Heading 2": 16, "Heading 3": 13}
    for element in document.element.body.iterchildren():
        if element.tag.endswith("}p"):
            paragraph = Paragraph(element, document)
            style = paragraph.style.name if paragraph.style else ""
            text = paragraph.text
            # Gambar yang tertanam di dalam paragraf.
            for run in paragraph.runs:
                for blip in run._element.iter():
                    if blip.tag.endswith("}blip"):
                        embed = blip.get(
                            "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}embed")
                        if embed and embed in document.part.related_parts:
                            flow.add_image(document.part.related_parts[embed].blob)
            if style in heading_sizes:
                flow.add_text(text, fontsize=heading_sizes[style], bold=True, space_after=10)
            elif "List" in style:
                flow.add_text(f"•  {text}", indent=14, space_after=3)
            elif style == "Quote":
                flow.add_text(text, italic=True, indent=24, color=(0.3, 0.3, 0.3))
            else:
                bold = bool(paragraph.runs) and all(r.bold for r in paragraph.runs if r.text)
                italic = bool(paragraph.runs) and all(r.italic for r in paragraph.runs if r.text)
                sizes = [r.font.size.pt for r in paragraph.runs if r.font.size]
                align = {1: "center", 2: "right"}.get(
                    int(paragraph.alignment) if paragraph.alignment is not None else 0, "left")
                flow.add_text(text, fontsize=sizes[0] if sizes else 11,
                              bold=bold, italic=italic, align=align)
        elif element.tag.endswith("}tbl"):
            table = Table(element, document)
            rows = [[cell.text for cell in row.cells] for row in table.rows]
            flow.add_table(rows)
    return flow.save(output)


def _format_cell(value) -> str:
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.strftime("%d/%m/%Y %H:%M")
    if isinstance(value, date):
        return value.strftime("%d/%m/%Y")
    if isinstance(value, float):
        return str(int(value)) if value.is_integer() else f"{value:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    return str(value)


def _xlsx_to_pdf(input_path: Path, output: Path) -> Path:
    workbook = load_workbook(str(input_path), data_only=True)
    flow = _Flow(page_width=841.89, page_height=595.28, margin=40)  # A4 landscape
    first_sheet = True
    for sheet in workbook.worksheets:
        max_row, max_col = sheet.max_row, sheet.max_column
        while max_row > 1 and all(sheet.cell(max_row, c).value is None
                                  for c in range(1, max_col + 1)):
            max_row -= 1
        while max_col > 1 and all(sheet.cell(r, max_col).value is None
                                  for r in range(1, max_row + 1)):
            max_col -= 1
        if not first_sheet:
            flow.new_page()
        first_sheet = False
        if len(workbook.worksheets) > 1:
            flow.add_text(sheet.title, fontsize=15, bold=True, space_after=10)
        widths = []
        for col in range(1, max_col + 1):
            dim = sheet.column_dimensions.get(get_column_letter(col))
            width_units = dim.width if dim and dim.width else 11
            widths.append(max(42.0, width_units * 7))
        rows = [[_format_cell(sheet.cell(r, c).value) for c in range(1, max_col + 1)]
                for r in range(1, max_row + 1)]
        flow.add_table(rows, col_widths=widths, fontsize=9.5)
    return flow.save(output)


def _pptx_to_pdf(input_path: Path, output: Path) -> Path:
    prs = Presentation(str(input_path))
    slide_w = prs.slide_width / 12700
    slide_h = prs.slide_height / 12700
    doc = pymupdf.open()
    align_map = {PP_ALIGN.CENTER: 1, PP_ALIGN.RIGHT: 2, PP_ALIGN.JUSTIFY: 3}
    for slide in prs.slides:
        page = doc.new_page(width=slide_w, height=slide_h)
        for shape in slide.shapes:
            left = (shape.left or 0) / 12700
            top = (shape.top or 0) / 12700
            width = (shape.width or 0) / 12700
            height = (shape.height or 0) / 12700
            rect = pymupdf.Rect(left, top, left + width, top + height)
            # Isi warna bentuk sederhana.
            try:
                if shape.fill and shape.fill.type is not None and str(shape.fill.type) == "MSO_FILL_TYPE.SOLID (1)":
                    rgb = shape.fill.fore_color.rgb
                    page.draw_rect(rect, color=None,
                                   fill=(rgb[0] / 255, rgb[1] / 255, rgb[2] / 255))
            except Exception:
                pass
            if shape.shape_type == 13 and hasattr(shape, "image"):  # gambar
                try:
                    page.insert_image(rect, stream=shape.image.blob)
                    continue
                except Exception:
                    pass
            if getattr(shape, "has_table", False) and shape.has_table:
                table = shape.table
                rows = [[cell.text for cell in row.cells] for row in table.rows]
                cols = max((len(r) for r in rows), default=1)
                col_w = width / cols
                row_h = height / max(1, len(rows))
                for r, row in enumerate(rows):
                    for c, value in enumerate(row):
                        cell_rect = pymupdf.Rect(left + c * col_w, top + r * row_h,
                                                 left + (c + 1) * col_w,
                                                 top + (r + 1) * row_h)
                        page.draw_rect(cell_rect, color=(0.75, 0.77, 0.80), width=0.6)
                        page.insert_textbox(cell_rect + (4, 3, -4, -3), value,
                                            fontsize=11, fontname="helv")
                continue
            if getattr(shape, "has_text_frame", False) and shape.has_text_frame:
                y = top
                for paragraph in shape.text_frame.paragraphs:
                    text = "".join(run.text for run in paragraph.runs)
                    if not text.strip():
                        y += 10
                        continue
                    sizes = [run.font.size.pt for run in paragraph.runs if run.font.size]
                    fontsize = sizes[0] if sizes else 18
                    bold = any(run.font.bold for run in paragraph.runs)
                    italic = any(run.font.italic for run in paragraph.runs)
                    color = (0, 0, 0)
                    for run in paragraph.runs:
                        try:
                            rgb = run.font.color.rgb
                            if rgb is not None:
                                color = (rgb[0] / 255, rgb[1] / 255, rgb[2] / 255)
                                break
                        except Exception:
                            continue
                    lines = _wrap(text, _font_name(bold, italic), fontsize, max(20, width - 8))
                    for line in lines:
                        if y + fontsize > top + height + fontsize:
                            break
                        align = align_map.get(paragraph.alignment, 0)
                        line_width = pymupdf.get_text_length(
                            line, fontname=_font_name(bold, italic), fontsize=fontsize)
                        x = left + 4
                        if align == 1:
                            x = left + (width - line_width) / 2
                        elif align == 2:
                            x = left + width - line_width - 4
                        page.insert_text((x, y + fontsize), line, fontsize=fontsize,
                                         fontname=_font_name(bold, italic), color=color)
                        y += fontsize * 1.25
    doc.save(str(output), garbage=4, deflate=True)
    doc.close()
    return output


_FALLBACK = {".docx": _docx_to_pdf, ".xlsx": _xlsx_to_pdf, ".pptx": _pptx_to_pdf}


def office_to_pdf(input_path: str | Path, output: str | Path,
                  prefer_libreoffice: bool = True) -> tuple[Path, str]:
    """Konversi file Office ke PDF. Mengembalikan (path hasil, nama mesin)."""
    input_path, output = Path(input_path), Path(output)
    suffix = input_path.suffix.lower()
    if suffix not in SUPPORTED:
        raise ValueError("Format yang didukung: .docx, .xlsx, dan .pptx.")
    if prefer_libreoffice:
        soffice = find_libreoffice()
        if soffice:
            try:
                return _convert_with_libreoffice(soffice, input_path, output), "LibreOffice"
            except Exception:
                pass  # lanjut ke mesin bawaan
    return _FALLBACK[suffix](input_path, output), "mesin bawaan PDFKu"

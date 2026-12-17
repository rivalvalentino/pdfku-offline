"""Konversi PDF ke Word, Excel, dan PowerPoint secara offline.

Pendekatan:
- Word: teks diambil per blok dengan ukuran/gaya font mendekati aslinya,
  gambar tertanam ikut disisipkan. Hasilnya bisa diedit.
- Excel: tabel dideteksi dari garis/kolom PDF. Bila tidak ada tabel,
  baris teks ditulis sebagai baris spreadsheet.
- PowerPoint: mode "editable" menempatkan kotak teks dan gambar sesuai
  posisi halaman; mode "gambar" menempelkan render halaman penuh sehingga
  tampilannya persis sama tetapi tidak bisa diedit per teks.

PDF hasil pindaian (scan) tidak punya lapisan teks, jadi perlu OCR terlebih
dahulu. Itu direncanakan sebagai tahap terpisah.
"""
from __future__ import annotations

import io
import re
from pathlib import Path

import pymupdf
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from pptx import Presentation
from pptx.dml.color import RGBColor as PptxRGB
from pptx.util import Inches as PptxInches, Pt as PptxPt

from pdf_tools import _open


def _span_color(color_int: int) -> tuple[int, int, int]:
    return ((color_int >> 16) & 255, (color_int >> 8) & 255, color_int & 255)


def _is_bold(font_name: str) -> bool:
    return any(k in font_name.lower() for k in ("bold", "black", "heavy", "semibold"))


def _is_italic(font_name: str) -> bool:
    return any(k in font_name.lower() for k in ("italic", "oblique"))


# ---------------------------------------------------------------- Word
def pdf_to_docx(input_path: str | Path, output: str | Path) -> Path:
    doc = _open(input_path)
    word = Document()
    # Margin wajar untuk dokumen A4.
    for section in word.sections:
        section.top_margin = Inches(0.7)
        section.bottom_margin = Inches(0.7)
        section.left_margin = Inches(0.8)
        section.right_margin = Inches(0.8)
    try:
        for page_index, page in enumerate(doc):
            if page_index > 0:
                word.add_page_break()
            data = page.get_text("dict")
            for block in data.get("blocks", []):
                if block.get("type") == 1:  # gambar
                    image_bytes = block.get("image")
                    if image_bytes:
                        bbox = block.get("bbox", (0, 0, 360, 270))
                        width_in = min(6.5, max(0.5, (bbox[2] - bbox[0]) / 72))
                        try:
                            word.add_picture(io.BytesIO(image_bytes), width=Inches(width_in))
                        except Exception:
                            continue
                    continue
                lines = block.get("lines", [])
                if not lines:
                    continue
                max_size = max(
                    (span.get("size", 11) for line in lines for span in line.get("spans", [])),
                    default=11,
                )
                if max_size >= 17:
                    paragraph = word.add_heading(level=1)
                elif max_size >= 13.5:
                    paragraph = word.add_heading(level=2)
                else:
                    paragraph = word.add_paragraph()
                for line_index, line in enumerate(lines):
                    if line_index > 0:
                        paragraph.add_run().add_break()
                    for span in line.get("spans", []):
                        text = span.get("text", "")
                        if not text:
                            continue
                        run = paragraph.add_run(text)
                        run.bold = _is_bold(span.get("font", ""))
                        run.italic = _is_italic(span.get("font", ""))
                        if max_size < 13.5:
                            run.font.size = Pt(max(8, min(28, span.get("size", 11))))
                        r, g, b = _span_color(span.get("color", 0))
                        if (r, g, b) != (0, 0, 0):
                            run.font.color.rgb = RGBColor(r, g, b)
        word.save(str(output))
        return Path(output)
    finally:
        doc.close()


# ---------------------------------------------------------------- Excel
_NUMBER_RE = re.compile(r"^-?\d{1,3}(\.\d{3})*(,\d+)?$|^-?\d+(,\d+)?$|^-?\d+\.\d+$")


def _cell_value(raw):
    if raw is None:
        return None
    text = str(raw).strip()
    if not text:
        return None
    cleaned = text.replace("Rp", "").strip().rstrip("%").strip()
    if _NUMBER_RE.match(cleaned):
        try:
            if "," in cleaned:
                return float(cleaned.replace(".", "").replace(",", "."))
            if cleaned.count(".") == 1 and len(cleaned.rsplit(".", 1)[1]) != 3:
                return float(cleaned)
            return int(cleaned.replace(".", ""))
        except ValueError:
            return text
    return text


def _style_sheet(sheet, rows: list[list]) -> None:
    thin = Side(style="thin", color="D0D5DD")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)
    for row in sheet.iter_rows(min_row=1, max_row=max(1, len(rows)),
                               max_col=max(1, max((len(r) for r in rows), default=1))):
        for cell in row:
            cell.border = border
            cell.alignment = Alignment(vertical="top", wrap_text=True)
            if cell.row == 1:
                cell.font = Font(bold=True, color="FFFFFF")
                cell.fill = PatternFill("solid", fgColor="D92D20")
    widths: dict[int, int] = {}
    for row in rows:
        for idx, value in enumerate(row, start=1):
            widths[idx] = max(widths.get(idx, 10), min(42, len(str(value or "")) + 2))
    for idx, width in widths.items():
        sheet.column_dimensions[get_column_letter(idx)].width = width
    sheet.freeze_panes = "A2"
    sheet.sheet_properties.pageSetUpPr.fitToPage = True


def pdf_to_xlsx(input_path: str | Path, output: str | Path) -> Path:
    doc = _open(input_path)
    workbook = Workbook()
    workbook.remove(workbook.active)
    found_tables = 0
    fallback_pages: list[tuple[int, list[list]]] = []
    try:
        for page_index, page in enumerate(doc, start=1):
            tables = []
            try:
                tables = list(page.find_tables().tables)
            except Exception:
                tables = []
            for table_index, table in enumerate(tables, start=1):
                rows = [[_cell_value(cell) for cell in row] for row in table.extract()]
                rows = [row for row in rows if any(v is not None for v in row)]
                if not rows:
                    continue
                found_tables += 1
                title = f"Halaman {page_index} Tabel {table_index}"[:31]
                sheet = workbook.create_sheet(title)
                for row in rows:
                    sheet.append(row)
                _style_sheet(sheet, rows)
            if not tables:
                lines = [ln.strip() for ln in page.get_text("text").splitlines() if ln.strip()]
                rows = [[_cell_value(part) for part in re.split(r"\t| {2,}", line)]
                        for line in lines]
                if rows:
                    fallback_pages.append((page_index, rows))
        if found_tables == 0:
            for page_index, rows in fallback_pages:
                sheet = workbook.create_sheet(f"Halaman {page_index}"[:31])
                for row in rows:
                    sheet.append(row)
                _style_sheet(sheet, rows)
        if not workbook.sheetnames:
            sheet = workbook.create_sheet("Kosong")
            sheet["A1"] = "Tidak ada teks atau tabel yang ditemukan. PDF ini mungkin hasil pindaian dan memerlukan OCR."
        workbook.save(str(output))
        return Path(output)
    finally:
        doc.close()


# ---------------------------------------------------------------- PowerPoint
def pdf_to_pptx(input_path: str | Path, output: str | Path, mode: str = "editable") -> Path:
    mode = (mode or "editable").strip().lower()
    if mode not in {"editable", "gambar"}:
        raise ValueError("Mode PowerPoint harus 'editable' atau 'gambar'.")
    doc = _open(input_path)
    prs = Presentation()
    prs.slide_width = PptxInches(13.333)
    prs.slide_height = PptxInches(7.5)
    blank = prs.slide_layouts[6]
    slide_w_in, slide_h_in = 13.333, 7.5
    try:
        for page in doc:
            slide = prs.slides.add_slide(blank)
            page_w_in = page.rect.width / 72
            page_h_in = page.rect.height / 72
            scale = min(slide_w_in / page_w_in, slide_h_in / page_h_in)
            offset_x = (slide_w_in - page_w_in * scale) / 2
            offset_y = (slide_h_in - page_h_in * scale) / 2

            def map_x(x_pt: float) -> float:
                return offset_x + (x_pt / 72) * scale

            def map_y(y_pt: float) -> float:
                return offset_y + (y_pt / 72) * scale

            if mode == "gambar":
                pix = page.get_pixmap(matrix=pymupdf.Matrix(200 / 72, 200 / 72), alpha=False)
                slide.shapes.add_picture(
                    io.BytesIO(pix.tobytes("png")),
                    PptxInches(offset_x), PptxInches(offset_y),
                    width=PptxInches(page_w_in * scale),
                    height=PptxInches(page_h_in * scale),
                )
                continue

            data = page.get_text("dict")
            for block in data.get("blocks", []):
                bbox = block.get("bbox", (0, 0, 100, 40))
                left, top = map_x(bbox[0]), map_y(bbox[1])
                width = max(0.2, ((bbox[2] - bbox[0]) / 72) * scale)
                height = max(0.15, ((bbox[3] - bbox[1]) / 72) * scale)
                if block.get("type") == 1:
                    image_bytes = block.get("image")
                    if image_bytes:
                        try:
                            slide.shapes.add_picture(
                                io.BytesIO(image_bytes), PptxInches(left), PptxInches(top),
                                width=PptxInches(width), height=PptxInches(height))
                        except Exception:
                            continue
                    continue
                lines = block.get("lines", [])
                if not lines:
                    continue
                textbox = slide.shapes.add_textbox(
                    PptxInches(left), PptxInches(top),
                    PptxInches(width + 0.15), PptxInches(height + 0.1))
                frame = textbox.text_frame
                frame.word_wrap = True
                for line_index, line in enumerate(lines):
                    paragraph = frame.paragraphs[0] if line_index == 0 else frame.add_paragraph()
                    for span in line.get("spans", []):
                        text = span.get("text", "")
                        if not text:
                            continue
                        run = paragraph.add_run()
                        run.text = text
                        run.font.size = PptxPt(max(6, span.get("size", 12) * scale))
                        run.font.bold = _is_bold(span.get("font", ""))
                        run.font.italic = _is_italic(span.get("font", ""))
                        r, g, b = _span_color(span.get("color", 0))
                        run.font.color.rgb = PptxRGB(r, g, b)
        prs.core_properties.title = Path(input_path).stem
        prs.save(str(output))
        return Path(output)
    finally:
        doc.close()

"""Mesin proses batch: banyak file sekaligus dengan satu alat.

Prinsipnya:
- Nama hasil otomatis dari nama file asal + akhiran alat.
- File yang sudah ada tidak pernah ditimpa; nama diberi nomor urut.
- Satu file gagal tidak menghentikan file berikutnya.
- Proses bisa dibatalkan di antara file.
- Di akhir ditulis laporan teks berisi hasil tiap file.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Callable

# alat -> (akhiran nama hasil, ekstensi hasil, hasil berupa folder?)
OUTPUT_RULES: dict[str, tuple[str, str, bool]] = {
    "split": ("-pisah", "", True),
    "extract": ("-halaman", ".pdf", False),
    "delete": ("-tanpa-halaman", ".pdf", False),
    "reorder": ("-urut", ".pdf", False),
    "rotate": ("-putar", ".pdf", False),
    "compress": ("-kompres", ".pdf", False),
    "pdf_images": ("-gambar", "", True),
    "extract_images": ("-gambar-tertanam", "", True),
    "pdf_word": ("", ".docx", False),
    "pdf_excel": ("", ".xlsx", False),
    "pdf_pptx": ("", ".pptx", False),
    "word_pdf": ("", ".pdf", False),
    "excel_pdf": ("", ".pdf", False),
    "pptx_pdf": ("", ".pdf", False),
    "text": ("", ".txt", False),
    "markdown": ("", ".md", False),
    "watermark": ("-watermark", ".pdf", False),
    "page_numbers": ("-nomor-halaman", ".pdf", False),
    "crop": ("-crop", ".pdf", False),
    "protect": ("-terkunci", ".pdf", False),
    "unlock": ("-terbuka", ".pdf", False),
    "ocr_pdf": ("-ocr", ".pdf", False),
    "ocr_text": ("-ocr", ".txt", False),
    "info": ("-info", ".txt", False),
}

# Alat yang menggabungkan banyak file menjadi satu hasil, bukan batch.
COMBINE_TOOLS = {"merge", "images_pdf"}


@dataclass
class BatchItem:
    source: Path
    destination: Path | None = None
    success: bool = False
    message: str = ""


@dataclass
class BatchReport:
    items: list[BatchItem] = field(default_factory=list)
    cancelled: bool = False

    @property
    def succeeded(self) -> int:
        return sum(1 for item in self.items if item.success)

    @property
    def failed(self) -> int:
        return sum(1 for item in self.items if not item.success)

    def summary(self) -> str:
        text = f"{self.succeeded} berhasil, {self.failed} gagal"
        if self.cancelled:
            text += " (dibatalkan di tengah jalan)"
        return text


def unique_path(path: Path) -> Path:
    """Kembalikan path yang belum ada, dengan nomor urut bila perlu."""
    if not path.exists():
        return path
    counter = 2
    while True:
        candidate = path.with_name(f"{path.stem} ({counter}){path.suffix}")
        if not candidate.exists():
            return candidate
        counter += 1


def destination_for(tool: str, source: Path, output_dir: Path) -> Path:
    suffix, extension, _is_folder = OUTPUT_RULES.get(tool, ("-hasil", ".pdf", False))
    return unique_path(output_dir / f"{source.stem}{suffix}{extension}")


def run_batch(
    tool: str,
    sources: list[str | Path],
    output_dir: str | Path,
    process_one: Callable[[Path, Path], str],
    on_progress: Callable[[int, int, Path], None] | None = None,
    should_cancel: Callable[[], bool] | None = None,
) -> BatchReport:
    """Jalankan process_one(sumber, tujuan) untuk tiap file.

    process_one mengembalikan pesan singkat untuk laporan dan boleh
    melempar exception; kegagalan satu file dicatat lalu lanjut ke file
    berikutnya.
    """
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    report = BatchReport()
    total = len(sources)
    for index, source_value in enumerate(sources, start=1):
        source = Path(source_value)
        if should_cancel and should_cancel():
            report.cancelled = True
            break
        if on_progress:
            on_progress(index, total, source)
        destination = destination_for(tool, source, output_dir)
        item = BatchItem(source=source, destination=destination)
        try:
            if OUTPUT_RULES.get(tool, ("", "", False))[2]:
                destination.mkdir(parents=True, exist_ok=True)
            item.message = process_one(source, destination) or "Selesai."
            item.success = True
        except Exception as exc:  # satu file gagal, batch tetap jalan
            item.message = str(exc)
            item.success = False
        report.items.append(item)
    return report


def write_report(report: BatchReport, tool_title: str, output_dir: str | Path) -> Path:
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    path = unique_path(output_dir / "laporan-batch.txt")
    lines = [
        f"Laporan proses batch: {tool_title}",
        f"Waktu: {datetime.now().strftime('%d/%m/%Y %H:%M:%S')}",
        f"Hasil: {report.summary()} dari {len(report.items)} file yang diproses.",
        "",
    ]
    for item in report.items:
        status = "BERHASIL" if item.success else "GAGAL"
        lines.append(f"[{status}] {item.source.name}")
        if item.destination:
            lines.append(f"    Hasil : {item.destination}")
        if item.message:
            lines.append(f"    Catatan: {item.message}")
    path.write_text("\n".join(lines), encoding="utf-8")
    return path

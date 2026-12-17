"""Mesin atur halaman visual.

Setiap thumbnail diwakili PageItem: dari file mana, halaman ke berapa, dan
tambahan rotasi. Urutan daftar PageItem adalah urutan halaman hasil akhir,
sehingga menyeret thumbnail cukup mengubah urutan daftar ini. Halaman juga
bisa berasal dari PDF lain, diduplikat, diputar, atau dihapus.
"""
from __future__ import annotations

import itertools
from dataclasses import dataclass, replace
from pathlib import Path

import pymupdf

from pdf_tools import _open

_uid_counter = itertools.count(1)


@dataclass
class PageItem:
    source: str
    page_index: int  # indeks halaman di file sumber, berbasis 0
    rotation: int = 0  # tambahan rotasi kelipatan 90 derajat
    uid: int = 0

    def __post_init__(self):
        if not self.uid:
            self.uid = next(_uid_counter)

    def clone(self) -> "PageItem":
        return replace(self, uid=next(_uid_counter))

    @property
    def label(self) -> str:
        return f"{Path(self.source).name} • halaman {self.page_index + 1}"


def items_from_pdf(path: str | Path) -> list[PageItem]:
    doc = _open(path)
    try:
        return [PageItem(str(path), i) for i in range(doc.page_count)]
    finally:
        doc.close()


def move_items(items: list[PageItem], moving_uids: set[int],
               target_index: int) -> list[PageItem]:
    """Pindahkan item terpilih (urutan relatif dipertahankan) ke posisi target.

    target_index adalah posisi sisip pada daftar sebelum pemindahan,
    0 berarti paling depan dan len(items) berarti paling belakang.
    """
    moving = [item for item in items if item.uid in moving_uids]
    if not moving:
        return list(items)
    remaining = [item for item in items if item.uid not in moving_uids]
    # Sesuaikan target karena item yang dipindah keluar dari daftar.
    removed_before = sum(1 for item in items[:target_index]
                         if item.uid in moving_uids)
    insert_at = max(0, min(len(remaining), target_index - removed_before))
    return remaining[:insert_at] + moving + remaining[insert_at:]


def save_organized(items: list[PageItem], output: str | Path) -> Path:
    if not items:
        raise ValueError("Tidak ada halaman tersisa untuk disimpan.")
    documents: dict[str, pymupdf.Document] = {}
    out = pymupdf.open()
    try:
        for item in items:
            if item.source not in documents:
                documents[item.source] = _open(item.source)
            source_doc = documents[item.source]
            if item.page_index < 0 or item.page_index >= source_doc.page_count:
                raise ValueError(
                    f"Halaman {item.page_index + 1} tidak ada di {Path(item.source).name}.")
            before = out.page_count
            out.insert_pdf(source_doc, from_page=item.page_index,
                           to_page=item.page_index)
            if item.rotation % 360:
                page = out[before]
                page.set_rotation((page.rotation + item.rotation) % 360)
        out.save(str(output), garbage=4, deflate=True)
        return Path(output)
    finally:
        out.close()
        for doc in documents.values():
            doc.close()

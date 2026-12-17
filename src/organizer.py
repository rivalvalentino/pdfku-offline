"""Jendela atur halaman visual: seret thumbnail untuk mengurutkan halaman."""
from __future__ import annotations

import io
import tkinter as tk
from dataclasses import replace
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from PIL import Image

import edit_tools
import organize_tools
from organize_tools import PageItem

RED = "#d92d20"
CELL_W = 158
CELL_H = 212
GAP = 16
THUMB_W = 118
THUMB_H = 150


class PageOrganizer(tk.Toplevel):
    def __init__(self, parent, pdf_path: str, on_saved=None):
        super().__init__(parent)
        self.pdf_path = pdf_path
        self.on_saved = on_saved
        self.title(f"Atur Halaman - {Path(pdf_path).name}")
        self.geometry("1120x800")
        self.minsize(760, 560)
        self.configure(bg="#eef1f6")

        self.items: list[PageItem] = organize_tools.items_from_pdf(pdf_path)
        self.original_items = [replace(item) for item in self.items]
        self.selected: set[int] = set()
        self.undo_stack: list[list[PageItem]] = []
        self.saved_signature = self._signature()
        self.thumb_cache: dict = {}
        self.drag_uids: set[int] = set()
        self.drag_start: tuple[float, float] | None = None
        self.dragging = False
        self.insert_index: int | None = None
        self.ghost_items: list[int] = []

        self._build_ui()
        self.after_idle(self._draw)
        self.protocol("WM_DELETE_WINDOW", self._close)

    # ------------------------------------------------------------ UI
    def _build_ui(self):
        toolbar = tk.Frame(self, bg="#ffffff", highlightbackground="#e4e7ec",
                           highlightthickness=1)
        toolbar.pack(fill="x", padx=16, pady=(16, 10))
        tk.Label(toolbar, text="Seret thumbnail untuk mengubah urutan halaman",
                 bg="#ffffff", fg="#171a21", font=("Segoe UI", 13, "bold")).pack(
                     anchor="w", padx=18, pady=(14, 2))
        tk.Label(toolbar,
                 text="Klik untuk memilih, Shift+klik untuk memilih banyak, "
                      "klik dua kali untuk pratinjau besar.",
                 bg="#ffffff", fg="#667085", font=("Segoe UI", 9)).pack(
                     anchor="w", padx=18, pady=(0, 10))
        row = tk.Frame(toolbar, bg="#ffffff")
        row.pack(fill="x", padx=18, pady=(0, 14))
        ttk.Button(row, text="⟲ Putar Kiri", command=lambda: self._rotate(-90)).pack(side="left")
        ttk.Button(row, text="⟳ Putar Kanan", command=lambda: self._rotate(90)).pack(side="left", padx=(8, 0))
        ttk.Button(row, text="Duplikat", command=self._duplicate).pack(side="left", padx=(8, 0))
        ttk.Button(row, text="Hapus", command=self._delete).pack(side="left", padx=(8, 0))
        ttk.Button(row, text="Tambah PDF Lain", command=self._add_pages).pack(side="left", padx=(8, 0))
        ttk.Button(row, text="Urungkan", command=self._undo).pack(side="left", padx=(8, 0))
        ttk.Button(row, text="Reset", command=self._reset).pack(side="left", padx=(8, 0))
        save = tk.Button(row, text="Simpan Sebagai...", command=self._save,
                         bg=RED, fg="white", borderwidth=0,
                         font=("Segoe UI", 10, "bold"), padx=16, pady=6, cursor="hand2")
        save.pack(side="right")

        frame = tk.Frame(self, bg="#ffffff", highlightbackground="#e4e7ec",
                         highlightthickness=1)
        frame.pack(fill="both", expand=True, padx=16, pady=(0, 10))
        self.canvas = tk.Canvas(frame, bg="#f8f9fb", highlightthickness=0)
        scroll = ttk.Scrollbar(frame, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=scroll.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        self.canvas.bind("<Configure>", lambda _e: self._draw())
        self.canvas.bind("<ButtonPress-1>", self._on_press)
        self.canvas.bind("<Shift-ButtonPress-1>", self._on_shift_press)
        self.canvas.bind("<B1-Motion>", self._on_drag)
        self.canvas.bind("<ButtonRelease-1>", self._on_release)
        self.canvas.bind("<Double-Button-1>", self._on_double_click)
        self.canvas.bind("<MouseWheel>",
                         lambda e: self.canvas.yview_scroll(int(-e.delta / 120), "units"))
        self.bind("<Delete>", lambda _e: self._delete())
        self.bind("<Control-z>", lambda _e: self._undo())

        self.status = tk.Label(self, text="", anchor="w", bg="#ffffff",
                               font=("Segoe UI", 10), padx=16, pady=9)
        self.status.pack(fill="x", padx=16, pady=(0, 16))
        self._update_status()

    def _signature(self):
        return tuple((i.source, i.page_index, i.rotation) for i in self.items)

    def _update_status(self, message: str = ""):
        base = f"{len(self.items)} halaman"
        if self.selected:
            base += f" • {len(self.selected)} dipilih"
        self.status.config(text=message or base)

    # ------------------------------------------------------------ Gambar grid
    def _columns(self) -> int:
        width = max(300, self.canvas.winfo_width())
        return max(1, (width - GAP) // (CELL_W + GAP))

    def _cell_origin(self, index: int) -> tuple[float, float]:
        cols = self._columns()
        row, col = divmod(index, cols)
        return (GAP + col * (CELL_W + GAP), GAP + row * (CELL_H + GAP))

    def _thumbnail(self, item: PageItem):
        key = (item.source, item.page_index, item.rotation % 360)
        if key not in self.thumb_cache:
            png, _w, _h = edit_tools.render_page_png(item.source, item.page_index, dpi=72)
            image = Image.open(io.BytesIO(png)).convert("RGB")
            if item.rotation % 360:
                image = image.rotate(-item.rotation, expand=True, fillcolor="white")
            image.thumbnail((THUMB_W, THUMB_H))
            buffer = io.BytesIO()
            image.save(buffer, format="PNG")
            self.thumb_cache[key] = tk.PhotoImage(data=buffer.getvalue())
        return self.thumb_cache[key]

    def _draw(self):
        if not hasattr(self, "canvas"):
            return
        self.canvas.delete("all")
        cols = self._columns()
        rows = (len(self.items) + cols - 1) // cols if self.items else 1
        total_h = GAP + rows * (CELL_H + GAP)
        self.canvas.configure(scrollregion=(0, 0, self.canvas.winfo_width(), total_h))
        for index, item in enumerate(self.items):
            x, y = self._cell_origin(index)
            selected = item.uid in self.selected
            being_dragged = self.dragging and item.uid in self.drag_uids
            self.canvas.create_rectangle(
                x + 3, y + 4, x + CELL_W + 3, y + CELL_H + 4,
                fill="#dfe4ee", outline="")
            self.canvas.create_rectangle(
                x, y, x + CELL_W, y + CELL_H,
                fill="#fff1f0" if selected else "#ffffff",
                outline=RED if selected else "#d0d5dd",
                width=3 if selected else 1)
            try:
                photo = self._thumbnail(item)
                img_x = x + CELL_W / 2
                img_y = y + 12 + THUMB_H / 2
                self.canvas.create_rectangle(
                    img_x - photo.width() / 2, img_y - photo.height() / 2,
                    img_x + photo.width() / 2, img_y + photo.height() / 2,
                    fill="#ffffff", outline="#d0d5dd")
                self.canvas.create_image(
                    img_x, img_y, image=photo,
                    state="disabled" if being_dragged else "normal")
            except Exception:
                self.canvas.create_text(x + CELL_W / 2, y + 80, text="📄",
                                        font=("Segoe UI", 30), fill="#98a2b3")
            # Nomor posisi hasil akhir
            self.canvas.create_oval(x + 8, y + 8, x + 34, y + 34,
                                    fill=RED, outline="")
            self.canvas.create_text(x + 21, y + 21, text=str(index + 1),
                                    fill="white", font=("Segoe UI", 10, "bold"))
            source_name = Path(item.source).name
            if len(source_name) > 22:
                source_name = source_name[:19] + "..."
            self.canvas.create_text(
                x + CELL_W / 2, y + CELL_H - 30,
                text=f"Halaman asli {item.page_index + 1}",
                font=("Segoe UI", 9, "bold"), fill="#171a21")
            self.canvas.create_text(
                x + CELL_W / 2, y + CELL_H - 14, text=source_name,
                font=("Segoe UI", 8), fill="#667085")
        if self.dragging and self.insert_index is not None:
            self._draw_insertion_line(self.insert_index)

    def _draw_insertion_line(self, index: int):
        cols = self._columns()
        if index >= len(self.items):
            x, y = self._cell_origin(max(0, len(self.items) - 1))
            line_x = x + CELL_W + GAP / 2
            if len(self.items) % cols == 0 and self.items:
                x, y = self._cell_origin(len(self.items))
                line_x = x - GAP / 2
        else:
            x, y = self._cell_origin(index)
            line_x = x - GAP / 2
        self.canvas.create_line(line_x, y, line_x, y + CELL_H,
                                fill=RED, width=4)

    # ------------------------------------------------------------ Interaksi seret
    def _index_at(self, event) -> int | None:
        x = self.canvas.canvasx(event.x)
        y = self.canvas.canvasy(event.y)
        cols = self._columns()
        col = int((x - GAP) // (CELL_W + GAP))
        row = int((y - GAP) // (CELL_H + GAP))
        if col < 0 or col >= cols or row < 0:
            return None
        index = row * cols + col
        return index if index < len(self.items) else None

    def _insert_index_at(self, event) -> int:
        x = self.canvas.canvasx(event.x)
        y = self.canvas.canvasy(event.y)
        cols = self._columns()
        col = int((x - GAP + (CELL_W + GAP) / 2) // (CELL_W + GAP))
        row = int((y - GAP) // (CELL_H + GAP))
        col = max(0, min(cols, col))
        row = max(0, row)
        return max(0, min(len(self.items), row * cols + col))

    def _on_press(self, event):
        index = self._index_at(event)
        if index is None:
            self.selected = set()
            self._draw()
            self._update_status()
            return
        item = self.items[index]
        if item.uid not in self.selected:
            self.selected = {item.uid}
        self.drag_uids = set(self.selected)
        self.drag_start = (event.x, event.y)
        self.dragging = False
        self._draw()
        self._update_status()

    def _on_shift_press(self, event):
        index = self._index_at(event)
        if index is None:
            return
        uid = self.items[index].uid
        if uid in self.selected:
            self.selected.remove(uid)
        else:
            self.selected.add(uid)
        self.drag_uids = set()
        self.drag_start = None
        self._draw()
        self._update_status()

    def _on_drag(self, event):
        if self.drag_start is None or not self.drag_uids:
            return
        if not self.dragging:
            dx = event.x - self.drag_start[0]
            dy = event.y - self.drag_start[1]
            if dx * dx + dy * dy < 36:
                return
            self.dragging = True
        self.insert_index = self._insert_index_at(event)
        self._draw()
        # Bayangan kartu yang sedang diseret
        x = self.canvas.canvasx(event.x)
        y = self.canvas.canvasy(event.y)
        self.canvas.create_rectangle(
            x - CELL_W / 2, y - 40, x + CELL_W / 2, y + CELL_H - 40,
            fill="#ffffff", outline=RED, width=2, stipple="gray75")
        label = (f"{len(self.drag_uids)} halaman" if len(self.drag_uids) > 1
                 else "1 halaman")
        self.canvas.create_text(x, y + 40, text=label,
                                font=("Segoe UI", 11, "bold"), fill=RED)

    def _on_release(self, event):
        if self.dragging and self.insert_index is not None:
            self._push_undo()
            self.items = organize_tools.move_items(
                self.items, self.drag_uids, self.insert_index)
            self._update_status(
                f"Urutan diubah. Sekarang {len(self.items)} halaman; "
                "klik Simpan Sebagai untuk menerapkannya.")
        self.dragging = False
        self.drag_start = None
        self.drag_uids = set()
        self.insert_index = None
        self._draw()

    def _on_double_click(self, event):
        index = self._index_at(event)
        if index is None:
            return
        item = self.items[index]
        window = tk.Toplevel(self)
        window.title(item.label)
        png, _w, _h = edit_tools.render_page_png(item.source, item.page_index, dpi=130)
        image = Image.open(io.BytesIO(png)).convert("RGB")
        if item.rotation % 360:
            image = image.rotate(-item.rotation, expand=True, fillcolor="white")
        image.thumbnail((760, 920))
        buffer = io.BytesIO()
        image.save(buffer, format="PNG")
        photo = tk.PhotoImage(data=buffer.getvalue())
        label = tk.Label(window, image=photo, bg="#eef1f6")
        label.image = photo
        label.pack()

    # ------------------------------------------------------------ Aksi
    def _push_undo(self):
        self.undo_stack.append([replace(item) for item in self.items])
        if len(self.undo_stack) > 50:
            self.undo_stack.pop(0)

    def _require_selection(self) -> bool:
        if not self.selected:
            self._update_status("Pilih halaman dulu dengan mengklik thumbnail-nya.")
            return False
        return True

    def _rotate(self, degrees: int):
        if not self._require_selection():
            return
        self._push_undo()
        for item in self.items:
            if item.uid in self.selected:
                item.rotation = (item.rotation + degrees) % 360
        self._draw()
        self._update_status(f"{len(self.selected)} halaman diputar {abs(degrees)} derajat.")

    def _duplicate(self):
        if not self._require_selection():
            return
        self._push_undo()
        new_items: list[PageItem] = []
        clones: set[int] = set()
        for item in self.items:
            new_items.append(item)
            if item.uid in self.selected:
                clone = item.clone()
                clones.add(clone.uid)
                new_items.append(clone)
        self.items = new_items
        self.selected = clones
        self._draw()
        self._update_status(f"Halaman diduplikat. Sekarang {len(self.items)} halaman.")

    def _delete(self):
        if not self._require_selection():
            return
        if len(self.selected) >= len(self.items):
            messagebox.showwarning(
                "Atur Halaman", "Tidak bisa menghapus semua halaman.", parent=self)
            return
        self._push_undo()
        removed = len(self.selected)
        self.items = [item for item in self.items if item.uid not in self.selected]
        self.selected = set()
        self._draw()
        self._update_status(f"{removed} halaman dihapus. Tersisa {len(self.items)} halaman.")

    def _add_pages(self):
        path = filedialog.askopenfilename(
            parent=self, title="Pilih PDF untuk ditambahkan halamannya",
            filetypes=[("PDF", "*.pdf"), ("Semua file", "*.*")])
        if not path:
            return
        try:
            added = organize_tools.items_from_pdf(path)
        except Exception as exc:
            messagebox.showerror("Atur Halaman", f"Tidak bisa membuka PDF itu: {exc}",
                                 parent=self)
            return
        self._push_undo()
        self.items.extend(added)
        self.selected = {item.uid for item in added}
        self._draw()
        self._update_status(
            f"{len(added)} halaman dari {Path(path).name} ditambahkan di akhir. "
            "Seret untuk memindahkannya.")

    def _undo(self):
        if not self.undo_stack:
            self._update_status("Tidak ada perubahan untuk diurungkan.")
            return
        self.items = self.undo_stack.pop()
        self.selected = set()
        self._draw()
        self._update_status("Perubahan terakhir diurungkan.")

    def _reset(self):
        self._push_undo()
        self.items = [replace(item) for item in self.original_items]
        self.selected = set()
        self._draw()
        self._update_status("Urutan dikembalikan seperti file asli.")

    def _save(self):
        if not self.items:
            messagebox.showwarning("Atur Halaman", "Tidak ada halaman tersisa.", parent=self)
            return
        output = filedialog.asksaveasfilename(
            parent=self, title="Simpan PDF hasil atur halaman",
            initialfile=f"{Path(self.pdf_path).stem}-atur.pdf",
            defaultextension=".pdf", filetypes=[("PDF", "*.pdf")])
        if not output:
            return
        try:
            organize_tools.save_organized(self.items, output)
        except Exception as exc:
            messagebox.showerror("Atur Halaman", f"Gagal menyimpan: {exc}", parent=self)
            return
        self.saved_signature = self._signature()
        self._update_status(f"Tersimpan di {output}. File asli tidak diubah.")
        messagebox.showinfo("Atur Halaman", f"Hasil tersimpan di {output}.", parent=self)
        if self.on_saved:
            self.on_saved(output)

    def _close(self):
        if self._signature() != self.saved_signature:
            if not messagebox.askyesno(
                    "Atur Halaman",
                    "Ada perubahan urutan yang belum disimpan. Tetap tutup?",
                    parent=self):
                return
        self.destroy()

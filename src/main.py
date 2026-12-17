"""PDFKu Offline - aplikasi desktop PDF untuk Windows (100% offline)."""
from __future__ import annotations

import io
import os
import threading
import traceback
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from PIL import Image

try:
    from tkinterdnd2 import DND_FILES, TkinterDnD
    BaseTk = TkinterDnD.Tk
    HAS_DND = True
except Exception:  # drag-and-drop bersifat tambahan, bukan keharusan
    BaseTk = tk.Tk
    HAS_DND = False

import batch_tools
import edit_tools
import editor
import ocr_tools
import office_to_pdf
import office_convert
import organizer
import pdf_tools

APP_NAME = "PDFKu Offline"
RED = "#d92d20"
DARK = "#1f2430"
BG = "#f6f7f9"
CARD = "#ffffff"
TEXT = "#171a21"
MUTED = "#667085"

# id: (judul, deskripsi, jenis input, label parameter, contoh parameter)
TOOLS = {
    "merge": ("Gabung PDF", "Gabungkan beberapa PDF menjadi satu file, sesuai urutan pilihan.", "pdf-multi", "", ""),
    "split": ("Pisah PDF", "Pisahkan setiap halaman menjadi file PDF tersendiri.", "pdf", "", ""),
    "extract": ("Ambil Halaman", "Ambil halaman tertentu menjadi PDF baru.", "pdf", "Halaman", "1,3,5-7"),
    "delete": ("Hapus Halaman", "Hapus halaman tertentu dari PDF.", "pdf", "Halaman yang dihapus", "2,4"),
    "reorder": ("Urutkan Halaman", "Susun ulang urutan halaman.", "pdf", "Urutan baru", "3,1,2"),
    "organize_visual": ("Atur Halaman Visual", "Lihat semua halaman sebagai thumbnail lalu seret untuk mengubah urutannya. Bisa juga memutar, menghapus, menduplikat, dan menambah halaman dari PDF lain. File asli tidak diubah.", "pdf", "", ""),
    "rotate": ("Putar PDF", "Putar semua halaman 90, 180, atau 270 derajat.", "pdf", "Derajat", "90"),
    "compress": ("Kompres PDF", "Kecilkan ukuran file PDF.", "pdf", "Kualitas gambar (30-95)", "72"),
    "pdf_images": ("PDF ke Gambar", "Ubah setiap halaman menjadi PNG atau JPG.", "pdf", "Format / DPI", "png / 200"),
    "images_pdf": ("Gambar ke PDF", "Ubah JPG/PNG menjadi satu PDF.", "image-multi", "", ""),
    "extract_images": ("Ambil Gambar dari PDF", "Ekstrak gambar yang tertanam di dalam PDF.", "pdf", "", ""),
    "edit_pdf": ("Edit PDF & Tanda Tangan", "Buka editor visual: tambah teks, gambar, persegi, stabilo, garis, coretan, dan tanda tangan gambar atau ketik langsung di atas pratinjau halaman. File asli tidak diubah; hasil disimpan sebagai file baru.", "pdf", "", ""),
    "pdf_word": ("PDF ke Word", "Ubah PDF menjadi dokumen Word (.docx) yang bisa diedit, lengkap dengan gambar tertanam.", "pdf", "", ""),
    "pdf_excel": ("PDF ke Excel", "Ambil tabel dari PDF menjadi spreadsheet Excel (.xlsx). Bila tidak ada tabel, baris teks yang ditulis.", "pdf", "", ""),
    "pdf_pptx": ("PDF ke PowerPoint", "Ubah setiap halaman PDF menjadi slide PowerPoint (.pptx). Mode editable bisa diedit per teks, mode gambar tampil persis seperti aslinya.", "pdf", "Mode (editable / gambar)", "editable"),
    "word_pdf": ("Word ke PDF", "Ubah dokumen Word (.docx) menjadi PDF. Memakai LibreOffice bila terpasang agar hasilnya paling mirip asli, selain itu memakai mesin bawaan.", "docx", "", ""),
    "excel_pdf": ("Excel ke PDF", "Ubah spreadsheet Excel (.xlsx) menjadi PDF, satu sheet per halaman.", "xlsx", "", ""),
    "pptx_pdf": ("PowerPoint ke PDF", "Ubah presentasi PowerPoint (.pptx) menjadi PDF, satu slide per halaman.", "pptx", "", ""),
    "text": ("PDF ke Teks", "Ambil teks dari PDF menjadi file .txt.", "pdf", "", ""),
    "markdown": ("PDF ke Markdown", "Ubah isi teks PDF menjadi file .md per halaman.", "pdf", "", ""),
    "watermark": ("Watermark", "Tambahkan watermark teks miring di setiap halaman.", "pdf", "Teks watermark", "RAHASIA"),
    "page_numbers": ("Nomor Halaman", "Tambahkan nomor halaman di bagian bawah tengah.", "pdf", "Nomor awal", "1"),
    "crop": ("Potong Margin", "Potong margin semua halaman (dalam point, 72 point = 1 inci).", "pdf", "Margin", "36"),
    "protect": ("Kunci PDF", "Lindungi PDF dengan kata sandi (AES-256).", "pdf", "Kata sandi", ""),
    "unlock": ("Buka Kunci PDF", "Hapus kata sandi PDF yang kamu ketahui.", "pdf", "Kata sandi saat ini", ""),
    "ocr_pdf": ("OCR PDF Hasil Scan", "Kenali teks pada PDF hasil pindaian dan tambahkan lapisan teks, sehingga PDF bisa dicari dan teksnya bisa disalin. Tampilan asli tidak berubah.", "pdf", "Resolusi DPI / kepercayaan minimum", "300 / 0.5"),
    "ocr_text": ("OCR ke Teks", "Kenali teks pada PDF hasil pindaian dan simpan sebagai file teks (.txt).", "pdf", "Resolusi DPI / kepercayaan minimum", "300 / 0.5"),
    "info": ("Info PDF", "Lihat jumlah halaman, ukuran, dan metadata PDF.", "pdf", "", ""),
}


CATEGORIES = [
    ("Organisasi PDF", ["merge", "split", "extract", "delete", "reorder",
                         "organize_visual", "rotate"]),
    ("Konversi", ["pdf_images", "images_pdf", "extract_images", "pdf_word",
                  "pdf_excel", "pdf_pptx", "word_pdf", "excel_pdf", "pptx_pdf",
                  "text", "markdown"]),
    ("Edit & Keamanan", ["edit_pdf", "watermark", "page_numbers", "crop",
                         "protect", "unlock"]),
    ("Optimalkan & OCR", ["compress", "ocr_pdf", "ocr_text"]),
    ("Lainnya", ["info"]),
]

TOOL_CATEGORY = {tool: category for category, tools in CATEGORIES for tool in tools}


class App(BaseTk):
    def __init__(self) -> None:
        super().__init__()
        self.title(APP_NAME)
        self.geometry("1260x820")
        self.minsize(1040, 700)
        self.configure(bg=BG)
        self.current_tool = "merge"
        self.selected_files: list[str] = []
        self.cancel_requested = False
        self.tool_buttons: dict[str, tk.Button] = {}
        self.search_var = tk.StringVar()
        self.preview_path: str | None = None
        self.preview_page = 0
        self.preview_total = 0
        self.preview_photo = None
        self._setup_styles()
        self._build_ui()
        self._select_tool("merge")

    def _setup_styles(self) -> None:
        style = ttk.Style(self)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure("TButton", font=("Segoe UI", 10), padding=(12, 7),
                        background="#ffffff", foreground=TEXT,
                        bordercolor="#d0d5dd", focusthickness=0)
        style.map("TButton", background=[("active", "#f2f4f7")])
        style.configure("TEntry", font=("Segoe UI", 11), padding=7,
                        fieldbackground="#ffffff", bordercolor="#d0d5dd")
        style.configure("TCombobox", font=("Segoe UI", 10), padding=5)
        style.configure("Horizontal.TProgressbar", troughcolor="#eaecf0",
                        background=RED, bordercolor="#eaecf0", thickness=6)

    def _build_ui(self) -> None:
        # ---------- Sidebar ----------
        sidebar = tk.Frame(self, bg=DARK, width=292)
        sidebar.pack(side="left", fill="y")
        sidebar.pack_propagate(False)

        logo = tk.Frame(sidebar, bg=DARK)
        logo.pack(fill="x", padx=22, pady=(22, 2))
        tk.Label(logo, text="●", bg=DARK, fg=RED,
                 font=("Segoe UI", 20, "bold")).pack(side="left")
        tk.Label(logo, text=" PDFKu", bg=DARK, fg="white",
                 font=("Segoe UI", 24, "bold")).pack(side="left")
        tk.Label(sidebar, text="Alat PDF lengkap, 100% offline",
                 bg=DARK, fg="#98a2b3", font=("Segoe UI", 9)).pack(
                     anchor="w", padx=24, pady=(0, 16))

        search = ttk.Entry(sidebar, textvariable=self.search_var)
        search.pack(fill="x", padx=18, pady=(0, 12))
        search.insert(0, "Cari alat...")
        search.bind("<FocusIn>", lambda _e: self._search_focus_in(search))
        search.bind("<FocusOut>", lambda _e: self._search_focus_out(search))
        self.search_var.trace_add("write", lambda *_a: self._rebuild_tool_list())

        list_frame = tk.Frame(sidebar, bg=DARK)
        list_frame.pack(fill="both", expand=True, padx=(10, 4))
        self.tool_canvas = tk.Canvas(list_frame, bg=DARK, highlightthickness=0)
        tool_scroll = ttk.Scrollbar(list_frame, orient="vertical",
                                    command=self.tool_canvas.yview)
        self.tool_canvas.configure(yscrollcommand=tool_scroll.set)
        self.tool_canvas.pack(side="left", fill="both", expand=True)
        tool_scroll.pack(side="right", fill="y")
        self.tool_list_frame = tk.Frame(self.tool_canvas, bg=DARK)
        self.tool_window = self.tool_canvas.create_window(
            (0, 0), window=self.tool_list_frame, anchor="nw")
        self.tool_list_frame.bind(
            "<Configure>",
            lambda _e: self.tool_canvas.configure(
                scrollregion=self.tool_canvas.bbox("all")))
        self.tool_canvas.bind(
            "<Configure>",
            lambda e: self.tool_canvas.itemconfigure(self.tool_window, width=e.width))
        self.tool_canvas.bind_all(
            "<MouseWheel>",
            lambda e: self.tool_canvas.yview_scroll(int(-e.delta / 120), "units")
            if self.winfo_containing(e.x_root, e.y_root) is not None
            and str(self.winfo_containing(e.x_root, e.y_root)).startswith(
                str(self.tool_canvas)) else None)

        tk.Label(sidebar, text="File tidak pernah meninggalkan komputermu",
                 bg=DARK, fg="#667085", font=("Segoe UI", 8)).pack(
                     anchor="w", padx=22, pady=14)
        self._rebuild_tool_list()

        # ---------- Area utama ----------
        main = tk.Frame(self, bg=BG)
        main.pack(side="right", fill="both", expand=True)

        header = tk.Frame(main, bg=CARD, highlightbackground="#e4e7ec",
                          highlightthickness=1)
        header.pack(fill="x", padx=24, pady=(24, 14))
        title_row = tk.Frame(header, bg=CARD)
        title_row.pack(fill="x", padx=28, pady=(20, 2))
        self.title_label = tk.Label(title_row, text="", bg=CARD, fg=TEXT,
                                    font=("Segoe UI", 24, "bold"))
        self.title_label.pack(side="left")
        self.category_label = tk.Label(title_row, text="", bg="#fff1f0", fg=RED,
                                       font=("Segoe UI", 9, "bold"), padx=10, pady=3)
        self.category_label.pack(side="left", padx=(14, 0), pady=(8, 0))
        self.desc_label = tk.Label(header, text="", bg=CARD, fg=MUTED,
                                   wraplength=820, justify="left",
                                   font=("Segoe UI", 10))
        self.desc_label.pack(anchor="w", padx=28, pady=(0, 20))

        content = tk.Frame(main, bg=BG)
        content.pack(fill="both", expand=True, padx=24, pady=(0, 24))

        # Kartu kontrol (kiri)
        card = tk.Frame(content, bg=CARD, highlightbackground="#e4e7ec",
                        highlightthickness=1)
        card.pack(side="left", fill="both", expand=True)

        self.drop_frame = tk.Frame(card, bg="#fff8f7",
                                   highlightbackground="#f3b8b2",
                                   highlightthickness=1, cursor="hand2")
        self.drop_frame.pack(fill="x", padx=24, pady=(22, 12))
        drop_text = ("Seret file ke sini, atau klik untuk memilih"
                     if HAS_DND else "Klik untuk memilih file")
        self.drop_label = tk.Label(
            self.drop_frame,
            text=f"{drop_text}\nBoleh memilih banyak file sekaligus untuk mode batch",
            bg="#fff8f7", fg=TEXT, font=("Segoe UI", 11), pady=20)
        self.drop_label.pack(fill="x")
        for widget in (self.drop_frame, self.drop_label):
            widget.bind("<Button-1>", lambda _e: self._choose_files())
            if HAS_DND:
                widget.drop_target_register(DND_FILES)
                widget.dnd_bind("<<Drop>>", self._on_drop)

        self.file_list = tk.Listbox(
            card, height=6, font=("Segoe UI", 10), activestyle="none",
            selectbackground="#ffe4e0", selectforeground=TEXT,
            borderwidth=1, relief="solid", highlightthickness=0)
        self.file_list.pack(fill="x", padx=24, pady=(0, 12))
        self.file_list.bind("<<ListboxSelect>>", self._on_file_selected)
        if HAS_DND:
            self.file_list.drop_target_register(DND_FILES)
            self.file_list.dnd_bind("<<Drop>>", self._on_drop)

        button_row = tk.Frame(card, bg=CARD)
        button_row.pack(fill="x", padx=24, pady=(0, 16))
        self.run_button = tk.Button(
            button_row, text="Jalankan", command=self._run, bg=RED, fg="white",
            activebackground="#b42318", activeforeground="white", borderwidth=0,
            font=("Segoe UI", 11, "bold"), padx=28, pady=9, cursor="hand2")
        self.run_button.pack(side="left")
        ttk.Button(button_row, text="Hapus Terpilih",
                   command=self._remove_selected_file).pack(side="left", padx=(10, 0))
        ttk.Button(button_row, text="Bersihkan",
                   command=self._clear_files).pack(side="left", padx=(8, 0))
        self.cancel_button = ttk.Button(button_row, text="Batalkan",
                                        command=self._request_cancel,
                                        state="disabled")
        self.cancel_button.pack(side="left", padx=(8, 0))

        self.param_label = tk.Label(card, text="", bg=CARD, fg=TEXT,
                                    font=("Segoe UI", 10, "bold"))
        self.param_label.pack(anchor="w", padx=24)
        self.param_entry = ttk.Entry(card, font=("Segoe UI", 11))
        self.param_entry.pack(fill="x", padx=24, pady=(6, 16))

        self.progress = ttk.Progressbar(card, mode="determinate", value=0,
                                        style="Horizontal.TProgressbar")
        self.progress.pack(fill="x", padx=24, pady=(2, 10))
        status_row = tk.Frame(card, bg=CARD)
        status_row.pack(fill="x", padx=24, pady=(0, 20))
        self.status_dot = tk.Label(status_row, text="●", bg=CARD, fg="#12b76a",
                                   font=("Segoe UI", 10))
        self.status_dot.pack(side="left", anchor="n")
        self.status_label = tk.Label(
            status_row,
            text="Siap. Semua proses berjalan lokal di komputer ini.",
            bg=CARD, fg=MUTED, wraplength=470, justify="left",
            font=("Segoe UI", 10))
        self.status_label.pack(side="left", padx=(6, 0))

        # Kartu pratinjau (kanan)
        preview = tk.Frame(content, bg=CARD, highlightbackground="#e4e7ec",
                           highlightthickness=1, width=392)
        preview.pack(side="right", fill="y", padx=(16, 0))
        preview.pack_propagate(False)
        tk.Label(preview, text="Pratinjau", bg=CARD, fg=TEXT,
                 font=("Segoe UI", 13, "bold")).pack(anchor="w", padx=20, pady=(16, 8))
        self.preview_canvas = tk.Canvas(preview, bg="#f2f4f7",
                                        highlightbackground="#e4e7ec",
                                        highlightthickness=1, height=452)
        self.preview_canvas.pack(fill="x", padx=20)
        nav = tk.Frame(preview, bg=CARD)
        nav.pack(fill="x", padx=20, pady=10)
        ttk.Button(nav, text="◀", width=4,
                   command=lambda: self._preview_go(-1)).pack(side="left")
        self.preview_page_label = tk.Label(nav, text="", bg=CARD, fg=MUTED,
                                           font=("Segoe UI", 10))
        self.preview_page_label.pack(side="left", expand=True)
        ttk.Button(nav, text="▶", width=4,
                   command=lambda: self._preview_go(1)).pack(side="right")
        self.preview_info = tk.Label(preview, text="Pilih file untuk melihat pratinjaunya.",
                                     bg=CARD, fg=MUTED, wraplength=340,
                                     justify="left", font=("Segoe UI", 9))
        self.preview_info.pack(anchor="w", padx=20, pady=(0, 16))
        self._draw_preview_placeholder()

    # ---------- Sidebar alat ----------
    def _search_focus_in(self, entry):
        if entry.get() == "Cari alat...":
            entry.delete(0, "end")

    def _search_focus_out(self, entry):
        if not entry.get().strip():
            entry.insert(0, "Cari alat...")

    def _rebuild_tool_list(self):
        if not hasattr(self, "tool_list_frame"):
            return
        query = self.search_var.get().strip().lower()
        if query == "cari alat...":
            query = ""
        for child in self.tool_list_frame.winfo_children():
            child.destroy()
        self.tool_buttons = {}
        shown = 0
        for category, tool_ids in CATEGORIES:
            matching = [t for t in tool_ids
                        if not query or query in TOOLS[t][0].lower()
                        or query in TOOLS[t][1].lower()]
            if not matching:
                continue
            tk.Label(self.tool_list_frame, text=category.upper(), bg=DARK,
                     fg="#7f8aa3", font=("Segoe UI", 8, "bold")).pack(
                         anchor="w", padx=14, pady=(14, 5))
            for tool_id in matching:
                shown += 1
                button = tk.Button(
                    self.tool_list_frame, text=f"  {TOOLS[tool_id][0]}",
                    anchor="w", relief="flat", borderwidth=0, highlightthickness=0, cursor="hand2",
                    font=("Segoe UI", 10), padx=12, pady=7,
                    command=lambda t=tool_id: self._select_tool(t))
                button.pack(fill="x", padx=6, pady=1)
                button.bind("<Enter>", lambda _e, b=button, t=tool_id:
                            b.config(bg="#262e42") if t != self.current_tool else None)
                button.bind("<Leave>", lambda _e, b=button, t=tool_id:
                            self._style_tool_button(b, t))
                self.tool_buttons[tool_id] = button
                self._style_tool_button(button, tool_id)
        if shown == 0:
            tk.Label(self.tool_list_frame, text="Tidak ada alat yang cocok.",
                     bg=DARK, fg="#98a2b3", font=("Segoe UI", 10)).pack(
                         anchor="w", padx=14, pady=16)

    def _style_tool_button(self, button, tool_id):
        if tool_id == self.current_tool:
            button.config(bg=RED, fg="white", font=("Segoe UI", 10, "bold"),
                          activebackground="#b42318", activeforeground="white")
        else:
            button.config(bg=DARK, fg="#d7dce8", font=("Segoe UI", 10),
                          activebackground="#262e42", activeforeground="white")

    def _scroll_to_active_tool(self):
        button = self.tool_buttons.get(self.current_tool)
        if not button:
            return
        self.update_idletasks()
        frame_height = max(1, self.tool_list_frame.winfo_height())
        canvas_height = max(1, self.tool_canvas.winfo_height())
        if frame_height <= canvas_height:
            return
        target = (button.winfo_y() - canvas_height / 3) / frame_height
        self.tool_canvas.yview_moveto(max(0.0, min(1.0, target)))

    def _refresh_tool_buttons(self):
        for tool_id, button in self.tool_buttons.items():
            self._style_tool_button(button, tool_id)

    def _select_tool(self, tool_id: str) -> None:
        self.current_tool = tool_id
        title, desc, _kind, param_label, example = TOOLS[tool_id]
        self.title_label.config(text=title)
        self.category_label.config(text=TOOL_CATEGORY.get(tool_id, ""))
        first_line = ("Seret file ke sini, atau klik untuk memilih"
                      if HAS_DND else "Klik untuk memilih file")
        if tool_id == "edit_pdf":
            second_line = "Satu file PDF untuk dibuka di editor visual"
        elif tool_id == "organize_visual":
            second_line = "Satu file PDF untuk diatur urutan halamannya"
        elif tool_id in batch_tools.COMBINE_TOOLS:
            second_line = "File-file pilihanmu akan digabungkan menjadi satu hasil"
        else:
            second_line = "Boleh memilih banyak file sekaligus untuk mode batch"
        self.drop_label.config(text=f"{first_line}\n{second_line}")
        self._refresh_tool_buttons()
        self.after_idle(self._scroll_to_active_tool)
        if tool_id not in batch_tools.COMBINE_TOOLS and tool_id not in {"edit_pdf", "organize_visual"}:
            desc += " Pilih banyak file sekaligus untuk memprosesnya secara batch ke satu folder hasil."
        self.desc_label.config(text=desc)
        self.param_label.config(text=param_label or "Parameter (tidak diperlukan untuk alat ini)")
        self.param_entry.delete(0, "end")
        if example:
            self.param_entry.insert(0, example)
        self.param_entry.config(show="*" if tool_id in {"protect", "unlock"} else "")
        self._clear_files(keep_status=True)

    def _clear_files(self, keep_status: bool = False) -> None:
        self.selected_files = []
        self._refresh_file_list()
        self.preview_path = None
        self.preview_page = 0
        self.preview_total = 0
        self._draw_preview_placeholder()
        self.preview_page_label.config(text="")
        self.preview_info.config(text="Pilih file untuk melihat pratinjaunya.")
        if not keep_status:
            self.status_label.config(text="Siap.", fg=MUTED)
            self.status_dot.config(fg="#12b76a")

    def _refresh_file_list(self) -> None:
        self.file_list.delete(0, "end")
        for path in self.selected_files:
            self.file_list.insert("end", f"  {Path(path).name}")
        if self.selected_files:
            self.file_list.selection_set(0)

    def _set_files(self, files) -> None:
        self.selected_files = [str(f) for f in files if f]
        self._refresh_file_list()
        if self.selected_files:
            self._preview_file(self.selected_files[0])
            if (len(self.selected_files) > 1
                    and self.current_tool not in batch_tools.COMBINE_TOOLS
                    and self.current_tool not in {"edit_pdf", "organize_visual"}):
                self.status_label.config(
                    text=f"{len(self.selected_files)} file dipilih. Mode batch aktif: "
                         "semua hasil ditulis ke satu folder pilihanmu.", fg=MUTED)
            else:
                if len(self.selected_files) == 1:
                    message = "1 file dipilih dan pratinjaunya ditampilkan di kanan."
                else:
                    message = (f"{len(self.selected_files)} file dipilih. "
                               "Klik file lain di daftar untuk melihat pratinjaunya.")
                self.status_label.config(text=message, fg=MUTED)

    def _on_drop(self, event) -> None:
        files = self.tk.splitlist(event.data)
        if files:
            self._set_files(files)

    def _remove_selected_file(self) -> None:
        selection = self.file_list.curselection()
        if not selection:
            return
        index = selection[0]
        removed = self.selected_files.pop(index)
        self._refresh_file_list()
        if self.selected_files:
            next_index = min(index, len(self.selected_files) - 1)
            self.file_list.selection_clear(0, "end")
            self.file_list.selection_set(next_index)
            self._preview_file(self.selected_files[next_index])
        else:
            self._clear_files()
        self.status_label.config(text=f"{Path(removed).name} dikeluarkan dari daftar.", fg=MUTED)

    def _on_file_selected(self, _event=None) -> None:
        selection = self.file_list.curselection()
        if selection and selection[0] < len(self.selected_files):
            self._preview_file(self.selected_files[selection[0]])

    # ---------- Pratinjau ----------
    def _draw_preview_placeholder(self) -> None:
        self.preview_canvas.delete("all")
        width = max(200, self.preview_canvas.winfo_width())
        self.preview_canvas.create_text(
            width / 2, 200, text="📄", font=("Segoe UI", 44), fill="#98a2b3")
        self.preview_canvas.create_text(
            width / 2, 248, text="Pratinjau halaman akan muncul di sini",
            font=("Segoe UI", 10), fill=MUTED)

    def _preview_file(self, path: str) -> None:
        self.preview_path = path
        self.preview_page = 0
        suffix = Path(path).suffix.lower()
        try:
            if suffix == ".pdf":
                self.preview_total = edit_tools.page_count(path)
            else:
                self.preview_total = 1 if suffix in {
                    ".png", ".jpg", ".jpeg", ".webp", ".bmp"} else 0
        except Exception:
            self.preview_total = 0
        self._render_preview()

    def _preview_go(self, delta: int) -> None:
        if not self.preview_path or self.preview_total == 0:
            return
        new_page = self.preview_page + delta
        if 0 <= new_page < self.preview_total:
            self.preview_page = new_page
            self._render_preview()

    def _render_preview(self) -> None:
        if not self.preview_path:
            return
        path = Path(self.preview_path)
        self.preview_canvas.delete("all")
        canvas_w = max(200, self.preview_canvas.winfo_width())
        canvas_h = 452
        size_kb = path.stat().st_size / 1024 if path.exists() else 0
        try:
            if path.suffix.lower() == ".pdf":
                png, _w, _h = edit_tools.render_page_png(
                    path, self.preview_page, dpi=130)
                image = Image.open(io.BytesIO(png))
                info = (f"{path.name}\n{self.preview_total} halaman • "
                        f"{size_kb:,.0f} KB")
                self.preview_page_label.config(
                    text=f"Halaman {self.preview_page + 1} dari {self.preview_total}")
            elif path.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp", ".bmp"}:
                image = Image.open(path).convert("RGB")
                info = f"{path.name}\nGambar {image.width}×{image.height} piksel • {size_kb:,.0f} KB"
                self.preview_page_label.config(text="Gambar")
            else:
                self.preview_canvas.create_text(
                    canvas_w / 2, 190, text=path.suffix.upper().lstrip(".") or "FILE",
                    font=("Segoe UI", 36, "bold"), fill=RED)
                self.preview_canvas.create_text(
                    canvas_w / 2, 240,
                    text="Pratinjau visual tidak tersedia\nuntuk format ini",
                    font=("Segoe UI", 10), fill=MUTED, justify="center")
                self.preview_page_label.config(text="")
                self.preview_info.config(text=f"{path.name}\n{size_kb:,.0f} KB")
                return
            image.thumbnail((canvas_w - 28, canvas_h - 28))
            buffer = io.BytesIO()
            image.save(buffer, format="PNG")
            self.preview_photo = tk.PhotoImage(data=buffer.getvalue())
            # Bayangan halaman agar terlihat seperti kertas.
            x = canvas_w / 2
            y = canvas_h / 2
            self.preview_canvas.create_rectangle(
                x - image.width / 2 + 4, y - image.height / 2 + 5,
                x + image.width / 2 + 4, y + image.height / 2 + 5,
                fill="#d7dce8", outline="")
            self.preview_canvas.create_image(x, y, image=self.preview_photo)
            self.preview_info.config(text=info)
        except Exception as exc:
            self.preview_canvas.create_text(
                canvas_w / 2, 220, text="Pratinjau tidak bisa ditampilkan",
                font=("Segoe UI", 10), fill=MUTED)
            self.preview_info.config(text=f"{path.name}\n{exc}")

    def _choose_files(self) -> None:
        kind = TOOLS[self.current_tool][2]
        if kind == "image-multi":
            files = filedialog.askopenfilenames(
                title="Pilih gambar",
                filetypes=[("Gambar", "*.jpg *.jpeg *.png *.webp *.bmp"), ("Semua file", "*.*")])
        elif kind == "pdf-multi":
            files = filedialog.askopenfilenames(
                title="Pilih beberapa PDF",
                filetypes=[("PDF", "*.pdf"), ("Semua file", "*.*")])
        elif kind in {"docx", "xlsx", "pptx"}:
            labels = {"docx": "Dokumen Word", "xlsx": "Spreadsheet Excel",
                      "pptx": "Presentasi PowerPoint"}
            files = filedialog.askopenfilenames(
                title=f"Pilih {labels[kind]} (boleh banyak sekaligus)",
                filetypes=[(labels[kind], f"*.{kind}"), ("Semua file", "*.*")])
        elif self.current_tool in {"edit_pdf", "organize_visual"}:
            one = filedialog.askopenfilename(
                title="Pilih PDF",
                filetypes=[("PDF", "*.pdf"), ("Semua file", "*.*")])
            files = (one,) if one else ()
        else:
            files = filedialog.askopenfilenames(
                title="Pilih PDF (boleh banyak sekaligus)",
                filetypes=[("PDF", "*.pdf"), ("Semua file", "*.*")])
        if files:
            self._set_files(files)

    def _ask_output_file(self, default_name: str, extension: str) -> str:
        return filedialog.asksaveasfilename(
            title="Simpan hasil sebagai",
            initialfile=default_name,
            defaultextension=extension,
            filetypes=[(extension.upper().lstrip("."), f"*{extension}"), ("Semua file", "*.*")])

    def _ask_output_dir(self) -> str:
        return filedialog.askdirectory(title="Pilih folder hasil")

    def _run(self) -> None:
        if not self.selected_files:
            messagebox.showwarning(APP_NAME, "Pilih file terlebih dahulu.")
            return
        if self.current_tool == "organize_visual":
            organizer.PageOrganizer(
                self, self.selected_files[0],
                on_saved=lambda output: self.status_label.config(
                    text=f"Hasil atur halaman tersimpan di {output}.", fg="#027a48"))
            self.status_label.config(
                text="Jendela atur halaman terbuka. Seret thumbnail untuk mengubah urutan, lalu Simpan Sebagai.")
            return
        if self.current_tool == "edit_pdf":
            editor.PdfEditor(
                self, self.selected_files[0],
                on_saved=lambda output: self.status_label.config(
                    text=f"Hasil edit tersimpan di {output}.", fg="#027a48"))
            self.status_label.config(
                text="Editor terbuka. Tambahkan edit atau tanda tangan, lalu Simpan Sebagai.")
            return
        destination = self._prepare_destination()
        if destination is None:
            return
        self.cancel_requested = False
        self.run_button.config(state="disabled", text="Memproses...")
        self.cancel_button.config(state="normal")
        self.progress.config(mode="indeterminate")
        self.progress.start(12)
        self.status_dot.config(fg="#f79009")
        self.status_label.config(text="Memproses secara lokal, mohon tunggu...")
        threading.Thread(
            target=self._run_worker,
            args=(destination, self.current_tool,
                  self.param_entry.get().strip(), list(self.selected_files)),
            daemon=True).start()

    def _request_cancel(self) -> None:
        self.cancel_requested = True
        self.status_label.config(text="Pembatalan diminta, berhenti setelah file saat ini selesai...")

    def _prepare_destination(self) -> str | None:
        """Minta lokasi hasil di thread utama sebelum pekerja dimulai."""
        tool = self.current_tool
        if len(self.selected_files) > 1 and tool not in batch_tools.COMBINE_TOOLS:
            return self._ask_output_dir() or None
        if tool == "info":
            return ""
        if tool in {"split", "pdf_images", "extract_images"}:
            return self._ask_output_dir() or None
        first = Path(self.selected_files[0])
        extension = {
            "text": ".txt",
            "markdown": ".md",
            "pdf_word": ".docx",
            "pdf_excel": ".xlsx",
            "pdf_pptx": ".pptx",
            "ocr_text": ".txt",
        }.get(tool, ".pdf")
        default = f"{first.stem}-hasil{extension}"
        if tool == "merge":
            default = "gabungan.pdf"
        elif tool == "images_pdf":
            default = "gambar.pdf"
        return self._ask_output_file(default, extension) or None

    def _run_worker(self, destination: str, tool: str, param: str, files: list[str]) -> None:
        try:
            message = self._execute(destination, tool, param, files)
            self.after(0, lambda: self._finish(message))
        except Exception as exc:  # tampilkan error yang bisa dipahami pengguna
            traceback.print_exc()
            self.after(0, lambda: self._finish(f"Gagal: {exc}", error=True))

    def _finish(self, message: str, error: bool = False) -> None:
        self.run_button.config(state="normal", text="Jalankan")
        self.cancel_button.config(state="disabled")
        self.progress.stop()
        self.progress.config(mode="determinate", value=0)
        self.status_dot.config(fg=RED if error else "#12b76a")
        self.status_label.config(text=message, fg=RED if error else "#027a48")
        if error:
            messagebox.showerror(APP_NAME, message)
        else:
            messagebox.showinfo(APP_NAME, message)

    def _execute(self, destination: str, tool: str, param: str, files: list[str]) -> str:
        if len(files) > 1 and tool not in batch_tools.COMBINE_TOOLS:
            def process_one(source: Path, target: Path) -> str:
                return self._execute_one(tool, param, source, str(target), files)

            def on_progress(index: int, total: int, source: Path) -> None:
                self.after(0, lambda: self.status_label.config(
                    text=f"Memproses {index} dari {total}: {source.name}"))

            report = batch_tools.run_batch(
                tool, files, destination, process_one,
                on_progress=on_progress,
                should_cancel=lambda: self.cancel_requested)
            report_path = batch_tools.write_report(report, TOOLS[tool][0], destination)
            message = (f"Batch selesai: {report.summary()} dari {len(files)} file. "
                       f"Hasil dan laporan ada di {destination} "
                       f"({report_path.name}).")
            failures = [item.source.name for item in report.items if not item.success]
            if failures:
                message += " Yang gagal: " + ", ".join(failures[:5])
                if len(failures) > 5:
                    message += f", dan {len(failures) - 5} lainnya"
                message += ". Rinciannya ada di laporan."
            return message
        return self._execute_one(tool, param, Path(files[0]), destination, files)

    def _execute_one(self, tool: str, param: str, first: Path,
                     destination: str, files: list[str]) -> str:
        if tool == "info":
            info = pdf_tools.pdf_info(first)
            size_kb = info["size_bytes"] / 1024
            meta = info["metadata"]
            text = (f"{first.name}: {info['pages']} halaman, {size_kb:.1f} KB, "
                    f"judul: {meta.get('title') or '-'}, penulis: {meta.get('author') or '-'}")
            if destination:
                Path(destination).write_text(text, encoding="utf-8")
            return text + "."

        if tool in {"split", "pdf_images", "extract_images"}:
            out_dir = destination
            if tool == "split":
                results = pdf_tools.split_each_page(first, out_dir)
            elif tool == "extract_images":
                results = pdf_tools.extract_images(first, out_dir)
                if not results:
                    return "Tidak ada gambar tertanam yang ditemukan di PDF ini."
            else:
                fmt, dpi = "png", 200
                if param:
                    parts = [p.strip() for p in param.replace("/", " ").split()]
                    if parts:
                        fmt = parts[0]
                    if len(parts) > 1:
                        dpi = int(parts[1])
                results = pdf_tools.pdf_to_images(first, out_dir, fmt, dpi)
            return f"{len(results)} file dibuat di {out_dir}."

        output = destination

        if tool == "merge":
            pdf_tools.merge_pdfs(files, output)
        elif tool == "extract":
            pdf_tools.extract_pages(first, output, param)
        elif tool == "delete":
            pdf_tools.delete_pages(first, output, param)
        elif tool == "reorder":
            pdf_tools.reorder_pages(first, output, param)
        elif tool == "rotate":
            pdf_tools.rotate_pdf(first, output, int(param or "90"))
        elif tool == "compress":
            pdf_tools.compress_pdf(first, output, int(param or "72"))
        elif tool == "images_pdf":
            pdf_tools.images_to_pdf(files, output)
        elif tool == "pdf_word":
            office_convert.pdf_to_docx(first, output)
        elif tool == "pdf_excel":
            office_convert.pdf_to_xlsx(first, output)
        elif tool == "pdf_pptx":
            office_convert.pdf_to_pptx(first, output, param or "editable")
        elif tool == "text":
            pdf_tools.pdf_to_text(first, output)
        elif tool == "markdown":
            pdf_tools.pdf_to_markdown(first, output)
        elif tool == "watermark":
            pdf_tools.add_watermark(first, output, param)
        elif tool == "page_numbers":
            pdf_tools.add_page_numbers(first, output, start=int(param or "1"))
        elif tool == "crop":
            pdf_tools.crop_pdf(first, output, float(param or "36"))
        elif tool == "protect":
            pdf_tools.protect_pdf(first, output, param)
        elif tool == "unlock":
            pdf_tools.unlock_pdf(first, output, param)
        elif tool in {"word_pdf", "excel_pdf", "pptx_pdf"}:
            _result, engine = office_to_pdf.office_to_pdf(first, output)
            return f"Selesai memakai {engine}. Hasil disimpan di {output}."
        elif tool in {"ocr_pdf", "ocr_text"}:
            dpi, confidence = 300, 0.5
            if param:
                parts = [part.strip() for part in param.replace("/", " ").split()]
                if parts:
                    dpi = int(parts[0])
                if len(parts) > 1:
                    confidence = float(parts[1].replace(",", "."))
            if tool == "ocr_pdf":
                ocr_tools.ocr_pdf_to_searchable_pdf(first, output, dpi, confidence)
            else:
                ocr_tools.ocr_pdf_to_text(first, output, dpi, confidence)
        else:
            raise ValueError(f"Alat tidak dikenal: {tool}")
        return f"Selesai. Hasil disimpan di {output}."


def main() -> None:
    app = App()
    app.mainloop()


if __name__ == "__main__":
    main()

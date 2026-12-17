"""Jendela editor PDF visual: pratinjau halaman, edit, dan tanda tangan."""
from __future__ import annotations

import io
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk

from PIL import Image

import edit_tools
from edit_tools import EditOp

MODES = {
    "text": "Teks",
    "signature": "Tanda Tangan Gambar",
    "typed_signature": "Tanda Tangan Ketik",
    "image": "Gambar",
    "rect": "Persegi",
    "highlight": "Stabilo",
    "line": "Garis",
    "freehand": "Coretan",
}

INSTRUCTIONS = {
    "text": "Klik posisi di halaman, lalu ketik teks yang mau ditambahkan.",
    "signature": "Buat tanda tangan dulu lewat tombol Buat Tanda Tangan, lalu klik posisi untuk menempelkannya.",
    "typed_signature": "Klik posisi di halaman, lalu ketik nama untuk tanda tangan ketik.",
    "image": "Klik posisi di halaman untuk menempelkan gambar pilihanmu.",
    "rect": "Seret di halaman untuk menggambar persegi.",
    "highlight": "Seret di atas teks untuk memberi stabilo kuning transparan.",
    "line": "Seret di halaman untuk menggambar garis.",
    "freehand": "Seret di halaman untuk mencoret bebas, misalnya melingkari sesuatu.",
}

HEX_COLORS = {
    "hitam": "#0d0d14",
    "merah": "#d92d20",
    "biru": "#1447d9",
    "hijau": "#0d8c40",
    "kuning": "#f2c20d",
}


class SignaturePad(tk.Toplevel):
    """Pad untuk menggambar tanda tangan dengan mouse atau layar sentuh."""

    WIDTH = 560
    HEIGHT = 220

    def __init__(self, parent, color: str, on_done):
        super().__init__(parent)
        self.title("Buat Tanda Tangan")
        self.resizable(False, False)
        self.color = color
        self.on_done = on_done
        self.strokes: list[list[tuple[float, float]]] = []
        self.current: list[tuple[float, float]] = []

        tk.Label(self, text="Gambar tanda tanganmu di kotak putih ini:",
                 font=("Segoe UI", 11)).pack(anchor="w", padx=16, pady=(14, 8))
        self.canvas = tk.Canvas(self, width=self.WIDTH, height=self.HEIGHT,
                                bg="white", highlightbackground="#98a2b3",
                                highlightthickness=1, cursor="pencil")
        self.canvas.pack(padx=16)
        self.canvas.create_line(30, self.HEIGHT - 45, self.WIDTH - 30,
                                self.HEIGHT - 45, fill="#d0d5dd", dash=(4, 4))
        self.canvas.bind("<ButtonPress-1>", self._start)
        self.canvas.bind("<B1-Motion>", self._draw)
        self.canvas.bind("<ButtonRelease-1>", self._end)

        row = tk.Frame(self)
        row.pack(fill="x", padx=16, pady=14)
        ttk.Button(row, text="Bersihkan", command=self._clear).pack(side="left")
        ttk.Button(row, text="Simpan ke File", command=self._save_file).pack(side="left", padx=(8, 0))
        ttk.Button(row, text="Muat dari File", command=self._load_file).pack(side="left", padx=(8, 0))
        ttk.Button(row, text="Batal", command=self.destroy).pack(side="right")
        use = tk.Button(row, text="Pakai Tanda Tangan Ini", command=self._use,
                        bg="#d92d20", fg="white", borderwidth=0,
                        font=("Segoe UI", 10, "bold"), padx=14, pady=6, cursor="hand2")
        use.pack(side="right", padx=(0, 8))
        self.transient(parent)
        self.grab_set()

    def _start(self, event):
        self.current = [(event.x, event.y)]

    def _draw(self, event):
        if not self.current:
            self.current = [(event.x, event.y)]
            return
        x0, y0 = self.current[-1]
        self.canvas.create_line(x0, y0, event.x, event.y,
                                fill=HEX_COLORS.get(self.color, "#0d0d14"),
                                width=3, capstyle="round", smooth=True)
        self.current.append((event.x, event.y))

    def _end(self, _event):
        if self.current:
            self.strokes.append(self.current)
            self.current = []

    def _clear(self):
        self.strokes = []
        self.current = []
        self.canvas.delete("all")
        self.canvas.create_line(30, self.HEIGHT - 45, self.WIDTH - 30,
                                self.HEIGHT - 45, fill="#d0d5dd", dash=(4, 4))

    def _png_bytes(self) -> bytes | None:
        if not self.strokes:
            messagebox.showwarning("Tanda Tangan", "Gambar tanda tanganmu dulu, atau muat dari file.", parent=self)
            return None
        return edit_tools.signature_strokes_to_png(
            self.strokes, self.WIDTH, self.HEIGHT, self.color)

    def _use(self):
        data = self._png_bytes()
        if data:
            self.on_done(data)
            self.destroy()

    def _save_file(self):
        data = self._png_bytes()
        if not data:
            return
        path = filedialog.asksaveasfilename(
            parent=self, title="Simpan tanda tangan", initialfile="tanda-tangan.png",
            defaultextension=".png", filetypes=[("PNG", "*.png")])
        if path:
            Path(path).write_bytes(data)
            messagebox.showinfo("Tanda Tangan", f"Tersimpan di {path}.", parent=self)

    def _load_file(self):
        path = filedialog.askopenfilename(
            parent=self, title="Muat gambar tanda tangan",
            filetypes=[("Gambar", "*.png *.jpg *.jpeg *.webp"), ("Semua file", "*.*")])
        if path:
            self.on_done(Path(path).read_bytes())
            self.destroy()


class PdfEditor(tk.Toplevel):
    def __init__(self, parent, pdf_path: str, on_saved=None):
        super().__init__(parent)
        self.pdf_path = pdf_path
        self.on_saved = on_saved
        self.title(f"Edit PDF - {Path(pdf_path).name}")
        self.geometry("980x860")
        self.configure(bg="#eef1f6")
        self.minsize(820, 640)

        self.ops: list[EditOp] = []
        self.saved_op_count = 0
        self.page_index = 0
        self.total_pages = edit_tools.page_count(pdf_path)
        self.page_w = 595.28
        self.page_h = 841.89
        self.scale = 1.0
        self.photo = None
        self.overlay_photos: dict = {}
        self.signature_bytes: bytes | None = None
        self.image_bytes: bytes | None = None
        self.drag_start: tuple[float, float] | None = None
        self.drag_points: list[tuple[float, float]] = []
        self.temp_item = None

        self.mode_var = tk.StringVar(value="text")
        self.color_var = tk.StringVar(value="hitam")
        self.font_size_var = tk.IntVar(value=14)
        self.sign_width_var = tk.IntVar(value=170)
        self.zoom_var = tk.StringVar(value="Pas lebar")

        self._build_ui()
        self._render_page()
        self.protocol("WM_DELETE_WINDOW", self._close)

    # ------------------------------------------------------------ UI
    def _build_ui(self):
        toolbar = tk.Frame(self, bg="#ffffff")
        toolbar.pack(fill="x")
        mode_row = tk.Frame(toolbar, bg="#ffffff")
        mode_row.pack(fill="x", padx=12, pady=(10, 4))
        for mode, label in MODES.items():
            ttk.Radiobutton(mode_row, text=label, value=mode,
                            variable=self.mode_var,
                            command=self._update_instruction).pack(side="left", padx=(0, 8))

        option_row = tk.Frame(toolbar, bg="#ffffff")
        option_row.pack(fill="x", padx=12, pady=(2, 10))
        tk.Label(option_row, text="Warna:", bg="#ffffff").pack(side="left")
        ttk.Combobox(option_row, textvariable=self.color_var, width=9,
                     state="readonly",
                     values=["hitam", "merah", "biru", "hijau"]).pack(side="left", padx=(4, 14))
        tk.Label(option_row, text="Ukuran teks:", bg="#ffffff").pack(side="left")
        ttk.Spinbox(option_row, from_=8, to=72, width=5,
                    textvariable=self.font_size_var).pack(side="left", padx=(4, 14))
        tk.Label(option_row, text="Lebar tanda tangan/gambar:", bg="#ffffff").pack(side="left")
        ttk.Spinbox(option_row, from_=60, to=420, increment=10, width=6,
                    textvariable=self.sign_width_var).pack(side="left", padx=(4, 14))
        tk.Label(option_row, text="Zoom:", bg="#ffffff").pack(side="left")
        zoom = ttk.Combobox(option_row, textvariable=self.zoom_var, width=11,
                            state="readonly", values=["Pas lebar", "100%", "150%"])
        zoom.pack(side="left", padx=(4, 0))
        zoom.bind("<<ComboboxSelected>>", lambda _e: self._render_page())

        nav = tk.Frame(self, bg="#ffffff", highlightbackground="#e4e7ec", highlightthickness=1)
        nav.pack(fill="x", padx=12, pady=8)
        ttk.Button(nav, text="◀ Halaman Sebelumnya", command=lambda: self._go_page(-1)).pack(side="left")
        self.page_label = tk.Label(nav, text="", bg="#ffffff", font=("Segoe UI", 10, "bold"))
        self.page_label.pack(side="left", padx=12)
        ttk.Button(nav, text="Halaman Berikutnya ▶", command=lambda: self._go_page(1)).pack(side="left")
        ttk.Button(nav, text="Urungkan Edit Terakhir", command=self._undo).pack(side="left", padx=(18, 0))
        ttk.Button(nav, text="Buat Tanda Tangan", command=self._open_signature_pad).pack(side="left", padx=(8, 0))
        save = tk.Button(nav, text="Simpan Sebagai...", command=self._save,
                         bg="#d92d20", fg="white", borderwidth=0,
                         font=("Segoe UI", 10, "bold"), padx=16, pady=6, cursor="hand2")
        save.pack(side="right")

        canvas_frame = tk.Frame(self)
        canvas_frame.pack(fill="both", expand=True)
        self.canvas = tk.Canvas(canvas_frame, bg="#dfe4ee", cursor="crosshair")
        y_scroll = ttk.Scrollbar(canvas_frame, orient="vertical", command=self.canvas.yview)
        x_scroll = ttk.Scrollbar(canvas_frame, orient="horizontal", command=self.canvas.xview)
        self.canvas.configure(yscrollcommand=y_scroll.set, xscrollcommand=x_scroll.set)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        y_scroll.grid(row=0, column=1, sticky="ns")
        x_scroll.grid(row=1, column=0, sticky="ew")
        canvas_frame.rowconfigure(0, weight=1)
        canvas_frame.columnconfigure(0, weight=1)
        self.canvas.bind("<ButtonPress-1>", self._on_press)
        self.canvas.bind("<B1-Motion>", self._on_drag)
        self.canvas.bind("<ButtonRelease-1>", self._on_release)
        self.canvas.bind("<MouseWheel>", self._on_wheel)

        self.status = tk.Label(self, text="", anchor="w", bg="#ffffff",
                               font=("Segoe UI", 10), padx=12, pady=8)
        self.status.pack(fill="x")
        self._update_instruction()

    def _update_instruction(self):
        self.status.config(text=INSTRUCTIONS[self.mode_var.get()])

    def _on_wheel(self, event):
        self.canvas.yview_scroll(int(-event.delta / 120), "units")

    # ------------------------------------------------------------ Render
    def _render_page(self):
        zoom = self.zoom_var.get()
        if zoom == "100%":
            dpi = 72
        elif zoom == "150%":
            dpi = 108
        else:
            dpi = 130
        png, self.page_w, self.page_h = edit_tools.render_page_png(
            self.pdf_path, self.page_index, dpi=dpi)
        self.photo = tk.PhotoImage(data=png)
        display_w, display_h = self.photo.width(), self.photo.height()
        self.scale = display_w / self.page_w
        self.canvas.delete("all")
        self.canvas.create_image(0, 0, anchor="nw", image=self.photo)
        self.canvas.configure(scrollregion=(0, 0, display_w, display_h))
        self.page_label.config(
            text=f"Halaman {self.page_index + 1} dari {self.total_pages}")
        self._draw_overlays()

    def _to_pdf(self, event) -> tuple[float, float]:
        x = self.canvas.canvasx(event.x) / self.scale
        y = self.canvas.canvasy(event.y) / self.scale
        return (max(0.0, min(self.page_w, x)), max(0.0, min(self.page_h, y)))

    def _overlay_photo(self, op: EditOp):
        key = (id(op), round(self.scale, 3), op.width)
        if key not in self.overlay_photos:
            image = Image.open(io.BytesIO(op.image_bytes)).convert("RGBA")
            width_px = max(10, int(op.width * self.scale))
            height_px = max(10, int(image.height * width_px / image.width))
            image = image.resize((width_px, height_px))
            buffer = io.BytesIO()
            image.save(buffer, format="PNG")
            self.overlay_photos[key] = tk.PhotoImage(data=buffer.getvalue())
        return self.overlay_photos[key]

    def _draw_overlays(self):
        self.canvas.delete("overlay")
        for op in self.ops:
            if op.page != self.page_index:
                continue
            s = self.scale
            color = HEX_COLORS.get(op.color, "#0d0d14")
            if op.kind in {"text", "typed_signature"}:
                font = ("Segoe UI", max(7, int(op.font_size * s)),
                        "italic" if op.kind == "typed_signature" else "normal")
                self.canvas.create_text(op.x * s, op.y * s, anchor="nw",
                                        text=op.text, fill=color, font=font,
                                        tags="overlay")
            elif op.kind in {"image", "signature"} and op.image_bytes:
                self.canvas.create_image(op.x * s, op.y * s, anchor="nw",
                                         image=self._overlay_photo(op),
                                         tags="overlay")
            elif op.kind == "rect":
                self.canvas.create_rectangle(op.x * s, op.y * s, op.x2 * s, op.y2 * s,
                                             outline=color, width=2, tags="overlay")
            elif op.kind == "highlight":
                self.canvas.create_rectangle(op.x * s, op.y * s, op.x2 * s, op.y2 * s,
                                             outline="", fill="#ffe45e",
                                             stipple="gray50", tags="overlay")
            elif op.kind == "line":
                self.canvas.create_line(op.x * s, op.y * s, op.x2 * s, op.y2 * s,
                                        fill=color, width=2, tags="overlay")
            elif op.kind == "freehand" and len(op.points) > 1:
                coords = [coord * s for point in op.points for coord in point]
                self.canvas.create_line(*coords, fill=color, width=2,
                                        smooth=True, capstyle="round", tags="overlay")

    # ------------------------------------------------------------ Interaksi
    def _go_page(self, delta: int):
        new_index = self.page_index + delta
        if 0 <= new_index < self.total_pages:
            self.page_index = new_index
            self._render_page()

    def _undo(self):
        if self.ops:
            self.ops.pop()
            self._draw_overlays()
            self.status.config(text="Edit terakhir diurungkan.")
        else:
            self.status.config(text="Belum ada edit untuk diurungkan.")

    def _open_signature_pad(self):
        def done(data: bytes):
            self.signature_bytes = data
            self.mode_var.set("signature")
            self.status.config(
                text="Tanda tangan siap. Klik posisi di halaman untuk menempelkannya.")
        SignaturePad(self, self.color_var.get(), done)

    def _add_op(self, op: EditOp):
        self.ops.append(op)
        self._draw_overlays()
        self.status.config(
            text=f"Edit ditambahkan ({len(self.ops)} edit belum disimpan). "
                 "Klik Simpan Sebagai untuk menerapkannya ke file baru.")

    def _on_press(self, event):
        x, y = self._to_pdf(event)
        mode = self.mode_var.get()
        color = self.color_var.get()
        if mode == "text":
            text = simpledialog.askstring("Tambah Teks", "Teks yang mau ditambahkan:",
                                          parent=self)
            if text:
                self._add_op(EditOp("text", self.page_index, x, y, text=text,
                                    font_size=self.font_size_var.get(), color=color))
        elif mode == "typed_signature":
            name = simpledialog.askstring(
                "Tanda Tangan Ketik", "Nama untuk tanda tangan:", parent=self)
            if name:
                self._add_op(EditOp("typed_signature", self.page_index, x, y,
                                    text=name, font_size=max(20, self.font_size_var.get() + 8),
                                    color=color))
        elif mode == "signature":
            if not self.signature_bytes:
                self._open_signature_pad()
                return
            self._add_op(EditOp("signature", self.page_index, x, y,
                                width=self.sign_width_var.get(),
                                image_bytes=self.signature_bytes))
        elif mode == "image":
            if not self.image_bytes:
                path = filedialog.askopenfilename(
                    parent=self, title="Pilih gambar untuk ditempel",
                    filetypes=[("Gambar", "*.png *.jpg *.jpeg *.webp *.bmp"),
                               ("Semua file", "*.*")])
                if not path:
                    return
                self.image_bytes = Path(path).read_bytes()
                self.status.config(text="Gambar siap. Klik posisi di halaman untuk menempelkannya.")
                return
            self._add_op(EditOp("image", self.page_index, x, y,
                                width=self.sign_width_var.get(),
                                image_bytes=self.image_bytes))
        else:  # mode seret
            self.drag_start = (x, y)
            self.drag_points = [(x, y)]

    def _on_drag(self, event):
        if self.drag_start is None:
            return
        x, y = self._to_pdf(event)
        mode = self.mode_var.get()
        s = self.scale
        color = HEX_COLORS.get(self.color_var.get(), "#0d0d14")
        if self.temp_item:
            self.canvas.delete(self.temp_item)
            self.temp_item = None
        x0, y0 = self.drag_start
        if mode in {"rect", "highlight"}:
            self.temp_item = self.canvas.create_rectangle(
                x0 * s, y0 * s, x * s, y * s,
                outline=color if mode == "rect" else "",
                fill="#ffe45e" if mode == "highlight" else "",
                stipple="gray50" if mode == "highlight" else "", width=2)
        elif mode == "line":
            self.temp_item = self.canvas.create_line(
                x0 * s, y0 * s, x * s, y * s, fill=color, width=2)
        elif mode == "freehand":
            self.drag_points.append((x, y))
            coords = [coord * s for point in self.drag_points for coord in point]
            if len(coords) >= 4:
                self.temp_item = self.canvas.create_line(
                    *coords, fill=color, width=2, smooth=True, capstyle="round")

    def _on_release(self, event):
        if self.drag_start is None:
            return
        x, y = self._to_pdf(event)
        x0, y0 = self.drag_start
        mode = self.mode_var.get()
        color = self.color_var.get()
        if self.temp_item:
            self.canvas.delete(self.temp_item)
            self.temp_item = None
        self.drag_start = None
        if mode == "freehand":
            if len(self.drag_points) > 2:
                self._add_op(EditOp("freehand", self.page_index, x0, y0,
                                    color=color, points=list(self.drag_points)))
            self.drag_points = []
        elif abs(x - x0) > 3 and abs(y - y0) > 3 or mode == "line":
            self._add_op(EditOp(mode, self.page_index,
                                min(x0, x), min(y0, y), max(x0, x), max(y0, y),
                                color=color))

    # ------------------------------------------------------------ Simpan/tutup
    def _save(self):
        if not self.ops:
            messagebox.showwarning("Edit PDF", "Belum ada edit yang dibuat.", parent=self)
            return
        default = f"{Path(self.pdf_path).stem}-edit.pdf"
        output = filedialog.asksaveasfilename(
            parent=self, title="Simpan PDF hasil edit", initialfile=default,
            defaultextension=".pdf", filetypes=[("PDF", "*.pdf")])
        if not output:
            return
        try:
            edit_tools.apply_edits(self.pdf_path, output, self.ops)
        except Exception as exc:
            messagebox.showerror("Edit PDF", f"Gagal menyimpan: {exc}", parent=self)
            return
        self.saved_op_count = len(self.ops)
        self.status.config(text=f"Tersimpan di {output}. File asli tidak diubah.")
        messagebox.showinfo("Edit PDF", f"Hasil edit tersimpan di {output}.", parent=self)
        if self.on_saved:
            self.on_saved(output)

    def _close(self):
        if len(self.ops) != self.saved_op_count:
            if not messagebox.askyesno(
                    "Edit PDF",
                    "Ada edit yang belum disimpan. Tetap tutup editor?",
                    parent=self):
                return
        self.destroy()

# PDFKu Offline

Aplikasi desktop PDF untuk Windows yang bekerja **100% offline**. File tidak
diunggah ke server mana pun; semua proses berjalan lokal di komputer pengguna.

> Nama, logo, dan tampilan proyek ini orisinal. Fungsinya terinspirasi dari
> kategori alat PDF serbaguna, bukan salinan merek atau desain layanan lain.

## Fitur versi awal (MVP)

- Gabung PDF
- Pisah PDF per halaman
- Ambil, hapus, dan urutkan halaman
- Putar PDF
- Kompres PDF
- PDF ke gambar (PNG/JPG) dan gambar ke PDF
- Ekstrak gambar tertanam dari PDF
- PDF ke teks dan PDF ke Markdown
- **PDF ke Word (.docx)** yang bisa diedit, termasuk gambar tertanam
- **PDF ke Excel (.xlsx)**: tabel terdeteksi menjadi sheet per tabel;
  bila tidak ada tabel, baris teks ditulis ke spreadsheet
- **PDF ke PowerPoint (.pptx)**: mode `editable` (kotak teks dan gambar
  sesuai posisi) atau mode `gambar` (tampilan persis, tidak bisa diedit)
- Watermark teks
- Nomor halaman
- Potong margin (crop)
- Kunci PDF dengan kata sandi AES-256 dan buka kunci PDF
- Info PDF
- **Atur Halaman Visual**: semua halaman tampil sebagai thumbnail bernomor
  posisi hasil; seret untuk mengubah urutan (termasuk banyak halaman
  sekaligus dengan Shift+klik), putar kiri/kanan, duplikat, hapus, tambah
  halaman dari PDF lain, urungkan (Ctrl+Z), reset, dan klik dua kali untuk
  pratinjau besar. Tangkapan layar ada di
  `examples/tampilan-atur-halaman.png`.
- **Tampilan dan pratinjau**: sidebar alat berkelompok per kategori dengan
  kotak pencarian, area seret-dan-letakkan file (drag-and-drop), daftar
  file yang bisa dipilih untuk dipratinjau, panel pratinjau halaman PDF
  dengan navigasi halaman dan info file, pratinjau gambar, indikator
  progres, dan status berwarna. Tangkapan layar ada di
  `examples/tampilan-aplikasi.png`.
- **Edit PDF & tanda tangan visual**: editor dengan pratinjau halaman untuk
  menambah teks, gambar, persegi, stabilo, garis, dan coretan bebas, serta
  tanda tangan yang digambar di pad khusus (bisa disimpan/dimuat sebagai
  PNG transparan) atau tanda tangan ketik. Ada navigasi halaman, zoom, dan
  undo; file asli tidak diubah. Ini tanda tangan visual, bukan tanda
  tangan digital kriptografis bersertifikat (PAdES).
- **Proses batch**: pilih banyak file sekaligus pada alat apa pun (selain
  Gabung PDF dan Gambar ke PDF yang memang menggabungkan file), lalu semua
  hasil ditulis ke satu folder pilihan dengan nama otomatis. File lama
  tidak pernah ditimpa, satu file yang gagal tidak menghentikan sisanya,
  proses bisa dibatalkan di antara file, dan di akhir dibuat
  `laporan-batch.txt` berisi hasil tiap file.
- **Word, Excel, dan PowerPoint ke PDF**: memakai LibreOffice bila
  terpasang di komputer (hasil paling mirip asli), selain itu memakai
  mesin bawaan aplikasi yang menggambar ulang teks, tabel, dan gambar.
- **OCR PDF hasil pindaian**: tambahkan lapisan teks tak terlihat sehingga
  PDF bisa dicari dan disalin, atau simpan hasil OCR sebagai file teks.
  Mesin OCR (RapidOCR/ONNX) ikut terbundel, jadi tidak perlu memasang
  Tesseract dan tetap bekerja offline. Halaman yang sudah punya lapisan
  teks dilewati otomatis.

## Menjalankan di Windows

Prasyarat: Python 3.11 atau lebih baru dari python.org, dengan opsi
"Add python.exe to PATH" aktif saat instalasi.

1. Ekstrak folder proyek ini.
2. Klik dua kali `run_windows.bat`.
3. Pada jalan pertama, script membuat `.venv` dan mengunduh dependensi.
   Setelah itu aplikasi dapat dipakai offline.

## File .exe dan installer Windows

Ada dua bentuk distribusi Windows:

1. **Installer** `PDFKuOffline-Setup-<versi>.exe`: pasang seperti aplikasi
   Windows biasa, tanpa hak administrator. Aplikasi terpasang di
   `%LOCALAPPDATA%\Programs\PDFKuOffline`, dibuatkan pintasan di Desktop
   dan menu Start, dan bisa dihapus lewat Settings > Apps.
2. **Portable** `PDFKuOffline-portable.zip`: ekstrak lalu jalankan
   `PDFKuOffline.exe` di dalamnya. Folder `runtime` dan `app` harus tetap
   berada di samping file `.exe` tersebut.

Keduanya menyertakan runtime Python dan semua dependensi (termasuk model
OCR), jadi komputer tujuan tidak perlu memasang Python. Ukurannya besar
karena mesin PDF, OCR, dan OpenCV ikut terbundel. Windows SmartScreen
mungkin menampilkan peringatan karena installer belum ditandatangani dengan
sertifikat code-signing; pilih "More info" lalu "Run anyway" bila kamu
mempercayai sumber file-nya.

### Membangun ulang dari sumber

Di Windows, klik dua kali `build_windows.bat` (memakai PyInstaller), lalu
bila NSIS terpasang buat installernya dengan:

```bat
makensis /DSOURCE=dist\PDFKuOffline installer\pdfku.nsi
```

Atau dorong kode ke GitHub dan jalankan workflow
`.github/workflows/build-windows.yml`; hasilnya berupa installer dan ZIP
portable sebagai artifact.

## Struktur proyek

```text
pdfku-offline/
├── src/
│   ├── main.py        # antarmuka desktop (Tkinter)
│   ├── pdf_tools.py       # mesin fitur PDF (PyMuPDF, pypdf, Pillow)
│   ├── office_convert.py  # PDF ke Word, Excel, PowerPoint
│   ├── ocr_tools.py       # OCR PDF hasil pindaian (RapidOCR)
│   ├── office_to_pdf.py   # Word, Excel, PowerPoint ke PDF
│   ├── batch_tools.py     # proses banyak file sekaligus
│   ├── edit_tools.py      # mesin edit dan tanda tangan visual
│   ├── editor.py          # jendela editor PDF visual
│   ├── organize_tools.py  # mesin atur halaman
│   └── organizer.py       # jendela thumbnail seret halaman
├── examples/              # PDF contoh beserta hasil konversinya
├── tests/
│   └── test_pdf_tools.py
├── requirements.txt
├── run_windows.bat
└── build_windows.bat
```

## Menjalankan tes

```bat
.venv\Scripts\python.exe -m unittest discover -s tests -v
```

## Roadmap tahap berikutnya

Fitur yang lebih berat dan direncanakan bertahap:

1. **Tanda tangan digital bersertifikat (PAdES)** untuk membuktikan
   identitas penanda tangan dan mendeteksi perubahan dokumen.
2. **Redaksi, bandingkan PDF, perbaiki PDF rusak, PDF/A, formulir PDF,
   HTML ke PDF.**
3. **Alur kerja (workflow)** berurutan beberapa alat sekaligus, misalnya
   OCR lalu kompres lalu kunci dalam sekali jalan.

## Catatan hasil konversi Office

Konversi PDF ke format Office bersifat rekonstruksi: PDF menyimpan posisi
teks, bukan struktur paragraf/tabel/slide aslinya. Dokumen sederhana akan
terkonversi rapi, sedangkan tata letak rumit (banyak kolom, tabel tanpa
garis, font khusus) mungkin perlu dirapikan manual setelahnya. PDF hasil
pindaian tidak memiliki lapisan teks, sehingga jalankan alat OCR terlebih
dahulu, baru hasilnya dikonversi ke Word/Excel/PowerPoint.

## Catatan konversi Office ke PDF

Untuk hasil yang paling mirip dokumen asli, pasang LibreOffice (gratis) di
Windows; aplikasi akan menemukannya secara otomatis dan memakainya. Tanpa
LibreOffice, mesin bawaan tetap bisa mengonversi dokumen sederhana dengan
baik, tetapi elemen rumit seperti SmartArt, grafik Excel, animasi, atau
tata letak majalah bisa berbeda dari aslinya. Aplikasi memberi tahu mesin
mana yang dipakai setiap selesai mengonversi.

## Catatan OCR

Akurasi OCR paling baik pada pindaian yang tegak, terang, dan beresolusi
cukup (parameter bawaan 300 DPI). Teks tulisan tangan, stempel, dan tabel
rumit masih bisa salah dikenali, jadi periksa hasil untuk dokumen penting.
Proses OCR berjalan di CPU dan membutuhkan beberapa detik per halaman;
file `.exe` hasil build juga akan lebih besar karena model OCR ikut
terbundel di dalamnya.

## Catatan lisensi dependensi

PyMuPDF berlisensi AGPL/commercial dual-license. Untuk pemakaian pribadi ini
umumnya tidak masalah, tetapi sebelum menjual atau mendistribusikan aplikasi
secara komersial, periksa kewajiban lisensinya atau ganti mesin PDF dengan
alternatif berlisensi permisif.

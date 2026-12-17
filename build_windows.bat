@echo off
setlocal
cd /d %~dp0
if not exist .venv (
  py -3 -m venv .venv
)
.venv\Scripts\python.exe -m pip install --upgrade pip
.venv\Scripts\python.exe -m pip install -r requirements.txt pyinstaller
.venv\Scripts\python.exe -m PyInstaller --noconfirm --clean --onedir --windowed --name PDFKuOffline --icon assets\pdfku.ico --collect-all rapidocr_onnxruntime --collect-all tkinterdnd2 src\main.py
echo.
echo Selesai. Aplikasi ada di dist\PDFKuOffline\PDFKuOffline.exe
echo Untuk membuat installer, pasang NSIS lalu jalankan:
echo   makensis /DSOURCE=dist\PDFKuOffline installer\pdfku.nsi
pause
endlocal

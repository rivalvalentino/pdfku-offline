; Installer PDFKu Offline (NSIS)
; Build: makensis /DSOURCE=<folder berisi PDFKuOffline.exe> installer\pdfku.nsi
Unicode True
RequestExecutionLevel user
SetCompressor /SOLID lzma

!ifndef SOURCE
  !define SOURCE "..\dist\PDFKuOffline"
!endif
!ifndef VERSION
  !define VERSION "0.6.0"
!endif

Name "PDFKu Offline"
OutFile "PDFKuOffline-Setup-${VERSION}.exe"
InstallDir "$LOCALAPPDATA\Programs\PDFKuOffline"
InstallDirRegKey HKCU "Software\PDFKuOffline" "InstallDir"
Icon "..\assets\pdfku.ico"
UninstallIcon "..\assets\pdfku.ico"
VIProductVersion "${VERSION}.0"
VIAddVersionKey "ProductName" "PDFKu Offline"
VIAddVersionKey "FileDescription" "Installer PDFKu Offline"
VIAddVersionKey "FileVersion" "${VERSION}"
VIAddVersionKey "LegalCopyright" "PDFKu Offline"

Page directory
Page instfiles
UninstPage uninstConfirm
UninstPage instfiles

Section "PDFKu Offline" SecMain
  SetOutPath "$INSTDIR"
  File /r "${SOURCE}\*.*"
  WriteUninstaller "$INSTDIR\Uninstall.exe"
  WriteRegStr HKCU "Software\PDFKuOffline" "InstallDir" "$INSTDIR"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\PDFKuOffline" \
    "DisplayName" "PDFKu Offline"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\PDFKuOffline" \
    "UninstallString" "$\"$INSTDIR\Uninstall.exe$\""
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\PDFKuOffline" \
    "DisplayIcon" "$INSTDIR\PDFKuOffline.exe"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\PDFKuOffline" \
    "DisplayVersion" "${VERSION}"
  WriteRegDWORD HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\PDFKuOffline" \
    "NoModify" 1
  WriteRegDWORD HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\PDFKuOffline" \
    "NoRepair" 1
  CreateDirectory "$SMPROGRAMS\PDFKu Offline"
  CreateShortcut "$SMPROGRAMS\PDFKu Offline\PDFKu Offline.lnk" \
    "$INSTDIR\PDFKuOffline.exe" "" "$INSTDIR\PDFKuOffline.exe"
  CreateShortcut "$SMPROGRAMS\PDFKu Offline\Uninstall.lnk" \
    "$INSTDIR\Uninstall.exe"
  CreateShortcut "$DESKTOP\PDFKu Offline.lnk" \
    "$INSTDIR\PDFKuOffline.exe" "" "$INSTDIR\PDFKuOffline.exe"
SectionEnd

Section "Uninstall"
  Delete "$DESKTOP\PDFKu Offline.lnk"
  RMDir /r "$SMPROGRAMS\PDFKu Offline"
  RMDir /r "$INSTDIR"
  DeleteRegKey HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\PDFKuOffline"
  DeleteRegKey HKCU "Software\PDFKuOffline"
SectionEnd

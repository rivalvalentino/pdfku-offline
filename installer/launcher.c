/* Peluncur PDFKu Offline untuk Windows.
 *
 * File .exe ini mencari foldernya sendiri, lalu menjalankan runtime Python
 * yang ikut terbundel (runtime\pythonw.exe) dengan aplikasi di app\main.py.
 * Dengan begitu aplikasi berjalan tanpa Python terpasang di komputer pengguna.
 */
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <string.h>

int WINAPI WinMain(HINSTANCE instance, HINSTANCE previous, LPSTR commandLine, int show) {
    (void)instance; (void)previous; (void)commandLine; (void)show;
    char exePath[MAX_PATH];
    if (!GetModuleFileNameA(NULL, exePath, MAX_PATH)) return 1;
    char *slash = strrchr(exePath, '\\');
    if (!slash) return 1;
    *slash = '\0'; /* exePath sekarang folder aplikasi */

    char tclLib[MAX_PATH], tkLib[MAX_PATH];
    wsprintfA(tclLib, "%s\\runtime\\tcl\\tcl8.6", exePath);
    wsprintfA(tkLib, "%s\\runtime\\tcl\\tk8.6", exePath);
    SetEnvironmentVariableA("TCL_LIBRARY", tclLib);
    SetEnvironmentVariableA("TK_LIBRARY", tkLib);
    SetEnvironmentVariableA("PYTHONUTF8", "1");

    char command[MAX_PATH * 3];
    wsprintfA(command, "\"%s\\runtime\\pythonw.exe\" \"%s\\app\\main.py\"",
              exePath, exePath);

    STARTUPINFOA startup;
    PROCESS_INFORMATION process;
    ZeroMemory(&startup, sizeof(startup));
    startup.cb = sizeof(startup);
    ZeroMemory(&process, sizeof(process));
    if (!CreateProcessA(NULL, command, NULL, NULL, FALSE, 0, NULL,
                        exePath, &startup, &process)) {
        MessageBoxA(NULL,
                    "PDFKu Offline tidak bisa dimulai. Pastikan folder "
                    "aplikasi tidak dipindah sebagian; pasang ulang bila perlu.",
                    "PDFKu Offline", MB_OK | MB_ICONERROR);
        return 1;
    }
    CloseHandle(process.hProcess);
    CloseHandle(process.hThread);
    return 0;
}

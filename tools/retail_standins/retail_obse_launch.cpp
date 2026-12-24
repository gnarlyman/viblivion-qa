// Hermetic 32-bit Retail OBSE launcher for viblivion-qa.
//
// Launches `<sandbox_dir>\Oblivion.exe` suspended inside a kill-on-close Job Object,
// queues `LoadLibraryA("<sandbox_dir>\obse_1_2_416.dll")` as a user APC on the primary
// thread (`pi.hThread`), resumes `pi.hThread`, and waits for `Oblivion.exe` to exit.
//
// Why QueueUserAPC on `pi.hThread` instead of CreateRemoteThread:
// `binkw32.dll` records `g_mainTid = GetCurrentThreadId()` in `DllMain(DLL_PROCESS_ATTACH)`
// for `OBLIVION_THREAD_MODE=sched`. A remote thread created before resuming `pi.hThread`
// would run static-import `DllMain`s first and bind `g_mainTid` to an ephemeral thread.
// With `QueueUserAPC` on `pi.hThread`, `LdrpInitializeProcess` runs all static-import
// `DllMain`s (`binkw32.dll`, `d3d9.dll`, `dinput8.dll`, `dsound.dll`) on the real main
// thread, then drains the queued user APC via `NtTestAlert` outside the loader lock
// immediately before jumping to `Oblivion.exe`'s entry point.
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <stdio.h>
#include <string.h>

static void fail_msg(const char *msg, DWORD err) {
    fprintf(stderr, "retail_obse_launch: %s (err=%lu)\n", msg, (unsigned long)err);
    fflush(stderr);
}

int main(void) {
    char selfPath[MAX_PATH];
    DWORD n = GetModuleFileNameA(NULL, selfPath, MAX_PATH);
    if (n == 0 || n >= MAX_PATH) {
        fail_msg("GetModuleFileNameA failed", GetLastError());
        return 2;
    }

    char dirPath[MAX_PATH];
    lstrcpynA(dirPath, selfPath, MAX_PATH);
    char *slash = strrchr(dirPath, '\\');
    if (!slash) slash = strrchr(dirPath, '/');
    if (!slash) {
        fail_msg("could not determine launcher directory", 0);
        return 2;
    }
    *slash = '\0';

    char exePath[MAX_PATH];
    char dllPath[MAX_PATH];
    if (_snprintf(exePath, MAX_PATH, "%s\\Oblivion.exe", dirPath) < 0 ||
        _snprintf(dllPath, MAX_PATH, "%s\\obse_1_2_416.dll", dirPath) < 0) {
        fail_msg("sandbox path exceeds MAX_PATH", 0);
        return 2;
    }
    exePath[MAX_PATH - 1] = '\0';
    dllPath[MAX_PATH - 1] = '\0';

    if (GetFileAttributesA(exePath) == INVALID_FILE_ATTRIBUTES) {
        fail_msg("Oblivion.exe not found next to retail_obse_launch.exe", GetLastError());
        return 2;
    }
    if (GetFileAttributesA(dllPath) == INVALID_FILE_ATTRIBUTES) {
        fail_msg("obse_1_2_416.dll not found next to retail_obse_launch.exe", GetLastError());
        return 2;
    }

    HANDLE hJob = CreateJobObjectA(NULL, NULL);
    if (hJob) {
        JOBOBJECT_EXTENDED_LIMIT_INFORMATION jeli;
        ZeroMemory(&jeli, sizeof(jeli));
        jeli.BasicLimitInformation.LimitFlags =
            JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE | JOB_OBJECT_LIMIT_BREAKAWAY_OK;
        SetInformationJobObject(
            hJob,
            JobObjectExtendedLimitInformation,
            &jeli,
            sizeof(jeli)
        );
    }

    STARTUPINFOA si;
    PROCESS_INFORMATION pi;
    ZeroMemory(&si, sizeof(si));
    ZeroMemory(&pi, sizeof(pi));
    si.cb = sizeof(si);

    char cmdLine[MAX_PATH + 4];
    _snprintf(cmdLine, sizeof(cmdLine), "\"%s\"", exePath);
    cmdLine[sizeof(cmdLine) - 1] = '\0';

    if (!CreateProcessA(
            exePath,
            cmdLine,
            NULL,
            NULL,
            TRUE,
            CREATE_SUSPENDED,
            NULL,
            dirPath,
            &si,
            &pi)) {
        fail_msg("CreateProcessA(Oblivion.exe) failed", GetLastError());
        if (hJob) CloseHandle(hJob);
        return 3;
    }

    if (hJob) {
        AssignProcessToJobObject(hJob, pi.hProcess);
    }

    SIZE_T dllBytes = strlen(dllPath) + 1;
    LPVOID remotePath = VirtualAllocEx(
        pi.hProcess,
        NULL,
        dllBytes,
        MEM_COMMIT | MEM_RESERVE,
        PAGE_READWRITE
    );
    if (!remotePath) {
        fail_msg("VirtualAllocEx failed", GetLastError());
        TerminateProcess(pi.hProcess, 4);
        CloseHandle(pi.hThread);
        CloseHandle(pi.hProcess);
        if (hJob) CloseHandle(hJob);
        return 4;
    }

    SIZE_T written = 0;
    if (!WriteProcessMemory(pi.hProcess, remotePath, dllPath, dllBytes, &written) ||
        written != dllBytes) {
        fail_msg("WriteProcessMemory failed", GetLastError());
        TerminateProcess(pi.hProcess, 5);
        CloseHandle(pi.hThread);
        CloseHandle(pi.hProcess);
        if (hJob) CloseHandle(hJob);
        return 5;
    }

    HMODULE hKernel32 = GetModuleHandleA("kernel32.dll");
    FARPROC pLoadLibraryA = hKernel32 ? GetProcAddress(hKernel32, "LoadLibraryA") : NULL;
    if (!pLoadLibraryA ||
        !QueueUserAPC((PAPCFUNC)pLoadLibraryA, pi.hThread, (ULONG_PTR)remotePath)) {
        fail_msg("QueueUserAPC(LoadLibraryA) failed", GetLastError());
        TerminateProcess(pi.hProcess, 6);
        CloseHandle(pi.hThread);
        CloseHandle(pi.hProcess);
        if (hJob) CloseHandle(hJob);
        return 6;
    }

    if (ResumeThread(pi.hThread) == (DWORD)-1) {
        fail_msg("ResumeThread failed", GetLastError());
        TerminateProcess(pi.hProcess, 7);
        CloseHandle(pi.hThread);
        CloseHandle(pi.hProcess);
        if (hJob) CloseHandle(hJob);
        return 7;
    }

    WaitForSingleObject(pi.hProcess, INFINITE);

    DWORD exitCode = 1;
    GetExitCodeProcess(pi.hProcess, &exitCode);

    CloseHandle(pi.hThread);
    CloseHandle(pi.hProcess);
    if (hJob) CloseHandle(hJob);
    return (int)exitCode;
}

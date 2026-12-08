// Stand-in binkw32.dll: BinkOpen fails (returns NULL), so intro / menu videos are skipped. Every other import is safe on a NULL handle.
// Exported names are the decorated stdcall names, exactly what the exe imports (_BinkOpen@8 ...).
#define _WIN32_WINNT 0x0501
#include <windows.h>
#include <string.h>
#include <stdlib.h>
#include <intrin.h>
static void blog(const char *f, const char *a = 0, unsigned x = 0) { char p[MAX_PATH]; if (!GetEnvironmentVariableA("OBLIVION_BINK_LOG", p, MAX_PATH)) return; HANDLE h = CreateFileA(p, FILE_APPEND_DATA, FILE_SHARE_READ | FILE_SHARE_WRITE, 0, OPEN_ALWAYS, 0, 0); if (h == INVALID_HANDLE_VALUE) return; char l[400]; int n = wsprintfA(l, "%s %s %X\r\n", f, a ? a : "", x); DWORD w; WriteFile(h, l, n, &w, 0); CloseHandle(h); }
extern "C" {
__declspec(dllexport) void *__stdcall BinkOpen(const char *name, unsigned flags) { blog("BinkOpen", name, flags); return 0; }
__declspec(dllexport) void __stdcall BinkClose(void *bink) {}
__declspec(dllexport) int __stdcall BinkWait(void *bink) { return 0; }
__declspec(dllexport) void __stdcall BinkNextFrame(void *bink) {}
__declspec(dllexport) int __stdcall BinkDoFrame(void *bink) { return 0; }
__declspec(dllexport) int __stdcall BinkPause(void *bink, int pause) { return 0; }
__declspec(dllexport) void *__stdcall BinkOpenDirectSound(unsigned ds) { return 0; }
__declspec(dllexport) int __stdcall BinkSetSoundSystem(void *open, unsigned param) { return 1; }
__declspec(dllexport) int __stdcall BinkCopyToBufferRect(void *bink, void *dest, int destpitch, unsigned destheight, unsigned destx, unsigned desty, unsigned srcx, unsigned srcy, unsigned srcw, unsigned srch, unsigned flags) { return 0; }
}
// The exe refuses to start while another Oblivion window exists (FindWindowA + SetForegroundWindow + exit 0). Instances must run side by side,
// so the exe's own import of user32!FindWindowA is pointed at a function that finds nothing (this DLL loads before the exe's entry point).
static HWND __stdcall NoFindWindow(const char *cls, const char *title) { return 0; }
// ---- IAT patching of the exe's own imports ----
static void patch_iat(const char *dll, const char *func, void *hook) {
    unsigned char *base = (unsigned char *)GetModuleHandleA(0); IMAGE_DOS_HEADER *dh = (IMAGE_DOS_HEADER *)base; IMAGE_NT_HEADERS *nt = (IMAGE_NT_HEADERS *)(base + dh->e_lfanew);
    IMAGE_DATA_DIRECTORY dd = nt->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_IMPORT]; if (!dd.VirtualAddress) return;
    for (IMAGE_IMPORT_DESCRIPTOR *id = (IMAGE_IMPORT_DESCRIPTOR *)(base + dd.VirtualAddress); id->Name; id++) {
        if (_stricmp((const char *)(base + id->Name), dll)) continue;
        IMAGE_THUNK_DATA *oft = (IMAGE_THUNK_DATA *)(base + (id->OriginalFirstThunk ? id->OriginalFirstThunk : id->FirstThunk)); IMAGE_THUNK_DATA *ft = (IMAGE_THUNK_DATA *)(base + id->FirstThunk);
        for (; oft->u1.AddressOfData; oft++, ft++) {
            if (oft->u1.Ordinal & 0x80000000) continue;
            IMAGE_IMPORT_BY_NAME *n = (IMAGE_IMPORT_BY_NAME *)(base + oft->u1.AddressOfData);
            if (!strcmp((const char *)n->Name, func)) { DWORD old; VirtualProtect(&ft->u1.Function, 4, PAGE_READWRITE, &old); ft->u1.Function = (DWORD)hook; VirtualProtect(&ft->u1.Function, 4, old, &old); }
        }
    }
}
// ---- optional fixed clock (OBLIVION_FIXED_CLOCK=1): time is a function of the frame counter of the d3d9 stand-in, not of the wall clock ----
// virtual microseconds = 100 s + frame * 16667; a read inside the same frame advances 20 us, so loops that wait for time to pass still end.
static unsigned (__stdcall *g_frameFn)(void); static CRITICAL_SECTION g_cs; static unsigned long long g_last = 0;
static unsigned long long vnow() {
    if (!g_frameFn) { HMODULE m = GetModuleHandleA("d3d9.dll"); if (m) g_frameFn = (unsigned (__stdcall *)(void))GetProcAddress(m, "StandinFrameCounter"); }
    unsigned long long cand = 100000000ULL + (unsigned long long)(g_frameFn ? g_frameFn() : 0) * 16667ULL;
    EnterCriticalSection(&g_cs); if (cand > g_last) g_last = cand; else g_last += 20; unsigned long long r = g_last; LeaveCriticalSection(&g_cs); return r;
}
static DWORD __stdcall FxGetTickCount(void) { return (DWORD)(vnow() / 1000); }
static DWORD __stdcall FxTimeGetTime(void) { return (DWORD)(vnow() / 1000); }
static BOOL __stdcall FxQPC(LARGE_INTEGER *p) { if (p) p->QuadPart = (LONGLONG)vnow(); return TRUE; }
static BOOL __stdcall FxQPF(LARGE_INTEGER *p) { if (p) p->QuadPart = 1000000; return TRUE; }
static void __stdcall FxSysTimeFT(FILETIME *ft) { unsigned long long v = 127900000000000000ULL + vnow() * 10ULL; ft->dwLowDateTime = (DWORD)v; ft->dwHighDateTime = (DWORD)(v >> 32); }
static void __stdcall FxGetSystemTime(SYSTEMTIME *st) { FILETIME ft; FxSysTimeFT(&ft); FileTimeToSystemTime(&ft, st); }
static void __stdcall FxGetLocalTime(SYSTEMTIME *st) { FxGetSystemTime(st); }
// ---- worker thread control (OBLIVION_THREAD_MODE = log | sync) ----
static void tlog(const char *fmt, unsigned a = 0, unsigned b = 0, unsigned c = 0, unsigned d = 0) {
    char p[MAX_PATH]; if (!GetEnvironmentVariableA("OBLIVION_THREAD_LOG", p, MAX_PATH)) return; HANDLE h = CreateFileA(p, FILE_APPEND_DATA, FILE_SHARE_READ | FILE_SHARE_WRITE, 0, OPEN_ALWAYS, 0, 0); if (h == INVALID_HANDLE_VALUE) return;
    char l[400]; int n = wsprintfA(l, fmt, a, b, c, d); l[n++] = '\r'; l[n++] = '\n'; DWORD w; WriteFile(h, l, n, &w, 0); CloseHandle(h);
}
static int g_threadMode = 0;     // 0 off, 1 log, 2 scheduled (deterministic)
// Deterministic scheduling of the exe's worker threads (BSTaskThread x2, the loader thread): at most ONE game thread runs at a time.
// The main thread (the one that loaded this DLL) owns the baton. A worker only runs while the main thread hands it the baton: at every Present (StandinRunWorkers, called by the d3d9 stand-in)
// and whenever the main thread would block in WaitForSingleObject. A worker gives the baton back when it would block (a wait that is not satisfied at once, Sleep) or ends.
// Result: the order of everything the workers do is a function of the program, not of the OS scheduler.
struct Worker { DWORD tid; HANDLE handle; HANDLE gate, idle, parked; volatile LONG alive; volatile LONG parkedOnce; LPTHREAD_START_ROUTINE fn; LPVOID prm; };
static Worker g_w[8]; static int g_nw = 0; static DWORD g_mainTid = 0; static volatile LONG g_free = 0;
static Worker *cur_worker() { DWORD t = GetCurrentThreadId(); for (int i = 0; i < g_nw; i++) if (g_w[i].tid == t) return &g_w[i]; return 0; }

struct SiteRec { DWORD tid; void *ret; const char *k; unsigned n; };
static SiteRec g_seen[128]; static int g_ns = 0; static unsigned g_frameNo = 0;
static void site_log(const char *kind, void *ret, unsigned a) {   // OBLIVION_THREAD_LOG: each (thread, call site, kind) logged once with the first argument; counts per site are dumped at chosen frames (diagnosis of docs/DEFECTS.md S3b-8)
    DWORD t = GetCurrentThreadId();
    for (int i = 0; i < g_ns; i++) if (g_seen[i].tid == t && g_seen[i].ret == ret && g_seen[i].k == kind) { g_seen[i].n++; return; }
    if (g_ns < 128) { g_seen[g_ns].tid = t; g_seen[g_ns].ret = ret; g_seen[g_ns].k = kind; g_seen[g_ns].n = 1; g_ns++; }
    tlog("site %s tid=%X from=%X a=%X", (unsigned)kind, t, (unsigned)ret, a);
}
static void site_dump(unsigned frame) {
    tlog("DUMP frame %u sites %u", frame, g_ns);
    for (int i = 0; i < g_ns; i++) { char l[96]; wsprintfA(l, "  %s tid=%X from=%X n=%u", g_seen[i].k, g_seen[i].tid, (unsigned)g_seen[i].ret, g_seen[i].n); tlog("%s", (unsigned)l); }
}
static DWORD WINAPI WorkerTramp(LPVOID p) {
    Worker *w = (Worker *)p; w->tid = GetCurrentThreadId(); w->alive = 1;
    SetEvent(w->parked); WaitForSingleObject(w->gate, INFINITE);
    DWORD r = w->fn(w->prm);
    w->alive = 0; SetEvent(w->idle); return r;
}
static void run_workers() {           // main thread: let every started worker run until it blocks or ends
    if (g_free) return;
    for (int i = 0; i < g_nw; i++) { Worker *w = &g_w[i]; if (!w->alive || !w->parkedOnce) continue; ResetEvent(w->idle); SetEvent(w->gate); WaitForSingleObject(w->idle, INFINITE); }
}
static int g_rounds = 1;         // OBLIVION_THREAD_ROUNDS=n: baton rounds per Present (default 1); a worker that yields at every Sleep/Wait otherwise advances one step per frame (spawned actors never finished loading: docs/DEFECTS.md S3b-8)
extern "C" __declspec(dllexport) void __stdcall StandinRunWorkers(void) { static int first = 1; if (first) { first = 0; tlog("StandinRunWorkers first call tid=%X mainTid=%X mode=%d", GetCurrentThreadId(), g_mainTid, g_threadMode); } if (g_threadMode == 2 && GetCurrentThreadId() == g_mainTid) { g_frameNo++; if (g_frameNo == 1800 || g_frameNo == 1814 || g_frameNo == 1818 || g_frameNo == 1830 || g_frameNo == 1860 || g_frameNo == 1900 || g_frameNo == 1950) site_dump(g_frameNo); for (int r = 0; r < g_rounds; r++) run_workers(); } }
static HANDLE __stdcall HkCreateThread(LPSECURITY_ATTRIBUTES sa, SIZE_T ss, LPTHREAD_START_ROUTINE fn, LPVOID prm, DWORD fl, LPDWORD tid) {
    tlog("CreateThread fn=%X param=%X flags=%X from=%X", (unsigned)fn, (unsigned)prm, fl, (unsigned)_ReturnAddress());
    if (g_threadMode != 2 || g_nw >= 8) return CreateThread(sa, ss, fn, prm, fl, tid);
    Worker *w = &g_w[g_nw]; memset(w, 0, sizeof *w); w->fn = fn; w->prm = prm; w->gate = CreateEventA(0, FALSE, FALSE, 0); w->idle = CreateEventA(0, FALSE, FALSE, 0); w->parked = CreateEventA(0, FALSE, FALSE, 0);
    w->handle = CreateThread(sa, ss, WorkerTramp, w, fl | CREATE_SUSPENDED, tid); g_nw++;
    if (!(fl & CREATE_SUSPENDED)) { ResumeThread(w->handle); WaitForSingleObject(w->parked, INFINITE); w->parkedOnce = 1; }
    return w->handle;
}
static DWORD __stdcall HkResumeThread(HANDLE h) {
    for (int i = 0; i < g_nw; i++) if (g_w[i].handle == h && !g_w[i].parkedOnce) { DWORD r = ResumeThread(h); WaitForSingleObject(g_w[i].parked, INFINITE); g_w[i].parkedOnce = 1; tlog("worker %X parked", i); return r; }
    return ResumeThread(h);
}
static DWORD __stdcall HkWait(HANDLE h, DWORD ms) {
    Worker *w = cur_worker(); site_log(w ? "wait-worker" : "wait-main", _ReturnAddress(), ms);
    if (w) {
        for (int spins = 0;; spins++) {
            DWORD r = WaitForSingleObject(h, 0); if (r != WAIT_TIMEOUT) return r;
            if (ms == 0) return r; if (ms != INFINITE && spins >= 3) return WAIT_TIMEOUT;
            ResetEvent(w->gate); SetEvent(w->idle); WaitForSingleObject(w->gate, INFINITE);       // give the baton back, wait until it is handed over again
        }
    }
    if (GetCurrentThreadId() == g_mainTid && !g_free) {
        for (int round = 0; round < 200; round++) {
            DWORD r = WaitForSingleObject(h, 0); if (r != WAIT_TIMEOUT) return r;
            if (ms == 0) return r; run_workers();
        }
        tlog("main wait %X: no progress after 200 rounds, workers run free for this wait", (unsigned)h);
        g_free = 1; for (int i = 0; i < g_nw; i++) if (g_w[i].alive && g_w[i].parkedOnce) SetEvent(g_w[i].gate);
        DWORD r = WaitForSingleObject(h, ms); g_free = 0; return r;
    }
    return WaitForSingleObject(h, ms);
}
static void __stdcall HkEnter(LPCRITICAL_SECTION cs) {     // a critical section held by a parked worker must not block the main thread (and vice versa): hand the baton over until it is free
    if (TryEnterCriticalSection(cs)) return;
    Worker *w = cur_worker();
    for (int spins = 0; !g_free; spins++) {
        if (w) { ResetEvent(w->gate); SetEvent(w->idle); WaitForSingleObject(w->gate, INFINITE); }
        else if (GetCurrentThreadId() == g_mainTid) { if (spins > 2000) break; run_workers(); }
        else break;
        if (TryEnterCriticalSection(cs)) return;
    }
    EnterCriticalSection(cs);
}
static void __stdcall HkSleep(DWORD ms) {
    Worker *w = cur_worker(); site_log(w ? "sleep-worker" : "sleep-main", _ReturnAddress(), ms);
    if (!w && g_threadMode == 2 && GetCurrentThreadId() == g_mainTid && !g_free) run_workers();
    if (w && g_threadMode == 2 && !g_free) { ResetEvent(w->gate); SetEvent(w->idle); WaitForSingleObject(w->gate, INFINITE); return; }
    Sleep(ms);
}// diagnostics: OBLIVION_EXIT_LOG=<file> logs who calls ExitProcess / TerminateProcess (return address and the words above it)
static void __stdcall HkExitProcess(UINT code) {
    char p[MAX_PATH]; if (GetEnvironmentVariableA("OBLIVION_EXIT_LOG", p, MAX_PATH)) { unsigned *sp = (unsigned *)_AddressOfReturnAddress(); char l[600]; int n = wsprintfA(l, "ExitProcess(%u) from %X stack:", code, sp[0]); for (int i = 1; i < 24; i++) n += wsprintfA(l + n, " %X", sp[i]); l[n++] = 10; HANDLE h = CreateFileA(p, FILE_APPEND_DATA, FILE_SHARE_READ | FILE_SHARE_WRITE, 0, OPEN_ALWAYS, 0, 0); if (h != INVALID_HANDLE_VALUE) { DWORD w; WriteFile(h, l, n, &w, 0); CloseHandle(h); } }
    ExitProcess(code);
}
static BOOL __stdcall HkTerminateProcess(HANDLE h, UINT code) {
    char p[MAX_PATH]; if (GetEnvironmentVariableA("OBLIVION_EXIT_LOG", p, MAX_PATH)) { unsigned *sp = (unsigned *)_AddressOfReturnAddress(); char l[600]; int n = wsprintfA(l, "TerminateProcess(%X,%u) from %X stack:", (unsigned)h, code, sp[0]); for (int i = 1; i < 24; i++) n += wsprintfA(l + n, " %X", sp[i]); l[n++] = 10; HANDLE f = CreateFileA(p, FILE_APPEND_DATA, FILE_SHARE_READ | FILE_SHARE_WRITE, 0, OPEN_ALWAYS, 0, 0); if (f != INVALID_HANDLE_VALUE) { DWORD w; WriteFile(f, l, n, &w, 0); CloseHandle(f); } }
    return TerminateProcess(h, code);
}
// Direct3DCreate9 is looked up with GetProcAddress by the game. Windows' compatibility (shim) engine can intercept exactly that lookup and wrap the returned IDirect3D9 in its own object,
// which crashes on our stand-in (the crash was in apphelp.dll, called from the game's Release of the new object, only on some machine states). Resolve it ourselves from the export table.
static FARPROC __stdcall HkGetProcAddress(HMODULE h, LPCSTR name) {
    if (((unsigned)name >> 16) && !strcmp(name, "Direct3DCreate9")) {
        unsigned char *b = (unsigned char *)h; IMAGE_NT_HEADERS *nt = (IMAGE_NT_HEADERS *)(b + ((IMAGE_DOS_HEADER *)b)->e_lfanew); IMAGE_DATA_DIRECTORY dd = nt->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_EXPORT];
        if (dd.VirtualAddress) { IMAGE_EXPORT_DIRECTORY *ex = (IMAGE_EXPORT_DIRECTORY *)(b + dd.VirtualAddress); DWORD *names = (DWORD *)(b + ex->AddressOfNames); WORD *ords = (WORD *)(b + ex->AddressOfNameOrdinals); DWORD *fn = (DWORD *)(b + ex->AddressOfFunctions);
            for (DWORD i = 0; i < ex->NumberOfNames; i++) if (!strcmp((const char *)(b + names[i]), name)) { DWORD rva = fn[ords[i]]; if (rva < dd.VirtualAddress || rva >= dd.VirtualAddress + dd.Size) return (FARPROC)(b + rva); } }
    }
    return GetProcAddress(h, name);
}
static LONG CALLBACK CrashVeh(EXCEPTION_POINTERS *ep) {      // OBLIVION_EXIT_LOG: record an access violation (registers, stack) before the process dies
    if (ep->ExceptionRecord->ExceptionCode != EXCEPTION_ACCESS_VIOLATION) return EXCEPTION_CONTINUE_SEARCH;
    char p[MAX_PATH]; if (!GetEnvironmentVariableA("OBLIVION_EXIT_LOG", p, MAX_PATH)) return EXCEPTION_CONTINUE_SEARCH;
    CONTEXT *c = ep->ContextRecord; char l[3000]; int n = wsprintfA(l, "AV eip=%X addr=%X eax=%X ecx=%X edx=%X ebx=%X esi=%X edi=%X ebp=%X esp=%X stack:", (unsigned)ep->ExceptionRecord->ExceptionAddress, (unsigned)ep->ExceptionRecord->ExceptionInformation[1], c->Eax, c->Ecx, c->Edx, c->Ebx, c->Esi, c->Edi, c->Ebp, c->Esp);
    __try { unsigned *sp = (unsigned *)c->Esp; for (int i = 0; i < 16; i++) n += wsprintfA(l + n, " %X", sp[i]); } __except (EXCEPTION_EXECUTE_HANDLER) {}
    __try { unsigned *sp = (unsigned *)c->Esp; for (int i = 0; i < 160 && n < 2600; i++) { HMODULE hm = 0; char mn[260]; if (sp[i] < 0x10000) continue; if (GetModuleHandleExA(4 /*FROM_ADDRESS*/, (LPCSTR)sp[i], &hm) && GetModuleFileNameA(hm, mn, 260)) n += wsprintfA(l + n, " [%s+%X]", mn, sp[i] - (unsigned)hm); } } __except (EXCEPTION_EXECUTE_HANDLER) {}
    { static const char *sh[] = { "AcGenral.dll", "AcLayers.dll", "AcXtrnal.dll", "AcSpecfc.dll", "AcRes.dll", "apphelp.dll", "AcWinRT.dll", "AcVEHost.dll" }; n += wsprintfA(l + n, " shimdlls:"); for (int i = 0; i < 8; i++) if (GetModuleHandleA(sh[i])) n += wsprintfA(l + n, " %s", sh[i]); }
    l[n++] = 10; HANDLE f = CreateFileA(p, FILE_APPEND_DATA, FILE_SHARE_READ | FILE_SHARE_WRITE, 0, OPEN_ALWAYS, 0, 0); if (f != INVALID_HANDLE_VALUE) { DWORD w; WriteFile(f, l, n, &w, 0); CloseHandle(f); }
    return EXCEPTION_CONTINUE_SEARCH;
}
// ---- background-active (H-39): Retail sleeps (~0% CPU) whenever its window is not the foreground window, so a capture stalls while
// any other game window (another Retail capture or a viblivion instance) has focus. Scripted input never needs focus, so deactivation
// is hidden from the game: WM_ACTIVATEAPP(FALSE) / WM_ACTIVATE(WA_INACTIVE) / WM_KILLFOCUS are not passed to its window procedure,
// and GetActiveWindow answers with the game's own window while the process is in the background. OBLIVION_KEEP_FOCUS_LOSS=1 turns it off.
static WNDPROC g_gameProc = 0; static HWND g_gameWnd = 0;
static LRESULT CALLBACK BgActiveProc(HWND h, UINT m, WPARAM w, LPARAM l) {
    if (!g_gameWnd) g_gameWnd = h;
    if ((m == WM_ACTIVATEAPP && !w) || (m == WM_ACTIVATE && LOWORD(w) == WA_INACTIVE) || m == WM_KILLFOCUS) return 0;
    return CallWindowProcA(g_gameProc, h, m, w, l);
}
static ATOM __stdcall HkRegisterClassA(const WNDCLASSA *wc) {
    if (wc && wc->lpfnWndProc && !g_gameProc) { WNDCLASSA c = *wc; g_gameProc = c.lpfnWndProc; c.lpfnWndProc = BgActiveProc; return RegisterClassA(&c); }
    return RegisterClassA(wc);
}
static HWND __stdcall HkGetActiveWindow(void) { HWND h = GetActiveWindow(); return h ? h : g_gameWnd; }
static void install_hooks() {
    // per-job INI override (2026-11-16, coverage): OBLIVION_INI_SET="Section:key=value|Section:key=value" is written into <exe dir>\Oblivion.ini BEFORE the game reads it (this DLL is a static import, DllMain runs before the entry point). Unset = no effect.
    { char sp[1024]; DWORD sn = GetEnvironmentVariableA("OBLIVION_INI_SET", sp, sizeof(sp)); if (sn > 0 && sn < sizeof(sp)) { char ini[MAX_PATH]; GetModuleFileNameA(0, ini, MAX_PATH); char *sl = ini + lstrlenA(ini); while (sl > ini && sl[-1] != '\\') sl--; lstrcpyA(sl, "Oblivion.ini"); char *q = sp; while (*q) { char *end = q; while (*end && *end != '|') end++; char sv = *end; *end = 0; char *c = q; while (*c && *c != ':') c++; char *eq = c; while (*eq && *eq != '=') eq++; if (*c == ':' && *eq == '=') { *c = 0; *eq = 0; WritePrivateProfileStringA(q, c + 1, eq + 1, ini); } *end = sv; q = sv ? end + 1 : end; } } }
    { char e[8]; if (GetEnvironmentVariableA("OBLIVION_EXIT_LOG", e, 8)) AddVectoredExceptionHandler(1, CrashVeh); }
    patch_iat("KERNEL32.dll", "GetProcAddress", (void *)HkGetProcAddress);
    char e[8];
    if (!GetEnvironmentVariableA("OBLIVION_KEEP_FINDWINDOW", e, 8)) patch_iat("USER32.dll", "FindWindowA", (void *)NoFindWindow);
    if (!GetEnvironmentVariableA("OBLIVION_KEEP_FOCUS_LOSS", e, 8)) { patch_iat("USER32.dll", "RegisterClassA", (void *)HkRegisterClassA); patch_iat("USER32.dll", "GetActiveWindow", (void *)HkGetActiveWindow); }
    if (GetEnvironmentVariableA("OBLIVION_EXIT_LOG", e, 8)) { { patch_iat("KERNEL32.dll", "ExitProcess", (void *)HkExitProcess); patch_iat("KERNEL32.dll", "TerminateProcess", (void *)HkTerminateProcess); } patch_iat("KERNEL32.dll", "TerminateProcess", (void *)HkTerminateProcess); }
    { char rr[16]; if (GetEnvironmentVariableA("OBLIVION_THREAD_ROUNDS", rr, 16)) { int n = atoi(rr); if (n >= 1 && n <= 100000) g_rounds = n; } }
    if (GetEnvironmentVariableA("OBLIVION_THREAD_MODE", e, 8)) { g_threadMode = e[0] == 's' ? 2 : 1; g_mainTid = GetCurrentThreadId(); patch_iat("KERNEL32.dll", "CreateThread", (void *)HkCreateThread);
        if (g_threadMode == 2) { patch_iat("KERNEL32.dll", "ResumeThread", (void *)HkResumeThread); patch_iat("KERNEL32.dll", "WaitForSingleObject", (void *)HkWait); patch_iat("KERNEL32.dll", "Sleep", (void *)HkSleep); patch_iat("KERNEL32.dll", "EnterCriticalSection", (void *)HkEnter); } }
    if (GetEnvironmentVariableA("OBLIVION_FIXED_CLOCK", e, 8) && e[0] == '1') {
        InitializeCriticalSection(&g_cs);
        patch_iat("KERNEL32.dll", "GetTickCount", (void *)FxGetTickCount); patch_iat("WINMM.dll", "timeGetTime", (void *)FxTimeGetTime);
        patch_iat("KERNEL32.dll", "QueryPerformanceCounter", (void *)FxQPC); patch_iat("KERNEL32.dll", "QueryPerformanceFrequency", (void *)FxQPF);
        patch_iat("KERNEL32.dll", "GetSystemTimeAsFileTime", (void *)FxSysTimeFT); patch_iat("KERNEL32.dll", "GetSystemTime", (void *)FxGetSystemTime); patch_iat("KERNEL32.dll", "GetLocalTime", (void *)FxGetLocalTime);
    }
}BOOL WINAPI DllMain(HINSTANCE h, DWORD why, LPVOID) { if (why == DLL_PROCESS_ATTACH) install_hooks(); return TRUE; }












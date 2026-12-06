// Shared helpers for the stand-in DLLs: runtime-generated COM vtable thunks, a locked log, FNV hashing.
// Every COM method is a generated stub:  lea eax,[esp+4]; push eax; push desc; mov eax,handler; call eax; add esp,8; [fldz]; ret N
// so the handler sees (desc, args) with args[0] = this and args[1..] = the stdcall arguments.
#pragma once
#include <windows.h>
#include <stdio.h>
#include <string.h>
#include <stdlib.h>

struct MDesc { const char *name; int nargs; const char *sig; int kind; int slot; bool retfloat; unsigned count; };
typedef unsigned (__cdecl *HandlerFn)(MDesc *d, unsigned *args);

static unsigned long long fnv64(const void *p, unsigned n, unsigned long long h = 1469598103934665603ULL) {
    const unsigned char *b = (const unsigned char *)p;
    for (unsigned i = 0; i < n; i++) { h ^= b[i]; h *= 1099511628211ULL; }
    return h;
}
static bool readable(const void *p, unsigned n) {
    if ((unsigned)p < 0x10000u) return false;
    __try { volatile unsigned char c = 0; const unsigned char *b = (const unsigned char *)p; for (unsigned i = 0; i < n; i += 0x400) c ^= b[i]; if (n) c ^= b[n - 1]; return true; }
    __except (EXCEPTION_EXECUTE_HANDLER) { return false; }
}

// ---- executable thunk memory ----
static unsigned char *g_code = 0; static unsigned g_codeUsed = 0, g_codeCap = 0;
static void *make_thunk(MDesc *d, HandlerFn h) {
    if (!g_code || g_codeUsed + 48 > g_codeCap) { g_codeCap = 0x10000; g_code = (unsigned char *)VirtualAlloc(0, g_codeCap, MEM_COMMIT | MEM_RESERVE, PAGE_EXECUTE_READWRITE); g_codeUsed = 0; }
    unsigned char *p = g_code + g_codeUsed, *s = p;
    *p++ = 0x8D; *p++ = 0x44; *p++ = 0x24; *p++ = 0x04;          // lea eax,[esp+4]
    *p++ = 0x50;                                                  // push eax
    *p++ = 0x68; *(unsigned *)p = (unsigned)d; p += 4;            // push desc
    *p++ = 0xB8; *(unsigned *)p = (unsigned)h; p += 4;            // mov eax, handler
    *p++ = 0xFF; *p++ = 0xD0;                                     // call eax
    *p++ = 0x83; *p++ = 0xC4; *p++ = 0x08;                        // add esp,8
    if (d->retfloat) { *p++ = 0xD9; *p++ = 0xEE; }                // fldz
    *p++ = 0xC2; *(unsigned short *)p = (unsigned short)((d->nargs + 1) * 4); p += 2;   // ret N
    g_codeUsed += (unsigned)(p - s) + 3 & ~3u;
    return s;
}
// build a vtable from a method table (IUnknown's three slots come from the table too)
static void **make_vtable(MDesc *tab, int n, HandlerFn h) {
    void **vt = (void **)HeapAlloc(GetProcessHeap(), HEAP_ZERO_MEMORY, n * sizeof(void *));
    for (int i = 0; i < n; i++) vt[i] = make_thunk(&tab[i], h);
    return vt;
}

// ---- log ----
struct Log {
    CRITICAL_SECTION cs; HANDLE h; char *buf; unsigned len, cap; bool on;
    void init(const char *envname) {
        InitializeCriticalSection(&cs); h = INVALID_HANDLE_VALUE; buf = 0; len = 0; cap = 1 << 18; on = false;
        char path[MAX_PATH]; if (GetEnvironmentVariableA(envname, path, MAX_PATH) && path[0]) {
            h = CreateFileA(path, GENERIC_WRITE, FILE_SHARE_READ, 0, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, 0);
            if (h != INVALID_HANDLE_VALUE) { on = true; buf = (char *)HeapAlloc(GetProcessHeap(), 0, cap); }
        }
    }
    void flush_nolock() { if (len && h != INVALID_HANDLE_VALUE) { DWORD w; WriteFile(h, buf, len, &w, 0); } len = 0; }
    void flush() { if (!on) return; EnterCriticalSection(&cs); flush_nolock(); LeaveCriticalSection(&cs); }
    void put(const char *s, unsigned n) { if (!on) return; if (len + n + 1 > cap) flush_nolock(); memcpy(buf + len, s, n); len += n; }
};

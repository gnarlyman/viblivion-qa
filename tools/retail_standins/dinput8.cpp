// Stand-in dinput8.dll: keyboard + mouse driven by a frame-indexed script (OBLIVION_INPUT_SCRIPT), no gamepad.
// Script lines (frame = StandinFrameCounter of the d3d9 stand-in; '#' comments):
//   <frame> key_down <DIK>      <frame> key_up <DIK>      <frame> mouse_move <dx> <dy>      <frame> mouse_button <n> down|up      <frame> text <chars>
//   <frame> face <hex formID>   turn the player (+0x28 yaw, radians) toward that reference: the game's own LookupFormByID (0x004471A0), positions at +0x2C/+0x30, yaw = atan2(dx, dy) (0 = +Y, positive toward +X; measured: mouse +150 = +0.3 rad)
// 'text' types the characters one key per two frames (down, up) with Shift where needed. OBLIVION_DINPUT_LOG=<file> logs every call.
#include "common.h"
#include <math.h>
#pragma comment(linker, "/EXPORT:DirectInput8Create=_DirectInput8Create@20")
enum { I_DI, I_KBD, I_MOUSE, I_COUNT };
struct Ev { unsigned frame; int type; int a, b; };   // type 0 key_down(a=dik) 1 key_up 2 mouse_move(a=dx,b=dy) 3 mouse_button down(a=n) 4 mouse_button up
struct DObj { void **vtbl; int refs; int kind; int wide; unsigned cur; unsigned char keys[256]; unsigned char btn[8]; int pdx, pdy, pdz; unsigned lastMoveFrame; unsigned bufsize; unsigned seq;
              struct Q { unsigned ofs, data, ts, seq; } q[256]; int qn; };
static HANDLE g_heap; static void **g_vt[I_COUNT]; static Log g_log;
static Ev *g_ev = 0; static int g_nev = 0, g_capev = 0; static unsigned (__stdcall *g_frameFn)(void);
static unsigned frame() { if (!g_frameFn) { HMODULE m = GetModuleHandleA("d3d9.dll"); if (m) g_frameFn = (unsigned (__stdcall *)(void))GetProcAddress(m, "StandinFrameCounter"); } return g_frameFn ? g_frameFn() : 0; }
static void addev(unsigned f, int t, int a, int b) { if (g_nev == g_capev) { g_capev = g_capev ? g_capev * 2 : 1024; g_ev = (Ev *)HeapReAlloc(g_heap, 0, g_ev ? g_ev : HeapAlloc(g_heap, 0, 4), g_capev * sizeof(Ev)); } g_ev[g_nev].frame = f; g_ev[g_nev].type = t; g_ev[g_nev].a = a; g_ev[g_nev].b = b; g_nev++; }
static void textkey(char c, int *dik, int *shift) {
    static const char *row1 = "qwertyuiop", *row2 = "asdfghjkl", *row3 = "zxcvbnm"; *shift = 0; *dik = 0;
    if (c >= 'A' && c <= 'Z') { *shift = 1; c = (char)(c - 'A' + 'a'); }
    const char *p;
    if (c >= 'a' && c <= 'z') { if ((p = strchr(row1, c))) *dik = 0x10 + (int)(p - row1); else if ((p = strchr(row2, c))) *dik = 0x1E + (int)(p - row2); else if ((p = strchr(row3, c))) *dik = 0x2C + (int)(p - row3); return; }
    if (c >= '1' && c <= '9') { *dik = 2 + (c - '1'); return; } if (c == '0') { *dik = 0x0B; return; }
    const char *sh = "!@#$%^&*()", *p2; if (c && (p2 = strchr(sh, c))) { *shift = 1; *dik = 2 + (int)(p2 - sh); return; }
    switch (c) { case ' ': *dik = 0x39; break; case '\n': *dik = 0x1C; break; case '-': *dik = 0x0C; break; case '_': *dik = 0x0C; *shift = 1; break; case '=': *dik = 0x0D; break; case '+': *dik = 0x0D; *shift = 1; break;
        case '[': *dik = 0x1A; break; case ']': *dik = 0x1B; break; case ';': *dik = 0x27; break; case ':': *dik = 0x27; *shift = 1; break; case '\'': *dik = 0x28; break; case '"': *dik = 0x28; *shift = 1; break;
        case ',': *dik = 0x33; break; case '.': *dik = 0x34; break; case '/': *dik = 0x35; break; case '?': *dik = 0x35; *shift = 1; break; case '\\': *dik = 0x2B; break; case '`': *dik = 0x29; break; }
}
static int evcmp(const void *x, const void *y) { const Ev *a = (const Ev *)x, *b = (const Ev *)y; if (a->frame != b->frame) return a->frame < b->frame ? -1 : 1; return 0; }
static void load_script() {
    char path[MAX_PATH]; if (!GetEnvironmentVariableA("OBLIVION_INPUT_SCRIPT", path, MAX_PATH)) return;
    FILE *f = fopen(path, "r"); if (!f) return; char line[1024];
    while (fgets(line, sizeof line, f)) {
        char *p = line; while (*p == ' ' || *p == '\t') p++; if (*p == '#' || *p == '\r' || *p == '\n' || !*p) continue;
        char *e; unsigned fr = (unsigned)strtoul(p, &e, 10); p = e; while (*p == ' ' || *p == '\t') p++; char verb[32]; int n = 0; while (*p && *p != ' ' && *p != '\t' && *p != '\r' && *p != '\n' && n < 31) verb[n++] = *p++; verb[n] = 0; while (*p == ' ' || *p == '\t') p++;
        if (!strcmp(verb, "key_down")) addev(fr, 0, (int)strtol(p, 0, 0), 0);
        else if (!strcmp(verb, "key_up")) addev(fr, 1, (int)strtol(p, 0, 0), 0);
        else if (!strcmp(verb, "mouse_move")) { int dx = (int)strtol(p, &e, 0); int dy = (int)strtol(e, 0, 0); addev(fr, 2, dx, dy); }
        else if (!strcmp(verb, "mouse_button")) { int b = (int)strtol(p, &e, 0); while (*e == ' ') e++; addev(fr, strncmp(e, "down", 4) == 0 ? 3 : 4, b, 0); }
        else if (!strcmp(verb, "face")) addev(fr, 5, (int)strtoul(p, 0, 16), 0);
        else if (!strcmp(verb, "text")) {
            char *t = p; size_t L = strlen(t); while (L && (t[L - 1] == '\n' || t[L - 1] == '\r')) t[--L] = 0;
            unsigned at = fr; for (size_t i = 0; i < L; i++) { int dik, sh; textkey(t[i], &dik, &sh); if (!dik) continue; if (sh) addev(at, 0, 0x2A, 0); addev(at, 0, dik, 0); addev(at + 1, 1, dik, 0); if (sh) addev(at + 1, 1, 0x2A, 0); at += 2; }
        }
    }
    fclose(f);
    // stable sort by frame (insertion sort keeps file order inside a frame)
    for (int i = 1; i < g_nev; i++) { Ev x = g_ev[i]; int j = i - 1; while (j >= 0 && g_ev[j].frame > x.frame) { g_ev[j + 1] = g_ev[j]; j--; } g_ev[j + 1] = x; }
}
static int g_evpos[I_COUNT][1];    // unused placeholder
// OBLIVION_INPUT_LOG=<file>: every script event as it is delivered to a device: "IN frame=<n> kbd dik=<k> down|up" / "IN frame=<n> mouse dx=<x> dy=<y>" / "IN frame=<n> btn <b> down|up" (run validation: proves input reached the game's devices)
static HANDLE g_inH = INVALID_HANDLE_VALUE; static bool g_inTried = false;
static void inlog(const char *fmt, unsigned f, int a, int b) { if (!g_inTried) { g_inTried = true; char p[MAX_PATH]; if (GetEnvironmentVariableA("OBLIVION_INPUT_LOG", p, MAX_PATH) && p[0]) g_inH = CreateFileA(p, GENERIC_WRITE, FILE_SHARE_READ, 0, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, 0); } if (g_inH == INVALID_HANDLE_VALUE) return; char l[100]; int n = wsprintfA(l, fmt, f, a, b); DWORD w; WriteFile(g_inH, l, n, &w, 0); }
static void enqueue(DObj *o, unsigned ofs, unsigned data) { if (o->qn < 256) { o->q[o->qn].ofs = ofs; o->q[o->qn].data = data; o->q[o->qn].ts = GetTickCount() * 0 + o->cur; o->q[o->qn].seq = ++o->seq; o->qn++; } }
static void do_face(unsigned id) {      // runs on the thread that polls the mouse (the game's main thread)
    float yaw = 0, dist = 0, dzv = 0; int ok = 0; unsigned form = 0, pl = 0;
    __try {
        form = (unsigned)((void *(__stdcall *)(unsigned))0x004471A0)(id); pl = *(unsigned *)0x00B333C4;
        if (form && pl) { float dx = *(float *)(form + 0x2C) - *(float *)(pl + 0x2C), dy = *(float *)(form + 0x30) - *(float *)(pl + 0x30); yaw = atan2f(dx, dy); dist = sqrtf(dx * dx + dy * dy); dzv = *(float *)(form + 0x34) - *(float *)(pl + 0x34); *(float *)(pl + 0x28) = yaw; ok = 1; }
    } __except (EXCEPTION_EXECUTE_HANDLER) { ok = -1; }
    inlog("FACE frame=%u form=%d ok=%d\n", frame(), (int)form, ok); inlog("FACE frame=%u yaw_milli=%d id=%d\n", frame(), (int)(yaw * 1000), (int)id); inlog("FACE frame=%u dist_milli=%d dz_milli=%d\n", frame(), (int)(dist * 1000), (int)(dzv * 1000));
}
static void advance(DObj *o) {       // apply every script event up to the current frame to this device
    unsigned f = frame(); o->lastMoveFrame = f;
    while ((int)o->cur < g_nev && g_ev[o->cur].frame <= f) {
        Ev &e = g_ev[o->cur++];
        if (o->kind == I_KBD && e.type <= 1) { int k = e.a & 0xFF; unsigned char v = e.type == 0 ? 0x80 : 0; if (o->keys[k] != v) { o->keys[k] = v; enqueue(o, k, v); inlog(v ? "IN frame=%u kbd dik=%d down\n" : "IN frame=%u kbd dik=%d up\n", f, k, 0); } }
        else if (o->kind == I_MOUSE && e.type == 2) { o->pdx += e.a; o->pdy += e.b; if (e.a) enqueue(o, 0, (unsigned)e.a); if (e.b) enqueue(o, 4, (unsigned)e.b); inlog("IN frame=%u mouse dx=%d dy=%d\n", f, e.a, e.b); }
        else if (o->kind == I_MOUSE && e.type == 5) do_face((unsigned)e.a);
        else if (o->kind == I_MOUSE && (e.type == 3 || e.type == 4)) { int b = e.a & 7; unsigned char v = e.type == 3 ? 0x80 : 0; if (o->btn[b] != v) { o->btn[b] = v; enqueue(o, 12 + b, v); inlog(v ? "IN frame=%u btn %d down\n" : "IN frame=%u btn %d up\n", f, b, 0); } }
    }
}
// cur is both the script cursor and (for timestamps) a monotonic counter; keep a separate frame-based timestamp
static const unsigned char kGuidKbd[16] = { 0x61, 0x2B, 0x1D, 0x6F, 0xA0, 0xD5, 0xCF, 0x11, 0xBF, 0xC7, 0x44, 0x45, 0x53, 0x54, 0x00, 0x00 };
static const unsigned char kGuidMouse[16] = { 0x60, 0x2B, 0x1D, 0x6F, 0xA0, 0xD5, 0xCF, 0x11, 0xBF, 0xC7, 0x44, 0x45, 0x53, 0x54, 0x00, 0x00 };
#define IU {"QueryInterface",2,""},{"AddRef",0,""},{"Release",0,""}
static MDesc t_di[] = { IU, {"CreateDevice",3,""},{"EnumDevices",4,""},{"GetDeviceStatus",1,""},{"RunControlPanel",2,""},{"Initialize",2,""},{"FindDevice",3,""},{"EnumDevicesBySemantics",5,""},{"ConfigureDevices",4,""} };
static MDesc t_dev[] = { IU, {"GetCapabilities",1,""},{"EnumObjects",3,""},{"GetProperty",2,""},{"SetProperty",2,""},{"Acquire",0,""},{"Unacquire",0,""},{"GetDeviceState",2,""},{"GetDeviceData",4,""},{"SetDataFormat",1,""},{"SetEventNotification",1,""},
    {"SetCooperativeLevel",2,""},{"GetObjectInfo",3,""},{"GetDeviceInfo",1,""},{"RunControlPanel",2,""},{"Initialize",3,""},{"CreateEffect",4,""},{"EnumEffects",3,""},{"GetEffectInfo",2,""},{"GetForceFeedbackState",1,""},{"SendForceFeedbackCommand",1,""},
    {"EnumCreatedEffectObjects",3,""},{"Escape",1,""},{"Poll",0,""},{"SendDeviceData",4,""},{"EnumEffectsInFile",4,""},{"WriteEffectToFile",4,""},{"BuildActionMap",3,""},{"SetActionMap",3,""},{"GetImageInfo",1,""} };
static DObj *newobj(int kind) { DObj *o = (DObj *)HeapAlloc(g_heap, HEAP_ZERO_MEMORY, sizeof(DObj)); o->vtbl = g_vt[kind]; o->refs = 1; o->kind = kind; return o; }
static void fill_inst(unsigned char *p, int kind, int wide) {
    unsigned sz = wide ? 1100 : 580; memset(p, 0, sz); *(unsigned *)p = sz; memcpy(p + 4, kind == I_KBD ? kGuidKbd : kGuidMouse, 16); memcpy(p + 20, kind == I_KBD ? kGuidKbd : kGuidMouse, 16);
    *(unsigned *)(p + 36) = kind == I_KBD ? 0x0103 : 0x0102;
    const char *nm = kind == I_KBD ? "Keyboard" : "Mouse";
    if (wide) { for (int i = 0; nm[i]; i++) { ((wchar_t *)(p + 40))[i] = nm[i]; ((wchar_t *)(p + 40 + 520))[i] = nm[i]; } } else { strcpy((char *)p + 40, nm); strcpy((char *)p + 40 + 260, nm); }
}
typedef BOOL (__stdcall *EnumCb)(const void *, void *);
static void logcall(MDesc *d, unsigned *a, unsigned hr) {
    if (!g_log.on) return; EnterCriticalSection(&g_log.cs); char l[256]; int n = sprintf(l, "F%u %s::%s", frame(), ((DObj *)a[0])->kind == I_DI ? "DInput" : ((DObj *)a[0])->kind == I_KBD ? "Keyboard" : "Mouse", d->name);
    for (int i = 0; i < d->nargs && i < 4; i++) n += sprintf(l + n, " %X", a[i + 1]); n += sprintf(l + n, " = %X", hr); if (d->slot == 10 && a[3] && readable((void *)a[3], 4)) n += sprintf(l + n, " n=%u", *(unsigned *)a[3]); n += sprintf(l + n, "\n"); g_log.put(l, n); g_log.flush_nolock(); LeaveCriticalSection(&g_log.cs);
}
static unsigned __cdecl handler(MDesc *d, unsigned *a) {
    DObj *o = (DObj *)a[0]; unsigned s = d->slot; unsigned hr = 0;
    if (s == 0) { const unsigned *iid = (const unsigned *)a[1]; if (!a[2]) hr = 0x80004003u; else { o->refs++; *(DObj **)a[2] = o; } }
    else if (s == 1) hr = ++o->refs; else if (s == 2) hr = o->refs > 0 ? --o->refs : 0;
    else if (o->kind == I_DI) switch (s) {
        case 3: { const unsigned char *g = (const unsigned char *)a[1]; if (!a[2]) { hr = 0x80070057; break; } int k = 0;
            if (g && readable(g, 16)) { if (!memcmp(g, kGuidKbd, 16) || *(unsigned *)g == 0x6F1D2B82) k = I_KBD; else if (!memcmp(g, kGuidMouse, 16) || *(unsigned *)g == 0x6F1D2B83) k = I_MOUSE; }
            if (!k) { hr = 0x80040154; *(void **)a[2] = 0; break; } DObj *n = newobj(k); n->wide = o->wide; *(DObj **)a[2] = n; break; }
        case 4: { unsigned dt = a[1]; EnumCb cb = (EnumCb)a[2]; unsigned char inst[1100];
            if (cb) { if (dt == 0 || dt == 3 || dt == 0x11) { fill_inst(inst, I_KBD, o->wide); if (!cb(inst, (void *)a[3])) break; }
                      if (dt == 0 || dt == 2 || dt == 0x12) { fill_inst(inst, I_MOUSE, o->wide); cb(inst, (void *)a[3]); } } break; }
        case 5: hr = 1; break;      // device status: DI_NOTATTACHED-like for anything; unused
        case 7: break;
        case 8: hr = 0x80040154; break;
        case 9: hr = 0x80040154; break;     // EnumDevicesBySemantics: no action-mapped devices (game does not use them)
        case 10: break;
    } else switch (s) {
        case 3: { unsigned *c = (unsigned *)a[1]; if (c) { unsigned sz = c[0]; if (sz > 44) sz = 44; memset(c, 0, sz); c[0] = sz ? c[0] : 44; c[0] = 44; c[1] = 1; c[2] = o->kind == I_KBD ? 0x0103 : 0x0102; c[3] = o->kind == I_KBD ? 0 : 3; c[4] = o->kind == I_KBD ? 128 : 8; } break; }
        case 4: break;
        case 5: { const unsigned *g = (const unsigned *)a[1]; unsigned *h = (unsigned *)a[2]; if (h && g == (const unsigned *)1) h[4] = o->bufsize; break; }
        case 6: { const unsigned *g = (const unsigned *)a[1]; unsigned *h = (unsigned *)a[2]; if (h && g == (const unsigned *)1) o->bufsize = h[4]; break; }
        case 7: case 8: break;
        case 9: {   // GetDeviceState(cb, data)
            unsigned cb = a[1]; unsigned char *p = (unsigned char *)a[2]; if (!p) { hr = 0x80070057; break; } advance(o);
            if (o->kind == I_KBD) { memset(p, 0, cb); memcpy(p, o->keys, cb < 256 ? cb : 256); }
            else { memset(p, 0, cb); if (cb >= 12) { ((int *)p)[0] = o->pdx; ((int *)p)[1] = o->pdy; ((int *)p)[2] = 0; } o->pdx = o->pdy = 0; for (int i = 0; i < 8 && 12 + i < (int)cb; i++) p[12 + i] = o->btn[i]; }
            break; }
        case 10: {  // GetDeviceData(cbObjectData, rgdod, pdwInOut, flags)
            unsigned cb = a[1]; unsigned char *p = (unsigned char *)a[2]; unsigned *pn = (unsigned *)a[3]; unsigned fl = a[4]; advance(o);
            if (!pn) { hr = 0x80070057; break; } unsigned want = p ? *pn : 0xFFFFFFFF; unsigned n = 0;
            while (n < want && (int)n < o->qn) { if (p) { unsigned char *r = p + n * cb; memset(r, 0, cb); if (cb >= 20) { ((unsigned *)r)[0] = o->q[n].ofs; ((unsigned *)r)[1] = o->q[n].data; ((unsigned *)r)[2] = o->q[n].ts; ((unsigned *)r)[3] = o->q[n].seq; } } n++; }
            if (!(fl & 1)) { for (int i = (int)n; i < o->qn; i++) o->q[i - n] = o->q[i]; o->qn -= (int)n; }
            *pn = n; break; }
        case 11: break;
        case 13: break;
        case 15: { unsigned char *p = (unsigned char *)a[1]; if (p) fill_inst(p, o->kind, o->wide); break; }
        case 25: break;
        default: break;
    }
    logcall(d, a, hr); return hr;
}
extern "C" long __stdcall DirectInput8Create(HINSTANCE hinst, unsigned ver, const unsigned *riid, void **ppv, void *outer) {
    if (g_log.on) { char l[100]; int n = sprintf(l, "DirectInput8Create ver %X\n", ver); g_log.put(l, n); g_log.flush_nolock(); } if (!ppv) return 0x80070057; DObj *o = newobj(I_DI); o->wide = (riid && readable(riid, 16) && riid[0] == 0xBF798031) ? 1 : 0; *ppv = o; return 0;
}
BOOL WINAPI DllMain(HINSTANCE h, DWORD why, LPVOID) {
    if (why == DLL_PROCESS_ATTACH) {
        DisableThreadLibraryCalls(h); g_heap = HeapCreate(0, 0x10000, 0); g_log.init("OBLIVION_DINPUT_LOG");
        for (int k = 0; k < I_COUNT; k++) { MDesc *t = k == I_DI ? t_di : t_dev; int n = k == I_DI ? sizeof t_di / sizeof t_di[0] : sizeof t_dev / sizeof t_dev[0]; for (int i = 0; i < n; i++) { t[i].kind = k; t[i].slot = i; } }
        g_vt[I_DI] = make_vtable(t_di, sizeof t_di / sizeof t_di[0], handler); g_vt[I_KBD] = g_vt[I_MOUSE] = make_vtable(t_dev, sizeof t_dev / sizeof t_dev[0], handler);
        load_script();
    } else if (why == DLL_PROCESS_DETACH) g_log.flush();
    return TRUE;
}


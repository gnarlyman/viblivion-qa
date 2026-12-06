// Stand-in dsound.dll: accepts everything, buffers hold memory, play position advances deterministically per frame
// (frame = StandinFrameCounter of the d3d9 stand-in; 1 frame = 1/60 s of audio).
#include "common.h"
#pragma comment(linker, "/EXPORT:DirectSoundCreate=_DirectSoundCreate@12,@1")
#pragma comment(linker, "/EXPORT:DirectSoundCreate8=_DirectSoundCreate8@12,@11")
enum { D_DS, D_BUF, D_LISTENER, D_3DBUF, D_COUNT };
struct DObj { void **vtbl; int refs; int kind; unsigned char *mem; unsigned size, flags, freq, avgbps, status; int vol, pan; unsigned pos, startPos, startFrame; unsigned char wfx[40]; DObj *owner; };
static Log g_log; static HANDLE g_heap; static void **g_vt[D_COUNT]; static unsigned (__stdcall *g_frameFn)(void);
static unsigned frame() { if (!g_frameFn) { HMODULE m = GetModuleHandleA("d3d9.dll"); if (m) g_frameFn = (unsigned (__stdcall *)(void))GetProcAddress(m, "StandinFrameCounter"); } return g_frameFn ? g_frameFn() : 0; }
#define IU {"QueryInterface",2,""},{"AddRef",0,""},{"Release",0,""}
static MDesc t_ds[] = { IU, {"CreateSoundBuffer",3,""},{"GetCaps",1,""},{"DuplicateSoundBuffer",2,""},{"SetCooperativeLevel",2,""},{"Compact",0,""},{"GetSpeakerConfig",1,""},{"SetSpeakerConfig",1,""},{"Initialize",1,""},{"VerifyCertification",1,""} };
static MDesc t_buf[] = { IU, {"GetCaps",1,""},{"GetCurrentPosition",2,""},{"GetFormat",3,""},{"GetVolume",1,""},{"GetPan",1,""},{"GetFrequency",1,""},{"GetStatus",1,""},{"Initialize",2,""},{"Lock",7,""},{"Play",3,""},
    {"SetCurrentPosition",1,""},{"SetFormat",1,""},{"SetVolume",1,""},{"SetPan",1,""},{"SetFrequency",1,""},{"Stop",0,""},{"Unlock",4,""},{"Restore",0,""},{"SetFX",3,""},{"AcquireResources",3,""},{"GetObjectInPath",4,""} };
static MDesc t_lis[] = { IU, {"GetAllParameters",1,""},{"GetDistanceFactor",1,""},{"GetDopplerFactor",1,""},{"GetOrientation",2,""},{"GetPosition",1,""},{"GetRolloffFactor",1,""},{"GetVelocity",1,""},{"SetAllParameters",2,""},{"SetDistanceFactor",2,""},{"SetDopplerFactor",2,""},
    {"SetOrientation",7,""},{"SetPosition",4,""},{"SetRolloffFactor",2,""},{"SetVelocity",4,""},{"CommitDeferredSettings",0,""} };
static MDesc t_3db[] = { IU, {"GetAllParameters",1,""},{"GetConeAngles",2,""},{"GetConeOrientation",1,""},{"GetConeOutsideVolume",1,""},{"GetMaxDistance",1,""},{"GetMinDistance",1,""},{"GetMode",1,""},{"GetPosition",1,""},{"GetVelocity",1,""},
    {"SetAllParameters",2,""},{"SetConeAngles",3,""},{"SetConeOrientation",4,""},{"SetConeOutsideVolume",2,""},{"SetMaxDistance",2,""},{"SetMinDistance",2,""},{"SetMode",2,""},{"SetPosition",4,""},{"SetVelocity",4,""} };

static DObj *newobj(int kind) { DObj *o = (DObj *)HeapAlloc(g_heap, HEAP_ZERO_MEMORY, sizeof(DObj)); o->vtbl = g_vt[kind]; o->refs = 1; o->kind = kind; o->freq = 44100; o->avgbps = 176400; return o; }
static unsigned bpf(DObj *b) { unsigned v = b->avgbps / 60; return v ? v : 1; }
static void update(DObj *b) {          // advance the play cursor to the current frame
    if (!(b->status & 1) || !b->size) return;
    unsigned f = frame(); unsigned long long adv = (unsigned long long)(f - b->startFrame) * bpf(b); unsigned long long p = b->startPos + adv;
    if (b->status & 4) b->pos = (unsigned)(p % b->size);
    else if (p >= b->size) { b->status &= ~1u; b->pos = 0; } else b->pos = (unsigned)p;
}
static unsigned __cdecl handler2(MDesc *d, unsigned *a);
static unsigned __cdecl handler(MDesc *d, unsigned *a) {
    unsigned hr = handler2(d, a);
    if (g_log.on) { EnterCriticalSection(&g_log.cs); char l[200]; int n = sprintf(l, "F%u %s", frame(), d->name); for (int i = 0; i < d->nargs && i < 7; i++) n += sprintf(l + n, " %X", a[i + 1]); n += sprintf(l + n, " = %X\n", hr); g_log.put(l, n); g_log.flush_nolock(); LeaveCriticalSection(&g_log.cs); }
    return hr;
}
static unsigned __cdecl handler2(MDesc *d, unsigned *a) {
    DObj *o = (DObj *)a[0]; unsigned s = d->slot;
    if (s == 0) {
        const unsigned *iid = (const unsigned *)a[1]; if (!a[2]) return 0x80004003u;
        if (iid && o->kind == D_BUF && iid[0] == 0x279AFA86) { DObj *n = newobj(D_3DBUF); n->owner = o; *(DObj **)a[2] = n; return 0; }
        if (iid && o->kind == D_BUF && iid[0] == 0x279AFA84) { DObj *n = newobj(D_LISTENER); n->owner = o; *(DObj **)a[2] = n; return 0; }
        if (iid && iid[0] == 0xB0210783) { *(void **)a[2] = 0; return 0x80004002u; }   // IDirectSoundNotify: not offered
        o->refs++; *(DObj **)a[2] = o; return 0;
    }
    if (s == 1) return ++o->refs;
    if (s == 2) { if (o->refs > 0) o->refs--; if (!o->refs && o->mem) { HeapFree(g_heap, 0, o->mem); o->mem = 0; } return o->refs; }
    switch (o->kind) {
    case D_DS: switch (s) {
        case 3: { unsigned *desc = (unsigned *)a[1]; if (!desc || !a[2]) return 0x80070057; DObj *b = newobj(D_BUF); b->flags = desc[1]; b->size = desc[2];
            if (desc[1] & 1) b->size = 4096;                                       // primary buffer
            if (b->size > 0x4000000) b->size = 0x4000000;
            b->mem = (unsigned char *)HeapAlloc(g_heap, HEAP_ZERO_MEMORY, b->size ? b->size : 4);
            if (desc[4] && readable((void *)desc[4], 16)) { memcpy(b->wfx, (void *)desc[4], 18); b->freq = *(unsigned *)(b->wfx + 4); b->avgbps = *(unsigned *)(b->wfx + 8); }
            *(DObj **)a[2] = b; return 0; }
        case 4: { unsigned *c = (unsigned *)a[1]; if (!c) return 0x80070057; unsigned sz = c[0]; memset(c, 0, sz < 96 ? sz : 96); c[0] = sz; c[1] = 0xF1F; c[2] = 100; c[3] = 200000; c[4] = 1; for (int i = 5; i < 14 && i * 4 < (int)sz; i++) c[i] = 32; return 0; }
        case 5: { DObj *src = (DObj *)a[1]; if (!a[2]) return 0x80070057; DObj *b = newobj(D_BUF); memcpy(&b->flags, &src->flags, 8); b->size = src->size; b->freq = src->freq; b->avgbps = src->avgbps; memcpy(b->wfx, src->wfx, 40); b->mem = (unsigned char *)HeapAlloc(g_heap, HEAP_ZERO_MEMORY, b->size ? b->size : 4); if (src->mem) memcpy(b->mem, src->mem, b->size); *(DObj **)a[2] = b; return 0; }
        case 8: if (a[1]) *(unsigned *)a[1] = 2; return 0;
        } return 0;
    case D_BUF: switch (s) {
        case 3: { unsigned *c = (unsigned *)a[1]; if (c) { c[0] = 20; c[1] = o->flags; c[2] = o->size; c[3] = 0; c[4] = 0; } return 0; }
        case 4: update(o); if (a[1]) *(unsigned *)a[1] = o->pos; if (a[2]) *(unsigned *)a[2] = o->size ? (o->pos + bpf(o) * 2) % o->size : 0; return 0;
        case 5: { if (a[1]) memcpy((void *)a[1], o->wfx, a[2] < 18 ? a[2] : 18); if (a[3]) *(unsigned *)a[3] = 18; return 0; }
        case 6: if (a[1]) *(int *)a[1] = o->vol; return 0;
        case 7: if (a[1]) *(int *)a[1] = o->pan; return 0;
        case 8: if (a[1]) *(unsigned *)a[1] = o->freq; return 0;
        case 9: update(o); if (a[1]) *(unsigned *)a[1] = o->status; return 0;
        case 11: { unsigned off = a[1], n = a[2]; if (a[7] & 2) { off = 0; n = o->size; } if (off > o->size) return 0x80070057; if (n > o->size) n = o->size;
            unsigned n1 = o->size - off < n ? o->size - off : n; if (a[3]) *(unsigned char **)a[3] = o->mem + off; if (a[4]) *(unsigned *)a[4] = n1;
            if (a[5]) *(unsigned char **)a[5] = n > n1 ? o->mem : 0; if (a[6]) *(unsigned *)a[6] = n - n1; return 0; }
        case 12: update(o); if (!(o->status & 1)) { o->startPos = o->pos; o->startFrame = frame(); } o->status |= 1 | ((a[3] & 1) ? 4 : 0); if (!(a[3] & 1)) o->status &= ~4u; return 0;
        case 13: o->pos = a[1]; o->startPos = a[1]; o->startFrame = frame(); return 0;
        case 14: if (a[1] && readable((void *)a[1], 16)) { memcpy(o->wfx, (void *)a[1], 16); o->freq = *(unsigned *)(o->wfx + 4); o->avgbps = *(unsigned *)(o->wfx + 8); } return 0;
        case 15: o->vol = (int)a[1]; return 0; case 16: o->pan = (int)a[1]; return 0;
        case 17: o->freq = a[1] ? a[1] : o->freq; return 0;
        case 18: update(o); o->status &= ~1u; return 0;
        case 19: return 0;
        } return 0;
    case D_LISTENER: case D_3DBUF: if (d->name[0] == 'G') {   // getters: zero the out buffers (sizes: AllParameters = its dwSize, Position/Velocity = 12 bytes, rest = 4)
            for (int i = 1; i <= d->nargs; i++) if (a[i] >= 0x10000) { unsigned n = 4; if (!strcmp(d->name, "GetAllParameters")) { unsigned sz = *(unsigned *)a[i]; n = (sz >= 4 && sz <= 256) ? sz : 4; unsigned keep = n >= 4 ? sz : 0; memset((void *)a[i], 0, n); if (n > 4) *(unsigned *)a[i] = keep; continue; } if (!strcmp(d->name, "GetPosition") || !strcmp(d->name, "GetVelocity") || !strcmp(d->name, "GetOrientation") || !strcmp(d->name, "GetConeOrientation")) n = 12; memset((void *)a[i], 0, n); } } return 0;
    }
    return 0;
}
static void init_tab(int k, MDesc *t, int n) { for (int i = 0; i < n; i++) { t[i].kind = k; t[i].slot = i; } g_vt[k] = make_vtable(t, n, handler); }
static bool init() {
    static bool done = false; if (done) return true; done = true; g_heap = HeapCreate(0, 0x10000, 0); g_log.init("OBLIVION_DSOUND_LOG");
    init_tab(D_DS, t_ds, sizeof t_ds / sizeof t_ds[0]); init_tab(D_BUF, t_buf, sizeof t_buf / sizeof t_buf[0]); init_tab(D_LISTENER, t_lis, sizeof t_lis / sizeof t_lis[0]); init_tab(D_3DBUF, t_3db, sizeof t_3db / sizeof t_3db[0]);
    return true;
}
extern "C" long __stdcall DirectSoundCreate(const void *guid, void **pp, void *outer) { init(); if (!pp) return 0x80070057; *pp = newobj(D_DS); return 0; }
extern "C" long __stdcall DirectSoundCreate8(const void *guid, void **pp, void *outer) { init(); if (!pp) return 0x80070057; *pp = newobj(D_DS); return 0; }
BOOL WINAPI DllMain(HINSTANCE h, DWORD why, LPVOID) { if (why == DLL_PROCESS_ATTACH) { DisableThreadLibraryCalls(h); init(); } return TRUE; }



// Stand-in d3d9.dll: no rendering, every call accepted, real memory behind Lock calls, every call logged (OBLIVION_D3D_LOG).
// Env: OBLIVION_D3D_LOG=<file>  OBLIVION_D3D_LOG_LEVEL=1 (skip IUnknown calls) | 2 (default, everything)
//      OBLIVION_FRAME_MS=<n> sleep n ms in Present (default 0)   OBLIVION_STANDIN_EXIT_FRAME=<n> ExitProcess after n Presents
//      OBLIVION_D3D_FPU_PRESERVE=1 leave the game thread's x87 control word alone at CreateDevice/Reset (H-141 A/B; default: set it like real D3D9)
#include <stdarg.h>
#include "common.h"
#pragma comment(linker, "/EXPORT:Direct3DCreate9=_Direct3DCreate9@4")
#pragma comment(linker, "/EXPORT:StandinFrameCounter=_StandinFrameCounter@0")
#pragma comment(linker, "/EXPORT:D3DPERF_BeginEvent=_D3DPERF_BeginEvent@8")
#pragma comment(linker, "/EXPORT:D3DPERF_EndEvent=_D3DPERF_EndEvent@0")
#pragma comment(linker, "/EXPORT:D3DPERF_SetMarker=_D3DPERF_SetMarker@8")
#pragma comment(linker, "/EXPORT:D3DPERF_SetRegion=_D3DPERF_SetRegion@8")
#pragma comment(linker, "/EXPORT:D3DPERF_QueryRepeatFrame=_D3DPERF_QueryRepeatFrame@0")
#pragma comment(linker, "/EXPORT:D3DPERF_SetOptions=_D3DPERF_SetOptions@4")
#pragma comment(linker, "/EXPORT:D3DPERF_GetStatus=_D3DPERF_GetStatus@0")

#define S_OK_ 0
#define E_INVALIDCALL 0x8876086Cu
#define E_NOTAVAILABLE 0x8876086Au
enum Kind { K_D3D, K_DEV, K_SC, K_TEX, K_CUBE, K_VOL, K_SURF, K_VB, K_IB, K_VDECL, K_VS, K_PS, K_QUERY, K_SB, K_COUNT };
static const char *kname[] = { "D3D9", "Device", "SwapChain", "Texture", "CubeTexture", "VolumeTexture", "Surface", "VertexBuffer", "IndexBuffer", "VertexDecl", "VertexShader", "PixelShader", "Query", "StateBlock" };
#define MAGIC 0x394F424Fu

struct Level { int w, h, d; unsigned pitch, slice, size; unsigned char *mem; int locked; };
struct Obj {
    void **vtbl; unsigned magic; int refs; int kind; int id;
    Obj *container;                       // surface -> its texture (refcount forwarded)
    unsigned fmt, usage, pool, ms, mslq, type;
    int nlev, nface; Level *lv; Level one;  // textures: lv[face*nlev+level]; surface: lv points at texture level or at 'one'
    Obj **surfs;
    unsigned size, fvf; unsigned char *data; unsigned lockOff, lockSize;
    unsigned char *blob; unsigned bloblen;
    void *real;                           // render mode: the real Direct3D object behind this wrapper
};

static int g_ptrmask = 1; static unsigned g_ptrMasked = 0, g_ptrLast = 0, g_ptrNlog = 0;
static int g_capsN = 0; static unsigned g_capsMiss = 0, g_capsHit = 0;      // headless parity caps table (see call_d3d)
static Log g_log; static HANDLE g_heap; static unsigned g_frame = 0; static int g_id = 0; static HANDLE g_fh = INVALID_HANDLE_VALUE; static unsigned long long g_fhash = 1469598103934665603ULL; static unsigned g_fcnt = 0; static DWORD g_thr[64]; static int g_nthr = 0; static int g_sync = 0; static unsigned g_ddVB = 0, g_ddVBoff = 0, g_ddVBstr = 0, g_ddIB = 0; static int g_ddTexHash = 0; static unsigned g_logFrom = 0; static int g_level = 2; static int g_frameMs = 0; static unsigned g_exitFrame = 0;
static void **g_vt[K_COUNT]; static MDesc *g_tab[K_COUNT]; static int g_tabn[K_COUNT];
static char g_extra[512]; static int g_extralen;
static Obj *g_d3d, *g_dev, *g_sc, *g_back[4], *g_depth; static int g_nback = 1;
static unsigned g_pp[14]; static HWND g_hwnd; static unsigned g_behavior;
static unsigned g_rs[256], g_tss[8][33], g_samp[20][14], g_vsB[1]; static Obj *g_tex[20], *g_rt, *g_ds, *g_ib, *g_vdecl, *g_vs, *g_ps, *g_stream[16]; static unsigned g_streamOff[16], g_streamStride[16], g_fvf;
static unsigned g_vp[6] = { 0, 0, 640, 480, 0, 0x3F800000 }; static float g_xf[512][16]; static unsigned g_scissor[4];
static float g_vsc[256][4], g_psc[224][4];

extern "C" __declspec(dllexport) unsigned __stdcall StandinFrameCounter(void) { return g_frame; }
extern "C" int __stdcall D3DPERF_BeginEvent(unsigned, const wchar_t *) { return -1; }
extern "C" int __stdcall D3DPERF_EndEvent(void) { return -1; }
extern "C" void __stdcall D3DPERF_SetMarker(unsigned, const wchar_t *) {}
extern "C" void __stdcall D3DPERF_SetRegion(unsigned, const wchar_t *) {}
extern "C" int __stdcall D3DPERF_QueryRepeatFrame(void) { return 0; }
extern "C" void __stdcall D3DPERF_SetOptions(unsigned) {}
extern "C" unsigned __stdcall D3DPERF_GetStatus(void) { return 0; }

// ---------------- method tables ----------------
#define IU {"QueryInterface",2,"v o"},{"AddRef",0,""},{"Release",0,""}
#define RES {"GetDevice",1,"o"},{"SetPrivateData",4,"v v v v"},{"GetPrivateData",3,"v o o"},{"FreePrivateData",1,"v"},{"SetPriority",1,"v"},{"GetPriority",0,""},{"PreLoad",0,""},{"GetType",0,""}
#define BTEX {"SetLOD",1,"v"},{"GetLOD",0,""},{"GetLevelCount",0,""},{"SetAutoGenFilterType",1,"v"},{"GetAutoGenFilterType",0,""},{"GenerateMipSubLevels",0,""}
static MDesc t_d3d[] = { IU, {"RegisterSoftwareDevice",1,"v"},{"GetAdapterCount",0,""},{"GetAdapterIdentifier",3,"v v o"},{"GetAdapterModeCount",2,"v v"},{"EnumAdapterModes",4,"v v v o"},{"GetAdapterDisplayMode",2,"v o"},
    {"CheckDeviceType",5,"v v v v v"},{"CheckDeviceFormat",6,"v v v v v v"},{"CheckDeviceMultiSampleType",6,"v v v v v o"},{"CheckDepthStencilMatch",5,"v v v v v"},{"CheckDeviceFormatConversion",4,"v v v v"},
    {"GetDeviceCaps",3,"v v o"},{"GetAdapterMonitor",1,"v"},{"CreateDevice",6,"v v h v P o"} };
static MDesc t_dev[] = { IU,
 {"TestCooperativeLevel",0,""},{"GetAvailableTextureMem",0,""},{"EvictManagedResources",0,""},{"GetDirect3D",1,"o"},{"GetDeviceCaps",1,"o"},{"GetDisplayMode",2,"v o"},{"GetCreationParameters",1,"o"},
 {"SetCursorProperties",3,"v v r"},{"SetCursorPosition",3,"v v v"},{"ShowCursor",1,"v"},{"CreateAdditionalSwapChain",2,"P o"},{"GetSwapChain",2,"v o"},{"GetNumberOfSwapChains",0,""},{"Reset",1,"P"},
 {"Present",4,"m16 m16 h v"},{"GetBackBuffer",4,"v v v o"},{"GetRasterStatus",2,"v o"},{"SetDialogBoxMode",1,"v"},{"SetGammaRamp",3,"v v m1536"},{"GetGammaRamp",2,"v o"},
 {"CreateTexture",8,"v v v v v v o v"},{"CreateVolumeTexture",9,"v v v v v v v o v"},{"CreateCubeTexture",7,"v v v v v o v"},{"CreateVertexBuffer",6,"v v v v o v"},{"CreateIndexBuffer",6,"v v v v o v"},
 {"CreateRenderTarget",8,"v v v v v v o v"},{"CreateDepthStencilSurface",8,"v v v v v v o v"},{"UpdateSurface",4,"r m16 r m8"},{"UpdateTexture",2,"r r"},{"GetRenderTargetData",2,"r r"},{"GetFrontBufferData",2,"v r"},
 {"StretchRect",5,"r m16 r m16 v"},{"ColorFill",3,"r m16 v"},{"CreateOffscreenPlainSurface",6,"v v v v o v"},{"SetRenderTarget",2,"v r"},{"GetRenderTarget",2,"v o"},{"SetDepthStencilSurface",1,"r"},{"GetDepthStencilSurface",1,"o"},
 {"BeginScene",0,""},{"EndScene",0,""},{"Clear",6,"v n16@0 v v v v"},{"SetTransform",2,"v m64"},{"GetTransform",2,"v o"},{"MultiplyTransform",2,"v m64"},{"SetViewport",1,"m24"},{"GetViewport",1,"o"},
 {"SetMaterial",1,"m68"},{"GetMaterial",1,"o"},{"SetLight",2,"v m104"},{"GetLight",2,"v o"},{"LightEnable",2,"v v"},{"GetLightEnable",2,"v o"},{"SetClipPlane",2,"v m16"},{"GetClipPlane",2,"v o"},
 {"SetRenderState",2,"v v"},{"GetRenderState",2,"v o"},{"CreateStateBlock",2,"v o"},{"BeginStateBlock",0,""},{"EndStateBlock",1,"o"},{"SetClipStatus",1,"m8"},{"GetClipStatus",1,"o"},
 {"GetTexture",2,"v o"},{"SetTexture",2,"v r"},{"GetTextureStageState",3,"v v o"},{"SetTextureStageState",3,"v v v"},{"GetSamplerState",3,"v v o"},{"SetSamplerState",3,"v v v"},{"ValidateDevice",1,"o"},
 {"SetPaletteEntries",2,"v m1024"},{"GetPaletteEntries",2,"v o"},{"SetCurrentTexturePalette",1,"v"},{"GetCurrentTexturePalette",1,"o"},{"SetScissorRect",1,"m16"},{"GetScissorRect",1,"o"},
 {"SetSoftwareVertexProcessing",1,"v"},{"GetSoftwareVertexProcessing",0,""},{"SetNPatchMode",1,"v"},{"GetNPatchMode",0,""},
 {"DrawPrimitive",3,"v v v"},{"DrawIndexedPrimitive",6,"v v v v v v"},{"DrawPrimitiveUP",4,"v v U v"},{"DrawIndexedPrimitiveUP",8,"v v v v I v U v"},{"ProcessVertices",6,"v v v r r v"},
 {"CreateVertexDeclaration",2,"D o"},{"SetVertexDeclaration",1,"r"},{"GetVertexDeclaration",1,"o"},{"SetFVF",1,"v"},{"GetFVF",1,"o"},
 {"CreateVertexShader",2,"S o"},{"SetVertexShader",1,"r"},{"GetVertexShader",1,"o"},{"SetVertexShaderConstantF",3,"v n16@2 v"},{"GetVertexShaderConstantF",3,"v o v"},{"SetVertexShaderConstantI",3,"v n16@2 v"},{"GetVertexShaderConstantI",3,"v o v"},
 {"SetVertexShaderConstantB",3,"v n4@2 v"},{"GetVertexShaderConstantB",3,"v o v"},{"SetStreamSource",4,"v r v v"},{"GetStreamSource",4,"v o o o"},{"SetStreamSourceFreq",2,"v v"},{"GetStreamSourceFreq",2,"v o"},
 {"SetIndices",1,"r"},{"GetIndices",1,"o"},{"CreatePixelShader",2,"S o"},{"SetPixelShader",1,"r"},{"GetPixelShader",1,"o"},{"SetPixelShaderConstantF",3,"v n16@2 v"},{"GetPixelShaderConstantF",3,"v o v"},
 {"SetPixelShaderConstantI",3,"v n16@2 v"},{"GetPixelShaderConstantI",3,"v o v"},{"SetPixelShaderConstantB",3,"v n4@2 v"},{"GetPixelShaderConstantB",3,"v o v"},{"DrawRectPatch",3,"v m16 v"},{"DrawTriPatch",3,"v m16 v"},{"DeletePatch",1,"v"},{"CreateQuery",2,"v o"} };
static MDesc t_sc[] = { IU, {"Present",5,"m16 m16 h v v"},{"GetFrontBufferData",1,"r"},{"GetBackBuffer",3,"v v o"},{"GetRasterStatus",1,"o"},{"GetDisplayMode",1,"o"},{"GetDevice",1,"o"},{"GetPresentParameters",1,"o"} };
static MDesc t_tex[] = { IU, RES, BTEX, {"GetLevelDesc",2,"v o"},{"GetSurfaceLevel",2,"v o"},{"LockRect",4,"v o m16 v"},{"UnlockRect",1,"v"},{"AddDirtyRect",1,"m16"} };
static MDesc t_cube[] = { IU, RES, BTEX, {"GetLevelDesc",2,"v o"},{"GetCubeMapSurface",3,"v v o"},{"LockRect",5,"v v o m16 v"},{"UnlockRect",2,"v v"},{"AddDirtyRect",2,"v m16"} };
static MDesc t_vol[] = { IU, RES, BTEX, {"GetLevelDesc",2,"v o"},{"GetVolumeLevel",2,"v o"},{"LockBox",4,"v o m24 v"},{"UnlockBox",1,"v"},{"AddDirtyBox",1,"m24"} };
static MDesc t_surf[] = { IU, RES, {"GetContainer",2,"v o"},{"GetDesc",1,"o"},{"LockRect",3,"o m16 v"},{"UnlockRect",0,""},{"GetDC",1,"o"},{"ReleaseDC",1,"v"} };
static MDesc t_buf[] = { IU, RES, {"Lock",4,"v v o v"},{"Unlock",0,""},{"GetDesc",1,"o"} };
static MDesc t_blob[] = { IU, {"GetDevice",1,"o"},{"GetFunction",2,"o o"} };
static MDesc t_query[] = { IU, {"GetDevice",1,"o"},{"GetType",0,""},{"GetDataSize",0,""},{"Issue",1,"v"},{"GetData",3,"o v v"} };
static MDesc t_sb[] = { IU, {"GetDevice",1,"o"},{"Capture",0,""},{"Apply",0,""} };

// ---------------- helpers ----------------
static int thread_ord() { DWORD tid = GetCurrentThreadId(); int i = 0; for (; i < g_nthr; i++) if (g_thr[i] == tid) return i; if (g_nthr < 64) g_thr[g_nthr++] = tid; return i; }
static int g_idt[64];     // object ids are per thread (ordinal*1000000 + n): another thread creating resources in between cannot change the ids this thread sees
static Obj *newobj(int kind) { Obj *o = (Obj *)HeapAlloc(g_heap, HEAP_ZERO_MEMORY, sizeof(Obj)); o->vtbl = g_vt[kind]; o->magic = MAGIC; o->refs = 1; o->kind = kind; int t = thread_ord(); o->id = t * 1000000 + ++g_idt[t & 63]; return o; }
static bool isobj(unsigned p) { return p >= 0x10000 && readable((void *)p, 24) && ((Obj *)p)->magic == MAGIC; }
static void extra(const char *f, ...) { va_list ap; va_start(ap, f); int n = _vsnprintf(g_extra + g_extralen, sizeof g_extra - g_extralen - 1, f, ap); va_end(ap); if (n > 0) g_extralen += n; }
static unsigned put_obj(unsigned pp, Obj *o) { if (pp) *(Obj **)pp = o; extra(" ->#%d", o ? o->id : 0); return S_OK_; }
static unsigned blocksize(unsigned f) { switch (f) { case 0x31545844: return 8; case 0x32545844: case 0x33545844: case 0x34545844: case 0x35545844: return 16; } return 0; }
static unsigned bits(unsigned f) {
    switch (f) {
    case 20: return 24; case 21: case 22: case 35: case 34: case 31: case 32: case 33: case 63: case 64: case 71: case 75: case 77: case 79: case 102: case 112: case 114: case 0x59565955: return 32;
    case 23: case 24: case 25: case 26: case 27: case 51: case 60: case 70: case 73: case 80: case 81: case 101: case 111: case 0x59565955 + 1: return 16;
    case 28: case 29: case 30: case 50: return 8; case 36: case 113: case 115: return 64; case 116: return 128;
    case 0x32595559: case 0x59565955 + 2: return 16; }
    return 32;
}
static void layout(unsigned f, int w, int h, unsigned *pitch, unsigned *rows) {
    unsigned bs = blocksize(f);
    if (bs) { unsigned bw = (w + 3) / 4; if (!bw) bw = 1; unsigned bh = (h + 3) / 4; if (!bh) bh = 1; *pitch = bw * bs; *rows = bh; }
    else { *pitch = (unsigned)w * bits(f) / 8; *rows = (unsigned)h; }
}
static void setlevel(Level *l, unsigned f, int w, int h, int d) { l->w = w; l->h = h; l->d = d; unsigned rows; layout(f, w, h, &l->pitch, &rows); l->slice = l->pitch * rows; l->size = l->slice * d; l->mem = 0; l->locked = 0; }
static unsigned char *lvmem(Level *l) { if (!l->mem) l->mem = (unsigned char *)HeapAlloc(g_heap, HEAP_ZERO_MEMORY, l->size ? l->size : 4); return l->mem; }
static int miplevels(int levels, int w, int h, int d) { if (levels) return levels; int n = 1; while (w > 1 || h > 1 || d > 1) { w = w > 1 ? w / 2 : 1; h = h > 1 ? h / 2 : 1; d = d > 1 ? d / 2 : 1; n++; } return n; }
static Obj *mkcontainer(int kind, int w, int h, int d, int levels, unsigned usage, unsigned fmt, unsigned pool, int faces) {
    Obj *o = newobj(kind); o->fmt = fmt; o->usage = usage; o->pool = pool; o->nface = faces; o->nlev = miplevels(levels, w, h, d); o->type = kind == K_TEX ? 3 : kind == K_CUBE ? 5 : 4;
    o->lv = (Level *)HeapAlloc(g_heap, HEAP_ZERO_MEMORY, sizeof(Level) * faces * o->nlev); o->surfs = (Obj **)HeapAlloc(g_heap, HEAP_ZERO_MEMORY, sizeof(Obj *) * faces * o->nlev);
    for (int f = 0; f < faces; f++) { int cw = w, ch = h, cd = d; for (int l = 0; l < o->nlev; l++) { setlevel(&o->lv[f * o->nlev + l], fmt, cw, ch, cd); cw = cw > 1 ? cw / 2 : 1; ch = ch > 1 ? ch / 2 : 1; cd = cd > 1 ? cd / 2 : 1; } }
    return o;
}
static Obj *mksurface(int w, int h, unsigned fmt, unsigned usage, unsigned pool, unsigned ms, unsigned msq) {
    Obj *o = newobj(K_SURF); o->fmt = fmt; o->usage = usage; o->pool = pool; o->ms = ms; o->mslq = msq; o->type = 1; setlevel(&o->one, fmt, w, h, 1); o->lv = &o->one; return o;
}
static Obj *mkbuf(int kind, unsigned size, unsigned usage, unsigned fmtOrFvf, unsigned pool) {
    Obj *o = newobj(kind); o->size = size; o->usage = usage; o->pool = pool; o->type = kind == K_VB ? 6 : 7; if (kind == K_VB) o->fvf = fmtOrFvf; else o->fmt = fmtOrFvf;
    o->data = (unsigned char *)HeapAlloc(g_heap, HEAP_ZERO_MEMORY, size ? size : 4); return o;
}
static Obj *level_surface(Obj *t, int idx) {
    if (!t->surfs[idx]) { Level *l = &t->lv[idx]; Obj *s = newobj(K_SURF); s->fmt = t->fmt; s->usage = t->usage; s->pool = t->pool; s->type = 1; s->lv = l; s->container = t; t->surfs[idx] = s; }
    t->surfs[idx]->refs = 0;   // refcounts of child surfaces live in the container
    return t->surfs[idx];
}
static int xrefs(Obj *o) { return o->container ? o->container->refs : o->refs; }
static void destroy(Obj *o) {
    if (o->data) { HeapFree(g_heap, 0, o->data); o->data = 0; }
    if (o->lv && o->lv != &o->one) { for (int i = 0; i < o->nface * o->nlev; i++) if (o->lv[i].mem) { HeapFree(g_heap, 0, o->lv[i].mem); o->lv[i].mem = 0; } }
    if (o->lv == &o->one && o->one.mem) { HeapFree(g_heap, 0, o->one.mem); o->one.mem = 0; }
}
static void shader_blob(Obj *o, const unsigned *fn) {
    if (!fn) return; unsigned n = 0; unsigned ver = fn[0];
    unsigned major = (ver >> 8) & 0xFF; n = 1;
    for (; n < 65536; ) {
        unsigned t = fn[n];
        if (t == 0x0000FFFF) { n++; break; }
        if ((t & 0xFFFF) == 0xFFFE) { n += 1 + ((t >> 16) & 0x7FFF); continue; }
        if (major >= 2) n += 1 + ((t >> 24) & 0xF); else n++;   // SM1: operands counted by scanning to END below
        if (major < 2) { while (n < 65536 && fn[n] != 0x0000FFFF && (fn[n] & 0x80000000u)) n++; }
    }
    o->bloblen = n * 4; o->blob = (unsigned char *)HeapAlloc(g_heap, 0, o->bloblen); memcpy(o->blob, fn, o->bloblen);
}
// Headless parity: OBLIVION_D3D_CAPSDUMP=<file> (render mode) writes the REAL D3DCAPS9 (304 bytes) the software device returns for GetDeviceCaps; OBLIVION_D3D_CAPSBLOB=<file> (headless) answers GetDeviceCaps with exactly those bytes.
static unsigned g_capsBlob[76]; static int g_capsBlobOk = 0;
static void caps_blob_load(const char *path) { HANDLE f = CreateFileA(path, GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE, 0, OPEN_EXISTING, 0, 0); if (f == INVALID_HANDLE_VALUE) return; DWORD r = 0; ReadFile(f, g_capsBlob, 304, &r, 0); CloseHandle(f); g_capsBlobOk = (r == 304); }
static void caps_dump(const unsigned *c) { char p[MAX_PATH]; if (!GetEnvironmentVariableA("OBLIVION_D3D_CAPSDUMP", p, MAX_PATH)) return; HANDLE f = CreateFileA(p, GENERIC_WRITE, FILE_SHARE_READ, 0, CREATE_ALWAYS, 0, 0); if (f == INVALID_HANDLE_VALUE) return; DWORD w; WriteFile(f, c, 304, &w, 0); CloseHandle(f); }
static void fill_caps(unsigned *c) {
    if (g_capsBlobOk) { memcpy(c, g_capsBlob, 304); return; }
    memset(c, 0, 304);
    c[0] = 1; c[1] = 0; c[2] = 0x20000; c[3] = 0x70020000u | 0; c[4] = 0x3A0; c[5] = 0x8000000Fu; c[6] = 0x1;
    c[7] = 0x20 | 0x80 | 0x200 | 0x400 | 0x800 | 0x1000 | 0x2000 | 0x8000 | 0x10000 | 0x80000 | 0x100000;
    c[8] = 0x2 | 0x10 | 0x20 | 0x40 | 0x80 | 0x200 | 0x400 | 0x800 | 0x4000 | 0x8000 | 0x10000 | 0x20000 | 0x40000 | 0x80000 | 0x100000;
    c[9] = 0x20000 | 0x1 | 0x4000000 | 0x10000 | 0x100 | 0x80 | 0x2000 | 0x8000 | 0x1000000 | 0x2000000 | 0x200000 | 0x10;
    c[10] = 0xFF; c[11] = 0x3FFF; c[12] = 0x3FFF; c[13] = 0xFF; c[14] = 0x84208;
    c[15] = 1 | 4 | 0x40 | 0x80 | 0x400 | 0x800 | 0x2000 | 0x4000 | 0x8000 | 0x10000 | 0x100;
    c[16] = 0x03030700; c[17] = 0x03030700; c[18] = 0x03030700; c[19] = 0x3F; c[20] = 0x3F; c[21] = 0x1F;
    c[22] = 4096; c[23] = 4096; c[24] = 2048; c[25] = 8192; c[26] = 4096; c[27] = 16;
    float f; f = 1e10f; c[28] = *(unsigned *)&f; f = -8192.f; c[29] = *(unsigned *)&f; c[30] = *(unsigned *)&f; f = 8192.f; c[31] = *(unsigned *)&f; c[32] = *(unsigned *)&f; c[33] = 0;
    c[34] = 0x1FF; c[35] = 0x80008; c[36] = 0x03FFFFFF; c[37] = 8; c[38] = 8; c[39] = 0x17B; c[40] = 8; c[41] = 6; c[42] = 4; c[43] = 0;
    f = 8192.f; c[44] = *(unsigned *)&f; c[45] = 0xFFFFF; c[46] = 0xFFFFFF; c[47] = 16; c[48] = 255; c[49] = 0xFFFE0300u; c[50] = 256; c[51] = 0xFFFF0300u;
    f = 65504.f; c[52] = *(unsigned *)&f; c[53] = 0x51; c[54] = 0; c[55] = 0; c[56] = 0; c[57] = 1; c[58] = 0x3FF; c[59] = 4; c[60] = 0x03000300;
    c[61] = 1; c[62] = 24; c[63] = 32; c[64] = 4;                       // VS20Caps
    c[65] = 0x1F; c[66] = 24; c[67] = 32; c[68] = 4; c[69] = 512;       // PS20Caps
    c[70] = 0x03000300; c[71] = 32768; c[72] = 32768; c[73] = 32768; c[74] = 32768;
}
static const unsigned g_modes[3][2] = { { 640, 480 }, { 800, 600 }, { 1024, 768 } };

// ---------------- logging ----------------
static const char *objstr(unsigned p, char *b) { if (!p) strcpy(b, "0"); else if (isobj(p)) sprintf(b, "#%d", ((Obj *)p)->id); else sprintf(b, "ptr"); return b; }
// Heap-address masking for shader-constant arrays (owner 2026-11-17: accuracy, no false positives): the game passes a HEAP ADDRESS in a shader constant register (observed: SetPixelShaderConstantF 4 at the gameplay start, frames
// 750-755); its value differs by 0x10000 between two instances in ~6% of launches (19% with 4 pairs at once) and the raw-bit hash then differs although nothing the game does differs.  A word in [0x00400000, 0x1FFFFFFF]
// (as a float: 5e-39..1e-19, never a meaningful constant) that points into committed PRIVATE memory (heap, not the image) is hashed as a fixed token; every other word, every real float, hashes exactly as before.
// OBLIVION_D3D_CPTRMASK=0 turns it off.  The count of masked words is reported at exit (log line "cptrmask").
static int g_cptrmask = 1; static unsigned g_cptrMasked = 0;
static bool heap_ptr_word(unsigned w) {
    // VALUE ONLY, never process state (2026-11-17: a first version asked VirtualQuery whether the word was committed private memory; the same word 0x00C233CC (default-heap address, identical in both instances) was
    // committed in one process and not yet in the other at that moment, so it hashed differently: a NEW false positive at frames 642 / 750).  The noisy heap pointers observed live in 0x10000000..0x1FFFFFFF
    // (as a float 2.5e-29..1.2e-19: never a real shader constant); the stable low addresses (0x00Cxxxxx image/default heap) are left alone.
    return w >= 0x10000000u && w <= 0x1FFFFFFFu;
}
static unsigned long long fnv64_cptr(const void *p, unsigned n) {
    unsigned long long h = 1469598103934665603ULL; const unsigned char *b = (const unsigned char *)p; unsigned i = 0;
    for (; i + 4 <= n; i += 4) {
        unsigned w = *(const unsigned *)(b + i);
        if (g_cptrmask && heap_ptr_word(w)) { w = 0x7FC0FEEDu; g_cptrMasked++; }
        h = fnv64(&w, 4, h);
    }
    if (i < n) h = fnv64(b + i, n - i, h);
    return h;
}
static void hashtok_cptr(char *out, unsigned p, unsigned n) {      // like hashtok for an array of shader constants
    if (!p) { strcat(out, " 0"); return; }
    if (n > 0x1000000) n = 0x1000000;
    if (!readable((void *)p, n)) { strcat(out, " unreadable"); return; }
    char t[40]; sprintf(t, " H%u:%016I64x", n, fnv64_cptr((void *)p, n)); strcat(out, t);
    static HANDLE cdh = (HANDLE)-2; if (cdh == (HANDLE)-2) { char e[MAX_PATH]; cdh = GetEnvironmentVariableA("OBLIVION_D3D_CDUMP", e, MAX_PATH) ? CreateFileA(e, FILE_APPEND_DATA, FILE_SHARE_READ | FILE_SHARE_WRITE, 0, OPEN_ALWAYS, 0, 0) : INVALID_HANDLE_VALUE; }
    if (cdh != INVALID_HANDLE_VALUE && g_frame >= 600 && n <= 64) {      // debug side file (NOT part of the hashed log text): frame, then the raw words of every shader-constant array
        char u[256]; int m = sprintf(u, "F%u", g_frame); for (unsigned i = 0; i + 4 <= n && m < 220; i += 4) m += sprintf(u + m, " %08X", *(unsigned *)((char *)p + i)); u[m++] = 10; DWORD w; WriteFile(cdh, u, m, &w, 0);
    }
}
static void hashtok(char *out, unsigned p, unsigned n) {
    if (!p) { strcat(out, " 0"); return; }
    if (n > 0x1000000) n = 0x1000000;
    if (!readable((void *)p, n)) { strcat(out, " unreadable"); return; }
    char t[40]; sprintf(t, " H%u:%016I64x", n, fnv64((void *)p, n)); strcat(out, t);
    static int dump = -1; if (dump < 0) { char e[8]; dump = GetEnvironmentVariableA("OBLIVION_D3D_DUMP68", e, 8) ? 1 : 0; }
    if (dump && n == 68) { for (unsigned i = 0; i < 17; i++) { char u[16]; sprintf(u, " %08X", ((unsigned *)p)[i]); strcat(out, u); } }
}
static void fmt_args(char *out, MDesc *d, unsigned *a) {
    out[0] = 0; const char *s = d->sig; int i = 0; char tok[32];
    while (*s && i < d->nargs) {
        int n = 0; while (*s == ' ') s++; while (*s && *s != ' ') tok[n++] = *s++; tok[n] = 0; unsigned v = a[i + 1]; char t[48];
        switch (tok[0]) {
        case 'v': sprintf(t, " %X", v); strcat(out, t); break;
        case 'o': strcat(out, v ? " out" : " 0"); break;
        case 'h': strcat(out, v ? " hwnd" : " 0"); break;
        case 'r': strcat(out, " "); strcat(out, objstr(v, t)); break;
        case 'm': hashtok_cptr(out, v, (unsigned)atoi(tok + 1)); break;      // small D3D state structs (SetTransform m64, SetMaterial m68, SetLight m104, SetClipPlane m16, SetViewport m24): floats and tiny integers; a heap-address word in one (seen in a SetTransform matrix when the collector shifts the heap) is masked by value like the shader constants (A58)
        case 'n': { unsigned sz = (unsigned)atoi(tok + 1); const char *at = strchr(tok, '@'); unsigned cnt = at ? a[atoi(at + 1) + 1] : 0; if (cnt > 100000) cnt = 100000; if (sz == 16) hashtok_cptr(out, v, sz * cnt); else hashtok(out, v, sz * cnt); break; }
        case 'P': { unsigned *p = (unsigned *)v; if (!p || !readable(p, 56)) { strcat(out, " 0"); break; } sprintf(t, " PP"); strcat(out, t); for (int k = 0; k < 14; k++) { if (k == 7) { strcat(out, " hwnd"); continue; } sprintf(t, " %X", p[k]); strcat(out, t); } break; }
        case 'S': { const unsigned *f = (const unsigned *)v; if (!f || !readable(f, 16)) { strcat(out, " 0"); break; } Obj tmp; memset(&tmp, 0, sizeof tmp); shader_blob(&tmp, f); sprintf(t, " SH%u:%016I64x", tmp.bloblen, fnv64(tmp.blob, tmp.bloblen)); strcat(out, t); if (tmp.blob) HeapFree(g_heap, 0, tmp.blob); break; }
        case 'D': { unsigned short *e = (unsigned short *)v; if (!e || !readable(e, 8)) { strcat(out, " 0"); break; } int cnt = 0; while (cnt < 64 && e[cnt * 4] != 0x00FF) cnt++; hashtok(out, v, (unsigned)(cnt + 1) * 8); break; }
        case 'U': case 'I': strcat(out, " data"); break;   // handled below (needs several args)
        default: break;
        }
        i++;
    }
}
static unsigned vcount(unsigned type, unsigned prims) { switch (type) { case 1: return prims; case 2: return prims * 2; case 3: return prims + 1; case 4: return prims * 3; case 5: case 6: return prims + 2; } return 0; }

// ---------------- implementation ----------------
static unsigned lock_level(Obj *owner, Level *l, unsigned pLocked, unsigned pRect, bool box) {
    unsigned char *base = lvmem(l); unsigned off = 0;
    if (pRect && !box) { int *r = (int *)pRect; unsigned bs = blocksize(owner->fmt); if (bs) off = (r[1] / 4) * l->pitch + (r[0] / 4) * bs; else off = r[1] * l->pitch + r[0] * bits(owner->fmt) / 8; }
    if (pLocked) { if (box) { ((unsigned *)pLocked)[0] = l->pitch; ((unsigned *)pLocked)[1] = l->slice; ((unsigned *)pLocked)[2] = (unsigned)(base + off); } else { ((unsigned *)pLocked)[0] = l->pitch; ((unsigned *)pLocked)[1] = (unsigned)(base + off); } }
    l->locked = 1; return S_OK_;
}
// Debug side dump (OBLIVION_D3D_VBDUMP=<file>, OBLIVION_D3D_VBDUMP_SIZE=<bytes>, OBLIVION_D3D_VBDUMP_FRAMES=lo:hi): raw bytes of every vertex-buffer unlock of that size in that frame range (diagnosis of heap-address words inside vertex data,
// docs/DEFECTS.md A58 follow-up).  Not part of the hashed log text.
static HANDLE g_vbdH = (HANDLE)-2; static unsigned g_vbdSize = 0, g_vbdLo = 0, g_vbdHi = 0;
static unsigned unlock_level(Level *l) { l->locked = 0; if (l->mem) extra(" H%u:%016I64x", l->size, fnv64(l->mem, l->size)); return S_OK_; }
static void getdesc(Obj *o, Level *l, unsigned *out) { if (!out) return; out[0] = o->fmt; out[1] = 1; out[2] = o->usage; out[3] = o->pool; out[4] = o->ms; out[5] = o->mslq; out[6] = l->w; out[7] = l->h; }
static unsigned device_pp(unsigned *pp) {
    if (!pp) return E_INVALIDCALL;
    memcpy(g_pp, pp, 56); HWND w = (HWND)(pp[7] ? pp[7] : (unsigned)g_hwnd);
    if (!pp[0] || !pp[1]) { RECT r = { 0, 0, 640, 480 }; if (w) GetClientRect(w, &r); if (!pp[0]) pp[0] = r.right ? r.right : 640; if (!pp[1]) pp[1] = r.bottom ? r.bottom : 480; }
    if (!pp[2]) pp[2] = 22; if (!pp[3]) pp[3] = 1; memcpy(g_pp, pp, 56);
    g_nback = pp[3] > 3 ? 3 : pp[3];
    for (int i = 0; i < g_nback; i++) g_back[i] = mksurface(pp[0], pp[1], pp[2], 1, 0, pp[4], pp[5]);
    g_depth = pp[9] ? mksurface(pp[0], pp[1], pp[10], 2, 0, pp[4], pp[5]) : 0; g_rt = g_back[0]; g_ds = g_depth;
    g_vp[2] = pp[0]; g_vp[3] = pp[1]; return S_OK_;
}
// ---- run validation (env-gated, additive; docs/RUN_QUEUE.md "Run validation") ----------------------------------------------------------------------------------------------
// OBLIVION_STATE_LOG=<file>      every OBLIVION_STATE_EVERY (default 25) Presents, plus frames 1..3 and at exit: one line of objective game state read straight from the game's memory (no calls into the game):
//     "ST frame=<n> im=<IM ptr> mode=<IM+8 byte> im1c=<IM+0x1c> player=<ptr> ptype=<player+4 byte, 0x32 = ACHR> pid=<player+0x0C formID, 0x14> cell=<player+0x40 ptr> ctype=<cell+4 byte, 0x30 = CELL> f24..f34 = raw float bits of the dwords at player+0x24,0x28,0x2C,0x30,0x34 (measured: +0x2C/0x30/0x34 = position, +0x28 changes with mouse look; see docs) cellid=<cell+0x0C> cflags=<cell+0x24 dword>"
//   IM = [0x00B3A6E0] (InterfaceManager singleton), player = [0x00B333C4] (PlayerCharacter singleton), cell = [player+0x40] (TESObjectREFR parent cell, see 0x006ECC80 GetParentCell).
//   OBLIVION_STATE_DUMP=<spec;spec> raw dumps for address discovery: spec = ADDR[/*|/+off]...:LEN  (hex; '*' dereferences the dword at the running address, '+off' adds) -> "DU frame=<n> <spec> addr=<a> <hex bytes>"
// OBLIVION_SENTINELS=<ADDR8,ADDR8,..> + OBLIVION_SENTINEL_LOG=<file>: an INT3 is planted at each function entry (only functions that are NOT in a swap table); the first call restores the byte and logs
//     "SE <addr8> frame=<n> tid=<os tid> tick=<ms>"; at exit "SX <addr8> fired|never" for each.  Self-removing: after the first hit the function runs unmodified.
static HANDLE g_stH = INVALID_HANDLE_VALUE; static unsigned g_stEvery = 25; static char g_stDump[512];
static HANDLE g_seH = INVALID_HANDLE_VALUE; static struct SentEnt { unsigned addr; unsigned char orig; volatile LONG fired; } g_sent[32]; static int g_nsent = 0;
static void st_put(HANDLE h, const char *s, int n) { DWORD w; if (h != INVALID_HANDLE_VALUE) WriteFile(h, s, n, &w, 0); }
static unsigned st_rd(unsigned a, int n, bool *ok) { unsigned v = 0; __try { if (n == 1) v = *(volatile unsigned char *)a; else v = *(volatile unsigned *)a; } __except (EXCEPTION_EXECUTE_HANDLER) { if (ok) *ok = false; } return v; }
static void st_tick(bool force) {
    if (g_stH == INVALID_HANDLE_VALUE) return;
    if (!force && g_frame > 3 && (g_frame % g_stEvery)) return;
    bool ok = true; unsigned im = st_rd(0xB3A6E0, 4, &ok), mode = 0, im1c = 0, pl = st_rd(0xB333C4, 4, &ok), cell = 0, cid = 0, cfl = 0, pty = 0, pid = 0, cty = 0, fl[5] = { 0, 0, 0, 0, 0 };
    if (im > 0x10000) { mode = st_rd(im + 8, 1, &ok); im1c = st_rd(im + 0x1c, 4, &ok); }
    if (pl > 0x10000) { cell = st_rd(pl + 0x40, 4, &ok); pty = st_rd(pl + 4, 1, &ok); pid = st_rd(pl + 0xC, 4, &ok); for (int i = 0; i < 5; i++) fl[i] = st_rd(pl + 0x24 + 4 * i, 4, &ok); }
    if (cell > 0x10000) { cid = st_rd(cell + 0xC, 4, &ok); cty = st_rd(cell + 4, 1, &ok); cfl = st_rd(cell + 0x24, 4, &ok); }
    char l[300]; int n = wsprintfA(l, "ST frame=%u im=%X mode=%u im1c=%X player=%X ptype=%u pid=%08X cell=%X ctype=%u cellid=%08X cflags=%X f24=%X f28=%X f2c=%X f30=%X f34=%X%s\n", g_frame, im, mode, im1c, pl, pty, pid, cell, cty, cid, cfl, fl[0], fl[1], fl[2], fl[3], fl[4], ok ? "" : " readfail=1"); st_put(g_stH, l, n);
    if (g_stDump[0] && (force || g_frame <= 3 || !(g_frame % g_stEvery))) {
        char *q = g_stDump;
        while (*q) {
            char *spec = q; while (*q && *q != ';') q++; char save = *q; *q = 0; char tmp[128]; lstrcpynA(tmp, spec, 128);
            char *colon = strchr(tmp, ':'); unsigned len = 64; if (colon) { *colon = 0; len = (unsigned)strtoul(colon + 1, 0, 16); if (len > 0x400) len = 0x400; }
            unsigned addr = 0; bool dok = true; char *t = tmp; addr = (unsigned)strtoul(t, &t, 16);
            while (*t == '/') { t++; if (*t == '*') { t++; addr = st_rd(addr, 4, &dok); if (addr < 0x10000) dok = false; } else if (*t == '+') { t++; addr += (unsigned)strtoul(t, &t, 16); } else break; }
            char out[2600]; int m = wsprintfA(out, "DU frame=%u %s addr=%X ", g_frame, spec, addr);
            if (dok) for (unsigned i = 0; i < len; i++) { bool b2 = true; unsigned v = st_rd(addr + i, 1, &b2); if (!b2) { m += wsprintfA(out + m, "??"); break; } m += wsprintfA(out + m, "%02X", v); } else m += wsprintfA(out + m, "unreadable");
            out[m++] = '\n'; st_put(g_stH, out, m);
            *q = save; if (*q == ';') q++;
        }
    }
}
static LONG CALLBACK sent_veh(EXCEPTION_POINTERS *ep) {
    if (ep->ExceptionRecord->ExceptionCode != EXCEPTION_BREAKPOINT) return EXCEPTION_CONTINUE_SEARCH;
    unsigned a = (unsigned)ep->ExceptionRecord->ExceptionAddress;
    for (int i = 0; i < g_nsent; i++) if (g_sent[i].addr == a) {
        if (InterlockedExchange(&g_sent[i].fired, 1) == 0) {
            *(volatile unsigned char *)a = g_sent[i].orig; FlushInstructionCache(GetCurrentProcess(), (void *)a, 1);
            char l[120]; int n = wsprintfA(l, "SE %08X frame=%u tid=%u tick=%u\n", a, g_frame, GetCurrentThreadId(), GetTickCount()); st_put(g_seH, l, n);
        }
        ep->ContextRecord->Eip = a; return EXCEPTION_CONTINUE_EXECUTION;
    }
    return EXCEPTION_CONTINUE_SEARCH;
}
static void st_init() {
    char p[MAX_PATH], e[32];
    if (GetEnvironmentVariableA("OBLIVION_STATE_LOG", p, MAX_PATH) && p[0]) {
        g_stH = CreateFileA(p, GENERIC_WRITE, FILE_SHARE_READ, 0, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, 0);
        if (GetEnvironmentVariableA("OBLIVION_STATE_EVERY", e, 32) && atoi(e) > 0) g_stEvery = (unsigned)atoi(e);
        GetEnvironmentVariableA("OBLIVION_STATE_DUMP", g_stDump, sizeof g_stDump);
        char l[100]; int n = wsprintfA(l, "# state log v1 every=%u\n", g_stEvery); st_put(g_stH, l, n);
    }
    static char sl[512];
    if (GetEnvironmentVariableA("OBLIVION_SENTINELS", sl, sizeof sl) && sl[0] && GetEnvironmentVariableA("OBLIVION_SENTINEL_LOG", p, MAX_PATH) && p[0]) {
        g_seH = CreateFileA(p, GENERIC_WRITE, FILE_SHARE_READ, 0, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, 0);
        { typedef PVOID (WINAPI *AVEH)(ULONG, PVOID); AVEH f = (AVEH)GetProcAddress(GetModuleHandleA("kernel32.dll"), "AddVectoredExceptionHandler"); if (f) f(1, (PVOID)sent_veh); }
        for (char *q = sl; *q && g_nsent < 32;) {
            while (*q == ',' || *q == ' ') q++; if (!*q) break;
            unsigned a = (unsigned)strtoul(q, &q, 16); DWORD old; unsigned char *pa = (unsigned char *)a;
            char l[160]; int n;
            if (a < 0x401000u || a > 0x00B00000u || !readable(pa, 1)) { n = wsprintfA(l, "SI %08X unreadable\n", a); st_put(g_seH, l, n); continue; }
            if (!VirtualProtect(pa, 1, PAGE_EXECUTE_READWRITE, &old)) { n = wsprintfA(l, "SI %08X virtualprotect-failed\n", a); st_put(g_seH, l, n); continue; }
            g_sent[g_nsent].addr = a; g_sent[g_nsent].orig = *pa; g_sent[g_nsent].fired = 0;
            if (*pa == 0xE9 || *pa == 0xCC) { n = wsprintfA(l, "SI %08X already-patched first byte=%02X (swapped or foreign hook): not planted\n", a, *pa); st_put(g_seH, l, n); VirtualProtect(pa, 1, old, &old); continue; }
            *pa = 0xCC; FlushInstructionCache(GetCurrentProcess(), pa, 1); /* page stays RWX: the handler restores the byte */
            n = wsprintfA(l, "SI %08X planted orig=%02X\n", a, g_sent[g_nsent].orig); st_put(g_seH, l, n); g_nsent++;
        }
    }
}
static void st_exit() {
    static LONG once; if (InterlockedExchange(&once, 1)) return;
    st_tick(true);
    for (int i = 0; i < g_nsent; i++) { char l[80]; int n = wsprintfA(l, "SX %08X %s\n", g_sent[i].addr, g_sent[i].fired ? "fired" : "never"); st_put(g_seH, l, n); }
    char l[60]; int n = wsprintfA(l, "END frame=%u\n", g_frame); st_put(g_stH, l, n);
}
static void dump_counts();
// ===================== lockstep pair (docs/LOCKSTEP.md) =====================
// OBLIVION_LOCKSTEP=<pairid>:<A|B>   two instances (original + swapped, or any two) rendezvous at the end of every Present (after the per-frame hash record, outside the D3D critical section),
//   publish (frame, call count, FNV-64 of the frame's call text) into a named shared section and compare.  Needs OBLIVION_D3D_FRAMEHASH.  Never changes what the game sees (fixed clock): only wall time.
// OBLIVION_LOCKSTEP_LOG=<file>  events (start, DIVERGE, partner exit/timeout, end)      OBLIVION_LOCKSTEP_DIR=<dir>  dumps of the diverging frame's call lines (ls_<role>_f<N>.txt) + tail of the frame before (ls_<role>_f<N>_prev.txt)
// OBLIVION_LOCKSTEP_TIMEOUT_S=<n> (180) per-frame wait; after a timeout / partner exit / partner crash the survivor continues UNSYNCHRONISED (logged)   OBLIVION_LOCKSTEP_STOP_ON_DIVERGE=1 both exit cleanly at the first divergence
// OBLIVION_LOCKSTEP_DUMP_MAX=<n> (3) number of diverging frames dumped.   The launcher (tools/run/lockstep.py) maps the same section to read progress and to flag a crashed partner as exited.
struct LsRole { volatile LONG frame; volatile LONG exited; volatile LONG pid; volatile LONG pad; unsigned long long hash[64]; unsigned cnt[64]; };
struct LsShared { volatile LONG magic; volatile LONG firstDiv; LsRole r[2]; };
#define LS_BUF (24u << 20)
static LsShared *g_ls; static int g_lsRole = -1, g_lsSyncOn = 0, g_lsStopDiv = 0; static HANDLE g_lsEv[2], g_lsPartnerH, g_lsLog = INVALID_HANDLE_VALUE; static unsigned g_lsTimeoutMs = 180000, g_lsDumpMax = 3, g_lsDumped = 0, g_lsDivN = 0, g_lsSyncedN = 0, g_lsUnsyncFrame = 0, g_lsFirstDivFrame = 0;
static char g_lsDir[MAX_PATH], g_lsRoleCh = '?'; static char *g_lsBuf[3]; static unsigned g_lsLen[3], g_lsCur = 0; static bool g_lsTrunc[3]; static unsigned g_lsFrameOf[3];
static void ls_log(const char *fmt, ...) {
    if (g_lsLog == INVALID_HANDLE_VALUE) return; char b[600]; va_list ap; va_start(ap, fmt); int n = _vsnprintf(b, 560, fmt, ap); va_end(ap); if (n < 0) n = 560;
    char l[700]; int m = sprintf(l, "%u LS%c ", GetTickCount(), g_lsRoleCh); memcpy(l + m, b, n); m += n; l[m++] = '\n'; DWORD w; WriteFile(g_lsLog, l, m, &w, 0);
}
static void ls_init() {
    char v[256]; if (!GetEnvironmentVariableA("OBLIVION_LOCKSTEP", v, 256) || !v[0]) return;
    char *c = strrchr(v, ':'); if (!c || (c[1] != 'A' && c[1] != 'B')) return; *c = 0; int role = c[1] == 'B'; g_lsRoleCh = c[1];
    { char p[MAX_PATH]; if (GetEnvironmentVariableA("OBLIVION_LOCKSTEP_LOG", p, MAX_PATH) && p[0]) g_lsLog = CreateFileA(p, FILE_APPEND_DATA, FILE_SHARE_READ | FILE_SHARE_WRITE, 0, OPEN_ALWAYS, 0, 0); }
    if (g_fh == INVALID_HANDLE_VALUE) { ls_log("disabled: no OBLIVION_D3D_FRAMEHASH"); return; }
    char nm[300]; sprintf(nm, "Local\\obls_%s", v); HANDLE m = CreateFileMappingA(INVALID_HANDLE_VALUE, 0, PAGE_READWRITE, 0, 4096, nm);
    if (!m) { ls_log("disabled: CreateFileMapping %u", GetLastError()); return; }
    g_ls = (LsShared *)MapViewOfFile(m, FILE_MAP_ALL_ACCESS, 0, 0, 4096); if (!g_ls) { ls_log("disabled: MapViewOfFile %u", GetLastError()); return; }
    for (int i = 0; i < 2; i++) { sprintf(nm, "Local\\obls_%s_ev%c", v, i ? 'B' : 'A'); g_lsEv[i] = CreateEventA(0, FALSE, FALSE, nm); }
    char e[32]; if (GetEnvironmentVariableA("OBLIVION_LOCKSTEP_TIMEOUT_S", e, 32) && atoi(e) > 0) g_lsTimeoutMs = (unsigned)atoi(e) * 1000;
    if (GetEnvironmentVariableA("OBLIVION_LOCKSTEP_STOP_ON_DIVERGE", e, 32)) g_lsStopDiv = atoi(e) != 0;
    if (GetEnvironmentVariableA("OBLIVION_LOCKSTEP_DUMP_MAX", e, 32)) g_lsDumpMax = (unsigned)atoi(e);
    GetEnvironmentVariableA("OBLIVION_LOCKSTEP_DIR", g_lsDir, MAX_PATH);
    for (int i = 0; i < 3; i++) g_lsBuf[i] = (char *)VirtualAlloc(0, LS_BUF, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE);
    g_lsRole = role; g_lsSyncOn = 1; InterlockedExchange(&g_ls->r[role].pid, (LONG)GetCurrentProcessId());
    ls_log("start pair=%s role=%c timeout=%us stop_on_diverge=%d pid=%u", v, g_lsRoleCh, g_lsTimeoutMs / 1000, g_lsStopDiv, GetCurrentProcessId());
}
static void ls_append(const char *line, int n) {      // current frame's call text (called under the D3D critical section)
    unsigned c = g_lsCur; if (!g_lsBuf[c]) return; if (g_lsLen[c] + (unsigned)n > LS_BUF) { g_lsTrunc[c] = true; return; } memcpy(g_lsBuf[c] + g_lsLen[c], line, n); g_lsLen[c] += n;
}
static void ls_write_file(const char *name, const char *hdr, const char *buf, unsigned len) {
    char p[MAX_PATH]; sprintf(p, "%s\\%s", g_lsDir[0] ? g_lsDir : ".", name); HANDLE h = CreateFileA(p, GENERIC_WRITE, FILE_SHARE_READ, 0, CREATE_ALWAYS, 0, 0); if (h == INVALID_HANDLE_VALUE) return;
    DWORD w; WriteFile(h, hdr, (DWORD)strlen(hdr), &w, 0); if (len) WriteFile(h, buf, len, &w, 0); CloseHandle(h);
}
// called from the handler right after the frame's hash record, with the frame's buffer index; the lock is NOT held
static void ls_dump(unsigned N, int bi, unsigned long long own, unsigned long long pt) {
    char name[64], hdr[200]; sprintf(hdr, "# lockstep role %c frame %u hash %016I64x partner %016I64x lines of the frame below%s\n", g_lsRoleCh, N, own, pt, g_lsTrunc[bi] ? " (TRUNCATED)" : "");
    sprintf(name, "ls_%c_f%u.txt", g_lsRoleCh, N); ls_write_file(name, hdr, g_lsBuf[bi], g_lsLen[bi]);
    int pi = (bi + 2) % 3; if (g_lsFrameOf[pi] == N - 1 && g_lsLen[pi]) {      // tail (last ~64 lines) of the frame before
        const char *e = g_lsBuf[pi] + g_lsLen[pi], *s = e; int k = 0; while (s > g_lsBuf[pi] && k < 65) { s--; if (*s == '\n') k++; } if (*s == '\n') s++;
        sprintf(name, "ls_%c_f%u_prev.txt", g_lsRoleCh, N); ls_write_file(name, "# tail of the previous frame\n", s, (unsigned)(e - s));
    }
}
static void ls_end(unsigned frame) {
    if (g_lsRole < 0) return; ls_log("end frame=%u synced=%u diverged=%u first_div=%u unsync_from=%u ptr_masked=%u", frame, g_lsSyncedN, g_lsDivN, g_lsFirstDivFrame, g_lsUnsyncFrame, g_ptrMasked);
    InterlockedExchange(&g_ls->r[g_lsRole].exited, 1); SetEvent(g_lsEv[g_lsRole]);
}
static void exit_now();
static void ls_barrier(unsigned N, unsigned long long h, unsigned c, int bi) {
    LsRole *me = &g_ls->r[g_lsRole], *pt = &g_ls->r[1 - g_lsRole];
    me->hash[N & 63] = h; me->cnt[N & 63] = c; InterlockedExchange(&me->frame, (LONG)N); SetEvent(g_lsEv[g_lsRole]);
    if (!g_lsSyncOn) return;
    DWORD t0 = GetTickCount(), tw = 0; (void)tw;
    for (;;) {
        if ((unsigned)pt->frame >= N) break;
        if (!g_lsPartnerH && pt->pid) g_lsPartnerH = OpenProcess(SYNCHRONIZE | 0x1000, FALSE, (DWORD)pt->pid);
        if (pt->exited || (g_lsPartnerH && WaitForSingleObject(g_lsPartnerH, 0) == WAIT_OBJECT_0)) { ls_log("partner exited (flag=%d) while waiting at frame %u (partner at %u): continuing unsynchronised", (int)pt->exited, N, (unsigned)pt->frame); g_lsSyncOn = 0; g_lsUnsyncFrame = N; return; }
        if (GetTickCount() - t0 > g_lsTimeoutMs) { ls_log("TIMEOUT %us at frame %u (partner at %u): continuing unsynchronised", g_lsTimeoutMs / 1000, N, (unsigned)pt->frame); g_lsSyncOn = 0; g_lsUnsyncFrame = N; return; }
        WaitForSingleObject(g_lsEv[1 - g_lsRole], 20);
    }
    if ((unsigned)pt->frame - N >= 60u) { g_lsSyncOn = 0; g_lsUnsyncFrame = N; ls_log("partner is >= 60 frames ahead (it ran unsynchronised): ring entry gone, comparison stopped at frame %u", N); return; }
    unsigned long long ph = pt->hash[N & 63]; unsigned pc = pt->cnt[N & 63];
    if (ph == h && pc == c) { g_lsSyncedN++; return; }
    g_lsDivN++; if (!g_lsFirstDivFrame) g_lsFirstDivFrame = N; InterlockedCompareExchange(&g_ls->firstDiv, (LONG)N, 0);
    if (g_lsDivN <= 200) ls_log("DIVERGE frame=%u own=%016I64x/%u partner=%016I64x/%u (diverged frames so far %u)", N, h, c, ph, pc, g_lsDivN);
    if (g_lsDumped < g_lsDumpMax) { g_lsDumped++; ls_dump(N, bi, h, ph); }
    if (g_lsStopDiv) { ls_log("stop on divergence at frame %u", N); EnterCriticalSection(&g_log.cs); exit_now(); }
}
// ExitFrame: let the trace collector (OBLIVION_TRACE) write its E line first: create <log>.stop (its default stop file), wait up to 90 s for the E line, then exit.
static void exit_now() {
    if (g_capsN) ls_log("caps-miss: table %d entries, hit %u, miss %u", g_capsN, g_capsHit, g_capsMiss);
    ls_end(g_frame); st_exit(); g_log.flush_nolock(); char lp[MAX_PATH], sp[MAX_PATH + 8];
    if (GetEnvironmentVariableA("OBLIVION_TRACE", lp, MAX_PATH) && lp[0]) {
        lstrcpyA(sp, lp); lstrcatA(sp, ".stop"); HANDLE h = CreateFileA(sp, GENERIC_WRITE, 0, 0, CREATE_ALWAYS, 0, 0); if (h != INVALID_HANDLE_VALUE) CloseHandle(h);
        for (int i = 0; i < 900; i++) {
            Sleep(100); HANDLE f = CreateFileA(lp, GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE, 0, OPEN_EXISTING, 0, 0); if (f == INVALID_HANDLE_VALUE) continue;
            DWORD sz = GetFileSize(f, 0); char b[256]; DWORD n = 0; SetFilePointer(f, sz > 200 ? sz - 200 : 0, 0, FILE_BEGIN); ReadFile(f, b, 200, &n, 0); CloseHandle(f); b[n] = 0;
            if (strstr(b, "\nE ") || (n >= 2 && b[0] == 'E' && b[1] == ' ')) break;
        }
    }
    ExitProcess(0);
}
// Headless parity (owner 2026-11-17): in render mode the REAL software Direct3D device answers the game's format / capability queries (CheckDeviceFormat, CheckDepthStencilMatch, CheckDeviceMultiSampleType, CheckDeviceType,
// CheckDeviceFormatConversion); the headless stand-in used fixed rules instead (always OK, multisample only 0/2/4) and the game then takes DIFFERENT code paths (measured: 37,732 of 37,848 CheckDeviceFormat results differ, so
// headless never ran e.g. the reflection pass).  OBLIVION_D3D_CAPS=<file> loads a table "slot a1..a5 [out] = hr" (data/sandbox_config/d3d_caps_ref.txt, generated from render-mode logs of the original) and answers from it;
// queries missing from the table fall back to the old rule and are counted (reported at exit: log line "caps-miss").
struct CapsEnt { unsigned slot, a[6], hr; };
static CapsEnt *g_caps = 0; static short *g_capsIdx = 0; static const int CAPS_HT = 16384;
static unsigned caps_hash(unsigned slot, const unsigned *a, int n) { unsigned h = 2166136261u ^ slot; for (int i = 0; i < n; i++) { h ^= a[i]; h *= 16777619u; } return h; }
static void caps_load(const char *path) {
    HANDLE f = CreateFileA(path, GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE, 0, OPEN_EXISTING, 0, 0); if (f == INVALID_HANDLE_VALUE) return;
    DWORD sz = GetFileSize(f, 0); char *t = (char *)HeapAlloc(GetProcessHeap(), 0, sz + 2); DWORD r = 0; ReadFile(f, t, sz, &r, 0); CloseHandle(f); t[r] = 0;
    g_caps = (CapsEnt *)HeapAlloc(GetProcessHeap(), HEAP_ZERO_MEMORY, 8192 * sizeof(CapsEnt)); g_capsIdx = (short *)HeapAlloc(GetProcessHeap(), HEAP_ZERO_MEMORY, CAPS_HT * sizeof(short));
    for (char *ln = t; ln && *ln && g_capsN < 8192;) {
        char *nx = strchr(ln, 10); if (nx) *nx = 0;
        if (*ln != '#') {
            char *p = ln, *e; unsigned slot = strtoul(p, &e, 10); if (e != p) {
                CapsEnt c; memset(&c, 0, sizeof c); c.slot = slot; p = e; int n = 0;
                while (n < 6) { while (*p == ' ') p++; if (*p == '=' || !*p) break; if (!strncmp(p, "out", 3)) { p += 3; break; } unsigned v = strtoul(p, &e, 16); if (e == p) break; c.a[n++] = v; p = e; }
                char *q = strchr(p, '='); if (q) { c.hr = strtoul(q + 1, 0, 16); unsigned h = caps_hash(slot, c.a, 6) & (CAPS_HT - 1); while (g_capsIdx[h]) h = (h + 1) & (CAPS_HT - 1); g_caps[g_capsN] = c; g_capsIdx[h] = (short)(g_capsN + 1); g_capsN++; }
            }
        }
        ln = nx ? nx + 1 : 0;
    }
    HeapFree(GetProcessHeap(), 0, t);
}
static bool caps_lookup(unsigned slot, const unsigned *a, unsigned *hr) {
    if (!g_capsN) return false;
    int ar = slot == 10 ? 6 : slot == 13 ? 4 : 5;      // number of real (non-output) arguments of CheckDeviceType 5, CheckDeviceFormat 6, CheckDeviceMultiSampleType 5 (+out), CheckDepthStencilMatch 5, CheckDeviceFormatConversion 4
    unsigned k[6] = { 0, 0, 0, 0, 0, 0 }; for (int i = 0; i < ar; i++) k[i] = a[1 + i];
    unsigned h = caps_hash(slot, k, 6) & (CAPS_HT - 1);
    while (g_capsIdx[h]) { CapsEnt *c = &g_caps[g_capsIdx[h] - 1]; if (c->slot == slot && !memcmp(c->a, k, sizeof k)) { *hr = c->hr; g_capsHit++; return true; } h = (h + 1) & (CAPS_HT - 1); }
    g_capsMiss++; return false;
}
static unsigned call_d3d(MDesc *d, unsigned *a) {
    if (g_capsN && d->slot >= 9 && d->slot <= 13) { unsigned hr; if (caps_lookup(d->slot, a, &hr)) { if (d->slot == 11 && !hr && a[6]) *(unsigned *)a[6] = 1; return hr; } }
    switch (d->slot) {
    case 3: return S_OK_; case 4: return 1;
    case 5: { unsigned *p = (unsigned *)a[3]; if (a[1]) return E_INVALIDCALL; if (!p) return E_INVALIDCALL; memset(p, 0, 1100);   /* sizeof(D3DADAPTER_IDENTIFIER9) in the game is 1100 (pack 4); 1104 overran the caller's stack cookie */
        { char dn[64]; if (GetEnvironmentVariableA("OBLIVION_D3D_DRIVER", dn, 64)) strcpy((char *)p, dn); else strcpy((char *)p, "standin_d3d9.dll"); } strcpy((char *)p + 512, "NVIDIA GeForce 7800 GTX (stand-in, no rendering)"); strcpy((char *)p + 1024, "\\\\.\\DISPLAY1");
        p[264] = 0x0006000E; p[265] = 0x000A1A5E; p[266] = 0x10DE; p[267] = 0x0091; p[268] = 0x10DE0091; p[269] = 1; p[270] = 0x5A0D0001; p[271] = 0x4F424C49; p[272] = 0x4D410001; p[273] = 0x0000FEED; p[274] = 1; return S_OK_; }
    case 6: return (a[2] == 22 || a[2] == 23) ? 3 : 0;
    case 7: { if (a[1] || !a[4]) return E_INVALIDCALL; if ((a[2] != 22 && a[2] != 23) || a[3] >= 3) return E_INVALIDCALL; unsigned *m = (unsigned *)a[4]; m[0] = g_modes[a[3]][0]; m[1] = g_modes[a[3]][1]; m[2] = 60; m[3] = a[2]; return S_OK_; }
    case 8: { unsigned *m = (unsigned *)a[2]; if (!m) return E_INVALIDCALL; m[0] = 1024; m[1] = 768; m[2] = 60; m[3] = 22; return S_OK_; }
    case 9: case 10: case 12: case 13: return S_OK_;
    case 11: if (a[5] != 0 && a[5] != 2 && a[5] != 4) return E_NOTAVAILABLE; if (a[6]) *(unsigned *)a[6] = 1; return S_OK_;
    case 14: if (!a[3]) return E_INVALIDCALL; fill_caps((unsigned *)a[3]); ((unsigned *)a[3])[0] = a[2]; return S_OK_;
    case 15: return 0x10001;
    case 16: { unsigned *pp = (unsigned *)a[5]; g_hwnd = (HWND)a[3]; g_behavior = a[4]; unsigned hr = device_pp(pp); if (hr) return hr;
        if (g_capsN && (a[4] & 0x10)) return 0x8876086Cu;      // headless parity: the real runtime (render mode) refuses D3DCREATE_PUREDEVICE here (D3DERR_INVALIDCALL) and the game retries without it; the same first answer keeps the game on the same path
        if (!g_dev) { g_dev = newobj(K_DEV); g_dev->container = 0; } else g_dev->refs++;
        return put_obj(a[6], g_dev); }
    }
    return S_OK_;
}
static unsigned call_dev(MDesc *d, unsigned *a) {
    unsigned s = d->slot;
    switch (s) {
    case 3: return S_OK_; case 4: return 0x10000000; case 5: return S_OK_;
    case 6: g_d3d->refs++; return put_obj(a[1], g_d3d);
    case 7: if (!a[1]) return E_INVALIDCALL; fill_caps((unsigned *)a[1]); return S_OK_;
    case 8: { unsigned *m = (unsigned *)a[2]; m[0] = g_pp[0]; m[1] = g_pp[1]; m[2] = 60; m[3] = g_pp[2]; return S_OK_; }
    case 9: { unsigned *p = (unsigned *)a[1]; p[0] = 0; p[1] = 1; p[2] = (unsigned)g_hwnd; p[3] = g_behavior; return S_OK_; }
    case 10: case 11: return S_OK_; case 12: return 0;
    case 13: { if (!g_sc) g_sc = newobj(K_SC); return put_obj(a[2], g_sc); }
    case 14: { if (a[1]) return E_INVALIDCALL; if (!g_sc) g_sc = newobj(K_SC); g_sc->refs++; return put_obj(a[2], g_sc); }
    case 15: return 1;
    case 16: return device_pp((unsigned *)a[1]);
    case 17: {
        { static void (__stdcall *rw)(void); static bool tried; if (!tried) { tried = true; HMODULE m = GetModuleHandleA("binkw32.dll"); if (m) rw = (void (__stdcall *)(void))GetProcAddress(m, "StandinRunWorkers"); } if (rw) { LeaveCriticalSection(&g_log.cs); rw(); EnterCriticalSection(&g_log.cs); } }
        g_frame++; if (g_log.on && (g_frame % 60) == 0) g_log.flush_nolock(); if ((g_frame % 600) == 0) dump_counts(); st_tick(false);
        if (g_exitFrame && g_frame >= g_exitFrame) exit_now();
        return S_OK_; }
    case 18: { if (a[1] || a[2] >= (unsigned)g_nback) return E_INVALIDCALL; g_back[a[2]]->refs++; return put_obj(a[4], g_back[a[2]]); }
    case 19: { unsigned *r = (unsigned *)a[2]; if (r) { r[0] = 1; r[1] = 0; } return S_OK_; }
    case 20: case 21: return S_OK_;
    case 22: if (a[2]) memset((void *)a[2], 0, 1536); return S_OK_;
    case 23: { Obj *o = mkcontainer(K_TEX, a[1], a[2], 1, a[3], a[4], a[5], a[6], 1); return put_obj(a[7], o); }
    case 24: { Obj *o = mkcontainer(K_VOL, a[1], a[2], a[3], a[4], a[5], a[6], a[7], 1); return put_obj(a[8], o); }
    case 25: { Obj *o = mkcontainer(K_CUBE, a[1], a[1], 1, a[2], a[3], a[4], a[5], 6); return put_obj(a[6], o); }
    case 26: return put_obj(a[5], mkbuf(K_VB, a[1], a[2], a[3], a[4]));
    case 27: return put_obj(a[5], mkbuf(K_IB, a[1], a[2], a[3], a[4]));
    case 28: return put_obj(a[7], mksurface(a[1], a[2], a[3], 1, 0, a[4], a[5]));
    case 29: return put_obj(a[7], mksurface(a[1], a[2], a[3], 2, 0, a[4], a[5]));
    case 36: return put_obj(a[5], mksurface(a[1], a[2], a[3], 0, a[4], 0, 0));
    case 30: case 32: case 34: case 35: case 33: return S_OK_;
    case 31: { Obj *src = (Obj *)a[1], *dst = (Obj *)a[2]; if (isobj(a[1]) && isobj(a[2]) && src->lv && dst->lv && src->kind == dst->kind)
            for (int f = 0; f < dst->nface; f++) for (int l = 0; l < dst->nlev; l++) for (int sl = 0; sl < src->nlev; sl++) { Level *D = &dst->lv[f * dst->nlev + l], *Sx = &src->lv[f * src->nlev + sl]; if (D->w == Sx->w && D->h == Sx->h && D->size == Sx->size && Sx->mem) { memcpy(lvmem(D), Sx->mem, D->size); break; } }
        return S_OK_; }
    case 37: if (a[1] == 0 && isobj(a[2])) { g_rt = (Obj *)a[2]; g_rt->refs++; } return S_OK_;
    case 38: if (a[1]) return E_NOTAVAILABLE; if (g_rt) g_rt->refs++; return put_obj(a[2], g_rt);
    case 39: g_ds = isobj(a[1]) ? (Obj *)a[1] : 0; return S_OK_;
    case 40: if (!g_ds) return E_NOTAVAILABLE; g_ds->refs++; return put_obj(a[1], g_ds);
    case 41: case 42: case 43: return S_OK_;
    case 44: if (a[1] < 512 && a[2]) memcpy(g_xf[a[1]], (void *)a[2], 64); return S_OK_;
    case 45: if (a[1] < 512 && a[2]) memcpy((void *)a[2], g_xf[a[1]], 64); return S_OK_;
    case 46: return S_OK_;
    case 47: if (a[1]) memcpy(g_vp, (void *)a[1], 24); return S_OK_;
    case 48: if (a[1]) memcpy((void *)a[1], g_vp, 24); return S_OK_;
    case 49: case 51: case 53: case 55: return S_OK_;
    case 50: if (a[1]) memset((void *)a[1], 0, 68); return S_OK_;
    case 52: if (a[2]) memset((void *)a[2], 0, 104); return S_OK_;
    case 54: if (a[2]) *(unsigned *)a[2] = 0; return S_OK_;
    case 56: if (a[2]) memset((void *)a[2], 0, 16); return S_OK_;
    case 57: if (a[1] < 256) g_rs[a[1]] = a[2]; return S_OK_;
    case 58: if (a[2]) *(unsigned *)a[2] = a[1] < 256 ? g_rs[a[1]] : 0; return S_OK_;
    case 59: { Obj *o = newobj(K_SB); return put_obj(a[2], o); }
    case 60: return S_OK_;
    case 61: return put_obj(a[1], newobj(K_SB));
    case 62: return S_OK_; case 63: if (a[1]) memset((void *)a[1], 0, 8); return S_OK_;
    case 64: { if (a[1] >= 20 || !a[2]) return E_INVALIDCALL; Obj *t = g_tex[a[1]]; if (t) t->refs++; *(Obj **)a[2] = t; return S_OK_; }
    case 65: if (a[1] < 20) g_tex[a[1]] = isobj(a[2]) ? (Obj *)a[2] : 0; return S_OK_;
    case 66: if (a[3]) *(unsigned *)a[3] = a[1] < 8 && a[2] < 33 ? g_tss[a[1]][a[2]] : 0; return S_OK_;
    case 67: if (a[1] < 8 && a[2] < 33) g_tss[a[1]][a[2]] = a[3]; return S_OK_;
    case 68: if (a[3]) *(unsigned *)a[3] = a[1] < 20 && a[2] < 14 ? g_samp[a[1]][a[2]] : 0; return S_OK_;
    case 69: if (a[1] < 20 && a[2] < 14) g_samp[a[1]][a[2]] = a[3]; return S_OK_;
    case 70: if (a[1]) *(unsigned *)a[1] = 1; return S_OK_;
    case 71: return S_OK_; case 72: if (a[2]) memset((void *)a[2], 0, 1024); return S_OK_;
    case 73: return S_OK_; case 74: if (a[1]) *(unsigned *)a[1] = 0; return S_OK_;
    case 75: if (a[1]) memcpy(g_scissor, (void *)a[1], 16); return S_OK_;
    case 76: if (a[1]) memcpy((void *)a[1], g_scissor, 16); return S_OK_;
    case 77: case 79: return S_OK_; case 78: return 0; case 80: return 0;
    case 81: case 82: case 83: case 84: case 85: return S_OK_;
    case 86: { Obj *o = newobj(K_VDECL); unsigned short *e = (unsigned short *)a[1]; int cnt = 0; while (e && cnt < 64 && e[cnt * 4] != 0x00FF) cnt++; o->bloblen = (cnt + 1) * 8; o->blob = (unsigned char *)HeapAlloc(g_heap, 0, o->bloblen); if (e) memcpy(o->blob, e, o->bloblen); return put_obj(a[2], o); }
    case 87: g_vdecl = isobj(a[1]) ? (Obj *)a[1] : 0; return S_OK_;
    case 88: if (g_vdecl) g_vdecl->refs++; *(Obj **)a[1] = g_vdecl; return S_OK_;
    case 89: g_fvf = a[1]; return S_OK_; case 90: if (a[1]) *(unsigned *)a[1] = g_fvf; return S_OK_;
    case 91: { Obj *o = newobj(K_VS); shader_blob(o, (const unsigned *)a[1]); return put_obj(a[2], o); }
    case 92: g_vs = isobj(a[1]) ? (Obj *)a[1] : 0; return S_OK_;
    case 93: if (g_vs) g_vs->refs++; *(Obj **)a[1] = g_vs; return S_OK_;
    case 94: if (a[2] && a[1] < 256) { unsigned n = a[3]; if (a[1] + n > 256) n = 256 - a[1]; memcpy(g_vsc[a[1]], (void *)a[2], n * 16); } return S_OK_;
    case 95: if (a[2] && a[1] < 256) { unsigned n = a[3]; if (a[1] + n > 256) n = 256 - a[1]; memcpy((void *)a[2], g_vsc[a[1]], n * 16); } return S_OK_;
    case 96: case 98: return S_OK_;
    case 97: if (a[2]) memset((void *)a[2], 0, a[3] * 16); return S_OK_;
    case 99: if (a[2]) memset((void *)a[2], 0, a[3] * 4); return S_OK_;
    case 100: if (a[1] < 16) { g_stream[a[1]] = isobj(a[2]) ? (Obj *)a[2] : 0; g_streamOff[a[1]] = a[3]; g_streamStride[a[1]] = a[4]; } return S_OK_;
    case 101: if (a[1] < 16) { Obj *b = g_stream[a[1]]; if (b) b->refs++; *(Obj **)a[2] = b; if (a[3]) *(unsigned *)a[3] = g_streamOff[a[1]]; if (a[4]) *(unsigned *)a[4] = g_streamStride[a[1]]; } return S_OK_;
    case 102: return S_OK_; case 103: if (a[2]) *(unsigned *)a[2] = 1; return S_OK_;
    case 104: g_ib = isobj(a[1]) ? (Obj *)a[1] : 0; return S_OK_;
    case 105: if (g_ib) g_ib->refs++; *(Obj **)a[1] = g_ib; return S_OK_;
    case 106: { Obj *o = newobj(K_PS); shader_blob(o, (const unsigned *)a[1]); return put_obj(a[2], o); }
    case 107: g_ps = isobj(a[1]) ? (Obj *)a[1] : 0; return S_OK_;
    case 108: if (g_ps) g_ps->refs++; *(Obj **)a[1] = g_ps; return S_OK_;
    case 109: if (a[2] && a[1] < 224) { unsigned n = a[3]; if (a[1] + n > 224) n = 224 - a[1]; memcpy(g_psc[a[1]], (void *)a[2], n * 16); } return S_OK_;
    case 110: if (a[2] && a[1] < 224) { unsigned n = a[3]; if (a[1] + n > 224) n = 224 - a[1]; memcpy((void *)a[2], g_psc[a[1]], n * 16); } return S_OK_;
    case 111: case 113: return S_OK_;
    case 112: if (a[2]) memset((void *)a[2], 0, a[3] * 16); return S_OK_;
    case 114: if (a[2]) memset((void *)a[2], 0, a[3] * 4); return S_OK_;
    case 115: case 116: case 117: return S_OK_;
    case 118: { if (a[1] != 8 && a[1] != 9) return E_NOTAVAILABLE; if (!a[2]) return S_OK_; Obj *o = newobj(K_QUERY); o->type = a[1]; return put_obj(a[2], o); }
    }
    return S_OK_;
}
static void vb_dump(Obj *o) {
    if (g_vbdH == (HANDLE)-2) { char e[MAX_PATH]; g_vbdH = INVALID_HANDLE_VALUE; if (GetEnvironmentVariableA("OBLIVION_D3D_VBDUMP", e, MAX_PATH)) { g_vbdH = CreateFileA(e, FILE_APPEND_DATA, FILE_SHARE_READ | FILE_SHARE_WRITE, 0, OPEN_ALWAYS, 0, 0);
        char v[32]; if (GetEnvironmentVariableA("OBLIVION_D3D_VBDUMP_SIZE", v, 32)) g_vbdSize = (unsigned)atoi(v); if (GetEnvironmentVariableA("OBLIVION_D3D_VBDUMP_FRAMES", v, 32)) { g_vbdLo = (unsigned)atoi(v); const char *c = strchr(v, ':'); g_vbdHi = c ? (unsigned)atoi(c + 1) : g_vbdLo; } } }
    if (g_vbdH == INVALID_HANDLE_VALUE || (g_vbdSize && o->lockSize != g_vbdSize) || g_frame < g_vbdLo || g_frame > g_vbdHi) return;
    char hd[64]; int n = sprintf(hd, "VB F%u id %d size %u", g_frame, o->id, o->lockSize); hd[n++] = 10; DWORD w; WriteFile(g_vbdH, hd, n, &w, 0); WriteFile(g_vbdH, o->data + o->lockOff, o->lockSize, &w, 0);
}
static unsigned call_other(MDesc *d, unsigned *a) {
    Obj *o = (Obj *)a[0]; unsigned s = d->slot; int k = d->kind;
    if (s == 0) {   // QueryInterface
        const unsigned *iid = (const unsigned *)a[1]; if (!a[2]) return 0x80004003u;
        if (iid && readable(iid, 16) && (iid[0] == 0xB18B10CEu || iid[0] == 0x02177241u)) { *(void **)a[2] = 0; return 0x80004002u; }
        o->refs++; *(Obj **)a[2] = o; return S_OK_;
    }
    if (s == 1) { if (o->container) return ++o->container->refs; return ++o->refs; }
    if (s == 2) { int *r = o->container ? &o->container->refs : &o->refs; if (*r > 0) (*r)--; if (*r == 0) { Obj *t = o->container ? o->container : o; destroy(t); if (t != o) { if (o->lv) {} } } return (unsigned)*r; }
    switch (k) {
    case K_SC:
        switch (s) { case 3: g_frame++; st_tick(false); if (g_exitFrame && g_frame >= g_exitFrame) exit_now(); return S_OK_; case 5: if (a[1] >= (unsigned)g_nback) return E_INVALIDCALL; g_back[a[1]]->refs++; return put_obj(a[3], g_back[a[1]]);
        case 6: if (a[1]) { ((unsigned *)a[1])[0] = 1; ((unsigned *)a[1])[1] = 0; } return S_OK_;
        case 7: { unsigned *m = (unsigned *)a[1]; m[0] = g_pp[0]; m[1] = g_pp[1]; m[2] = 60; m[3] = g_pp[2]; return S_OK_; }
        case 8: g_dev->refs++; return put_obj(a[1], g_dev); case 9: if (a[1]) memcpy((void *)a[1], g_pp, 56); return S_OK_; }
        return S_OK_;
    case K_TEX: case K_CUBE: case K_VOL: case K_SURF: case K_VB: case K_IB:
        switch (s) {
        case 3: g_dev->refs++; return put_obj(a[1], g_dev);
        case 4: case 5: case 6: case 7: return S_OK_; case 8: case 9: return 0;
        case 10: return o->type;
        } break;
    case K_VDECL: case K_VS: case K_PS: case K_QUERY: case K_SB: if (s == 3 && 1) { g_dev->refs++; return put_obj(a[1], g_dev); } break;
    }
    switch (k) {
    case K_TEX: switch (s) {
        case 11: case 14: return S_OK_; case 12: case 15: return 0; case 13: return o->nlev; case 16: return S_OK_;
        case 17: if (a[1] >= (unsigned)o->nlev) return E_INVALIDCALL; getdesc(o, &o->lv[a[1]], (unsigned *)a[2]); return S_OK_;
        case 18: if (a[1] >= (unsigned)o->nlev) return E_INVALIDCALL; return put_obj(a[2], level_surface(o, a[1])) | (o->refs++, 0);
        case 19: if (a[1] >= (unsigned)o->nlev) return E_INVALIDCALL; return lock_level(o, &o->lv[a[1]], a[2], a[3], false);
        case 20: if (a[1] >= (unsigned)o->nlev) return E_INVALIDCALL; return unlock_level(&o->lv[a[1]]);
        case 21: return S_OK_; } break;
    case K_CUBE: switch (s) {
        case 11: case 14: return S_OK_; case 12: case 15: return 0; case 13: return o->nlev; case 16: return S_OK_;
        case 17: if (a[1] >= (unsigned)o->nlev) return E_INVALIDCALL; getdesc(o, &o->lv[a[1]], (unsigned *)a[2]); return S_OK_;
        case 18: if (a[1] > 5 || a[2] >= (unsigned)o->nlev) return E_INVALIDCALL; return put_obj(a[3], level_surface(o, a[1] * o->nlev + a[2])) | (o->refs++, 0);
        case 19: if (a[1] > 5 || a[2] >= (unsigned)o->nlev) return E_INVALIDCALL; return lock_level(o, &o->lv[a[1] * o->nlev + a[2]], a[3], a[4], false);
        case 20: if (a[1] > 5 || a[2] >= (unsigned)o->nlev) return E_INVALIDCALL; return unlock_level(&o->lv[a[1] * o->nlev + a[2]]);
        case 21: return S_OK_; } break;
    case K_VOL: switch (s) {
        case 11: case 14: return S_OK_; case 12: case 15: return 0; case 13: return o->nlev; case 16: return S_OK_;
        case 17: if (a[1] >= (unsigned)o->nlev) return E_INVALIDCALL; getdesc(o, &o->lv[a[1]], 0); return S_OK_;
        case 18: return E_INVALIDCALL;
        case 19: if (a[1] >= (unsigned)o->nlev) return E_INVALIDCALL; return lock_level(o, &o->lv[a[1]], a[2], 0, true);
        case 20: if (a[1] >= (unsigned)o->nlev) return E_INVALIDCALL; return unlock_level(&o->lv[a[1]]);
        case 21: return S_OK_; } break;
    case K_SURF: switch (s) {
        case 11: if (o->container) { o->container->refs++; return put_obj(a[2], o->container); } return E_NOTAVAILABLE ;
        case 12: getdesc(o, o->lv, (unsigned *)a[1]); return S_OK_;
        case 13: return lock_level(o, o->lv, a[1], a[2], false);
        case 14: return unlock_level(o->lv);
        case 15: return E_INVALIDCALL; case 16: return S_OK_; } break;
    case K_VB: case K_IB: switch (s) {
        case 11: { unsigned off = a[1], sz = a[2]; if (off > o->size) return E_INVALIDCALL; if (!sz) sz = o->size - off; o->lockOff = off; o->lockSize = sz; if (a[3]) *(unsigned char **)a[3] = o->data + off; return S_OK_; }
        case 12: extra(" H%u:%016I64x", o->lockSize, fnv64(o->data + o->lockOff, o->lockSize)); vb_dump(o); return S_OK_;
        case 13: { unsigned *p = (unsigned *)a[1]; if (!p) return E_INVALIDCALL; p[0] = o->kind == K_VB ? 0 : o->fmt; p[1] = o->type; p[2] = o->usage; p[3] = o->pool; p[4] = o->size; if (o->kind == K_VB) p[5] = o->fvf; return S_OK_; } } break;
    case K_VDECL: if (s == 4) { if (a[2]) *(unsigned *)a[2] = o->bloblen / 8; if (a[1]) memcpy((void *)a[1], o->blob, o->bloblen); return S_OK_; } break;
    case K_VS: case K_PS: if (s == 4) { if (a[2]) *(unsigned *)a[2] = o->bloblen; if (a[1]) memcpy((void *)a[1], o->blob, o->bloblen); return S_OK_; } break;
    case K_QUERY: switch (s) {
        case 4: return o->type; case 5: return o->type == 8 ? 4 : 4; case 6: return S_OK_;
        case 7: if (a[1] && a[2] >= 4) *(unsigned *)a[1] = o->type == 8 ? 1 : 0; return S_OK_; } break;
    }
    return S_OK_;
}
// ======================= render mode (OBLIVION_D3D_RENDER=1) =======================
// The stand-in objects stay in front (logging, frame counter, input/worker hooks) but the calls are FORWARDED to the real system Direct3D 9 (SysWOW64\d3d9.dll). The real device lives on a helper
// thread that is switched to the interactive desktop and owns a never-shown window (D3D refuses to create a device on the game's hidden CreateDesktop desktop). Resources the game creates are the real
// objects (not wrapped); only IDirect3D9 and IDirect3DDevice9 are wrappers. Device type: OBLIVION_D3D_DEVTYPE=ref (software reference rasterizer, d3dref9.dll; default) | hal (the GPU).
// Screenshots: OBLIVION_SHOT_FRAMES=100,300,... (Present counter) + OBLIVION_SHOT_DIR + OBLIVION_SHOT_TAG -> <dir>\<tag>_f<frame>.bmp, taken from the real back buffer just before the Present.
static int g_render = 0, g_devtype = 2; static void *g_realD3D = 0, *g_realDev = 0; static unsigned g_realPP[14]; static HWND g_rwnd = 0; static unsigned g_shotFrames[256]; static int g_nshot = 0; static char g_shotDir[MAX_PATH], g_shotTag[64] = "run";
static unsigned g_shotsTaken = 0; static int g_skipdraw = 0;
static int g_renderOnRtCreate = 0; static unsigned g_forceRenderFrame = 0;
static unsigned g_renderFrames[1024]; static int g_nrender = 0;
static int g_occWindow = 0; static unsigned g_occLastFrame = 0;
#define RVCALL(obj, slot, type) ((type)(*(void ***)(obj))[slot])
static unsigned forward_call(void *real, int slot, int nargs, unsigned *a) {
    unsigned fn = (*(unsigned **)real)[slot]; unsigned r;
    __asm {
        push ebx
        push esi
        mov ebx, nargs
        mov esi, a
    L1: test ebx, ebx
        jz L2
        push dword ptr [esi + ebx * 4]
        dec ebx
        jmp L1
    L2: push real
        call fn
        mov r, eax
        pop esi
        pop ebx
    }
    return r;
}
struct RCreate { unsigned adapter, devtype, behavior; unsigned pp[14]; HANDLE done; long hr; };
struct RCall { void *real; int slot, nargs; unsigned args[24]; unsigned ret; HANDLE done; };
static DWORD g_rtid = 0; static HANDLE g_rtready = 0;
static void *(__stdcall *g_realCreate)(unsigned) = 0; static unsigned g_realSdk = 0;
static void rtdbg(const char *fmt, int a, unsigned b) { static int on = -1; if (on < 0) on = GetEnvironmentVariableA("OBLIVION_D3D_RTDBG", 0, 0) ? 1 : 0; if (!on) return; char p[MAX_PATH]; if (!GetEnvironmentVariableA("OBLIVION_D3D_LOG", p, MAX_PATH)) return; lstrcatA(p, ".rt"); HANDLE h = CreateFileA(p, FILE_APPEND_DATA, FILE_SHARE_READ | FILE_SHARE_WRITE, 0, OPEN_ALWAYS, 0, 0); if (h == INVALID_HANDLE_VALUE) return; char l[160]; int n = wsprintfA(l, fmt, a, b); DWORD w; WriteFile(h, l, n, &w, 0); CloseHandle(h); }
static DWORD WINAPI render_thread(LPVOID) {
    HDESK dk = OpenDesktopA("Default", 0, FALSE, GENERIC_ALL); if (dk) SetThreadDesktop(dk);
    if (g_realCreate) g_realD3D = g_realCreate(g_realSdk);
    WNDCLASSA wc; memset(&wc, 0, sizeof wc); wc.lpfnWndProc = DefWindowProcA; wc.hInstance = GetModuleHandleA(0); wc.lpszClassName = "OblivionStandinRender"; RegisterClassA(&wc);
    MSG m; PeekMessageA(&m, 0, 0, 0, PM_NOREMOVE); SetEvent(g_rtready);
    while (GetMessageA(&m, 0, 0, 0) > 0) {
        if (m.message == WM_APP + 1) { RCall *r = (RCall *)m.lParam; rtdbg("rt slot %d start tick %u\r\n", r->slot, GetTickCount()); r->ret = forward_call(r->real, r->slot, r->nargs, r->args); rtdbg("rt slot %d done ret %08X\r\n", r->slot, r->ret); SetEvent(r->done); continue; }
        if (m.message == WM_APP + 2) {
            RCreate *c = (RCreate *)m.lParam;
            g_rwnd = CreateWindowExA(WS_EX_TOOLWINDOW | 0x08000000 /*WS_EX_NOACTIVATE*/, "OblivionStandinRender", "standin", WS_POPUP, -32000, -32000, c->pp[0] ? c->pp[0] : 640, c->pp[1] ? c->pp[1] : 480, 0, 0, wc.hInstance, 0);   // never shown
            unsigned *pp = c->pp; pp[7] = (unsigned)g_rwnd; pp[8] = 1; pp[4] = 0; pp[5] = 0; pp[12] = 0; pp[13] = 0x80000000u; if (pp[6] == 0 || pp[6] > 3) pp[6] = 1; if (pp[2] == 0 || pp[2] == 23) pp[2] = 22;
            unsigned beh = (c->devtype == 1) ? ((c->behavior & ~0x10u) | 0x2 | 0x4 | ((c->behavior & 0xE0u) ? 0u : 0x40u)) : ((c->behavior & ~0x1C0u) | 0x2 | 0x4 | 0x20);      // FPU_PRESERVE | MULTITHREADED (+ SW VP for REF; HAL uses game VP without PUREDEVICE)
            c->hr = (long)RVCALL(g_realD3D, 16, long (__stdcall *)(void *, unsigned, unsigned, HWND, unsigned, void *, void **))(g_realD3D, 0, c->devtype, g_rwnd, beh, pp, &g_realDev);
            rtdbg("rt CreateDevice hr %08X tick %u\r\n", c->hr, GetTickCount()); memcpy(g_realPP, pp, 56); SetEvent(c->done); continue;
        }
        TranslateMessage(&m); DispatchMessageA(&m);
    }
    return 0;
}
// every call on the real IDirect3D9 runs on the render thread: the runtime refuses caps/format queries (and CreateDevice) from a thread on the game's hidden desktop
static unsigned rt_forward(void *real, int slot, int nargs, unsigned *a) {
    if (GetCurrentThreadId() == g_rtid) return forward_call(real, slot, nargs, a);
    RCall rc; memset(&rc, 0, sizeof rc); rc.real = real; rc.slot = slot; rc.nargs = nargs > 23 ? 23 : nargs; memcpy(rc.args, a, (rc.nargs + 1) * 4); rc.done = CreateEventA(0, TRUE, FALSE, 0);
    DWORD t0 = GetTickCount(); rtdbg("main post slot %d tick %u\r\n", slot, t0); BOOL pm = PostThreadMessageA(g_rtid, WM_APP + 1, 0, (LPARAM)&rc); if (!pm) rtdbg("PostThreadMessage FAILED err %d tick %u\r\n", GetLastError(), t0); DWORD w = WaitForSingleObject(rc.done, 60000); CloseHandle(rc.done);
    if (g_log.on && (w != 0 || GetTickCount() - t0 > 500)) { char l[120]; int n = sprintf(l, "# rt_forward slot %d took %u ms wait=%u ret=%08X\n", slot, GetTickCount() - t0, w, rc.ret); g_log.put(l, n); g_log.flush_nolock(); }
    return rc.ret;
}
static void start_render_thread() {
    g_rtready = CreateEventA(0, TRUE, FALSE, 0); HANDLE th = CreateThread(0, 0, render_thread, 0, 0, &g_rtid); (void)th; WaitForSingleObject(g_rtready, 20000);
}
static void write_bmp(const char *path, int w, int h, const unsigned char *bgra, int pitch) {
    HANDLE f = CreateFileA(path, GENERIC_WRITE, 0, 0, CREATE_ALWAYS, 0, 0); if (f == INVALID_HANDLE_VALUE) return;
    int rowb = (w * 3 + 3) & ~3; unsigned sz = 54 + rowb * h; unsigned char hd[54]; memset(hd, 0, 54); hd[0] = 'B'; hd[1] = 'M'; *(unsigned *)(hd + 2) = sz; *(unsigned *)(hd + 10) = 54; *(unsigned *)(hd + 14) = 40; *(int *)(hd + 18) = w; *(int *)(hd + 22) = h; *(unsigned short *)(hd + 26) = 1; *(unsigned short *)(hd + 28) = 24; *(unsigned *)(hd + 34) = rowb * h;
    DWORD wr; WriteFile(f, hd, 54, &wr, 0); unsigned char *row = (unsigned char *)HeapAlloc(g_heap, 0, rowb);
    for (int y = h - 1; y >= 0; y--) { const unsigned char *s = bgra + (size_t)y * pitch; for (int x = 0; x < w; x++) { row[x * 3] = s[x * 4]; row[x * 3 + 1] = s[x * 4 + 1]; row[x * 3 + 2] = s[x * 4 + 2]; } WriteFile(f, row, rowb, &wr, 0); }
    HeapFree(g_heap, 0, row); CloseHandle(f);
}
static void shot(unsigned frame) {
    void *bb = 0; typedef long (__stdcall *GetBB)(void *, unsigned, unsigned, unsigned, void **);
    if (RVCALL(g_realDev, 18, GetBB)(g_realDev, 0, 0, 0, &bb) != 0 || !bb) return;
    unsigned desc[8]; RVCALL(bb, 12, long (__stdcall *)(void *, void *))(bb, desc);          // GetDesc: Format, Type, Usage, Pool, MS, MSQ, W, H
    void *sys = 0; long hr = RVCALL(g_realDev, 36, long (__stdcall *)(void *, unsigned, unsigned, unsigned, unsigned, void **, void *))(g_realDev, desc[6], desc[7], desc[0], 2 /*SYSTEMMEM*/, &sys, 0);
    if (hr == 0 && sys) {
        hr = RVCALL(g_realDev, 32, long (__stdcall *)(void *, void *, void *))(g_realDev, bb, sys);   // GetRenderTargetData
        if (hr == 0) { unsigned lr[2]; if (RVCALL(sys, 13, long (__stdcall *)(void *, void *, void *, unsigned))(sys, lr, 0, 0x10 /*READONLY*/) == 0) {
            char path[MAX_PATH]; sprintf(path, "%s\\%s_f%u.bmp", g_shotDir, g_shotTag, frame); write_bmp(path, desc[6], desc[7], (const unsigned char *)lr[1], (int)lr[0]); g_shotsTaken++;
            RVCALL(sys, 14, long (__stdcall *)(void *))(sys); } }
        RVCALL(sys, 2, unsigned (__stdcall *)(void *))(sys);
    }
    RVCALL(bb, 2, unsigned (__stdcall *)(void *))(bb);
}
static char g_dd[MAX_PATH]; static int g_ddVtx = 0;
static void dd_put(const char *path, const char *l, int n) { HANDLE h = CreateFileA(path, FILE_APPEND_DATA, FILE_SHARE_READ | FILE_SHARE_WRITE, 0, OPEN_ALWAYS, 0, 0); if (h == INVALID_HANDLE_VALUE) return; DWORD w; WriteFile(h, l, n, &w, 0); CloseHandle(h); }
static float dd_half(unsigned short h) { int e = (h >> 10) & 31, m = h & 1023; float v = e == 0 ? m / 1024.f / 16384.f : e == 31 ? 65504.f : (1.f + m / 1024.f) * (float)(1 << (e > 15 ? e - 15 : 0)) / (e < 15 ? (float)(1 << (15 - e)) : 1.f); return (h & 0x8000) ? -v : v; }
static int g_ddDraw = 0; static int g_ddBmps[64]; static int g_ddNb = 0; static unsigned g_ddFmt = 0, g_ddW = 0; static int g_ddSeamA = 0, g_ddSeamB = 0;
static int dd_probe(unsigned *out, int np, const int *xy) {      // read back render target 0 and return np pixels (0x00RRGGBB; half-float targets clamped to 0..1)
    void *rt = 0; typedef long (__stdcall *GRT)(void *, unsigned, void **); if (RVCALL(g_realDev, 38, GRT)(g_realDev, 0, &rt) != 0 || !rt) return 0;
    unsigned desc[8]; RVCALL(rt, 12, long (__stdcall *)(void *, void *))(rt, desc); int ok = 0;
    if (desc[0] != g_ddFmt || desc[6] != g_ddW) { g_ddFmt = desc[0]; g_ddW = desc[6]; char l[100]; int m = sprintf(l, "# RT fmt %u %ux%u\n", desc[0], desc[6], desc[7]); dd_put(g_dd, l, m); }
    if ((desc[0] == 22 || desc[0] == 21 || desc[0] == 113) && desc[6] >= 400) {
        void *sys = 0; long hr = RVCALL(g_realDev, 36, long (__stdcall *)(void *, unsigned, unsigned, unsigned, unsigned, void **, void *))(g_realDev, desc[6], desc[7], desc[0], 2, &sys, 0);
        if (hr == 0 && sys) { if (RVCALL(g_realDev, 32, long (__stdcall *)(void *, void *, void *))(g_realDev, rt, sys) == 0) { unsigned lr[2]; if (RVCALL(sys, 13, long (__stdcall *)(void *, void *, void *, unsigned))(sys, lr, 0, 0x10) == 0) {
            if (desc[0] != 113 && desc[6] == 640) { g_ddDraw++; for (int q = 0; q < g_ddNb; q++) if (g_ddBmps[q] == g_ddDraw) { char path[MAX_PATH]; sprintf(path, "%s_d%03d.bmp", g_dd, g_ddDraw); write_bmp(path, desc[6], desc[7], (const unsigned char *)lr[1], (int)lr[0]); } }
            g_ddSeamA = g_ddSeamB = -1; if (desc[0] != 113 && desc[6] == 640) { int a18 = 0, b18 = 0; for (unsigned y = 0; y < desc[7]; y += 2) { unsigned char *r = (unsigned char *)lr[1] + y * (int)lr[0]; for (int c = 0; c < 3; c++) { a18 += abs((int)r[18 * 4 + c] - (int)r[17 * 4 + c]); b18 += abs((int)r[300 * 4 + c] - (int)r[299 * 4 + c]); } } g_ddSeamA = a18 / 360; g_ddSeamB = b18 / 360; }
            for (int i = 0; i < np; i++) { unsigned char *row = (unsigned char *)lr[1] + xy[2 * i + 1] * (int)lr[0];
                if (desc[0] == 113) { unsigned short *h = (unsigned short *)(row + xy[2 * i] * 8); unsigned v = 0; for (int c = 0; c < 3; c++) { float f = dd_half(h[c]); if (f < 0) f = 0; if (f > 1) f = 1; v |= (unsigned)(f * 255.f) << (16 - 8 * c); } out[i] = v; }
                else out[i] = *(unsigned *)(row + xy[2 * i] * 4) & 0xFFFFFF; }
            ok = 1; RVCALL(sys, 14, long (__stdcall *)(void *))(sys); } } RVCALL(sys, 2, unsigned (__stdcall *)(void *))(sys); }
    }
    RVCALL(rt, 2, unsigned (__stdcall *)(void *))(rt); return ok;
}
static int g_ddSeq = 0;
static void dd_fullstate(void) {      // every render state 0..209, stage 0/1 texture stage states, sampler 0 states, FVF, texture transforms, shaders
    char *l = (char *)HeapAlloc(g_heap, 0, 8192); int n = 0; void *dv = g_realDev; unsigned v;
    typedef long (__stdcall *G2)(void *, unsigned, unsigned *); typedef long (__stdcall *G3)(void *, unsigned, unsigned, unsigned *);
    n += sprintf(l + n, "FULLSTATE rs:"); for (unsigned i = 7; i < 210; i++) { v = 0xDEAD; if (RVCALL(dv, 58, G2)(dv, i, &v) == 0 && v != 0) n += sprintf(l + n, " %u=%X", i, v); }
    for (unsigned st = 0; st < 2; st++) { n += sprintf(l + n, "\nFULLSTATE tss%u:", st); for (unsigned i = 1; i < 33; i++) { v = 0xDEAD; if (RVCALL(dv, 66, G3)(dv, st, i, &v) == 0) n += sprintf(l + n, " %u=%X", i, v); } }
    { unsigned vp[6]; memset(vp, 0xEE, sizeof vp); RVCALL(dv, 48, long (__stdcall *)(void *, void *))(dv, vp); int sr[4] = { -1, -1, -1, -1 }; RVCALL(dv, 75, long (__stdcall *)(void *, void *))(dv, sr); n += sprintf(l + n, "\nFULLSTATE viewport %u %u %u %u z %g %g scissor %d %d %d %d", vp[0], vp[1], vp[2], vp[3], ((float *)vp)[4], ((float *)vp)[5], sr[0], sr[1], sr[2], sr[3]); }
    n += sprintf(l + n, "\nFULLSTATE smp0:"); for (unsigned i = 1; i < 14; i++) { v = 0xDEAD; if (RVCALL(dv, 68, G3)(dv, 0, i, &v) == 0) n += sprintf(l + n, " %u=%X", i, v); }
    v = 0xDEAD; RVCALL(dv, 90, long (__stdcall *)(void *, unsigned *))(dv, &v); n += sprintf(l + n, "\nFULLSTATE fvf=%X", v);
    for (unsigned t = 16; t < 18; t++) { float m[16]; memset(m, 0, 64); RVCALL(dv, 45, long (__stdcall *)(void *, unsigned, void *))(dv, t, m); n += sprintf(l + n, "\nFULLSTATE texxform%u:", t - 16); for (int i = 0; i < 16; i++) n += sprintf(l + n, " %g", m[i]); }
    l[n++] = 10; dd_put(g_dd, l, n); HeapFree(g_heap, 0, l);
}
static int g_ddReplay = 0;
static void dd_replay(unsigned *a, const char *tag, unsigned rsn, unsigned rsv) {
    dd_fullstate();      // OBLIVION_D3D_REPLAY=N: after the N-th probed draw, redraw the same draw (same bound state) into a fresh black render target of the same size/format and save it as <dd>_replay<tag>.bmp
    void *dv = g_realDev, *orig = 0; unsigned r[10]; r[1] = 0; r[2] = (unsigned)&orig; if (forward_call(dv, 38, 2, r) != 0 || !orig) return;
    unsigned desc[8]; RVCALL(orig, 12, long (__stdcall *)(void *, void *))(orig, desc);
    void *sc = 0; r[1] = desc[6]; r[2] = desc[7]; r[3] = desc[0]; r[4] = 0; r[5] = 0; r[6] = 0; r[7] = (unsigned)&sc; r[8] = 0;
    if (forward_call(dv, 28, 8, r) == 0 && sc) {
        r[1] = 0; r[2] = (unsigned)sc; forward_call(dv, 37, 2, r);
        r[1] = 0; r[2] = 0; r[3] = 1; r[4] = 0xFF000000; r[5] = 0x3F800000; r[6] = 0; forward_call(dv, 43, 6, r);
        if (rsn >= 0x1001 && rsn <= 0x1010) {      // pre-actions (which one makes the replay come out unshifted?)
            unsigned pre0 = rsn - 0x1000; void *t0 = 0, *vb0 = 0, *ib0 = 0; unsigned o0 = 0, s0 = 0; for (unsigned pre = (pre0 >= 9 ? 1 : pre0); pre <= (pre0 >= 9 ? (pre0 == 9 ? 8 : pre0 - 9) : pre0); pre++) { void *t0 = 0, *vb0 = 0, *ib0 = 0; unsigned o0 = 0, s0 = 0; rsn = 0;
            if (pre == 1) { void *tt = 0; r[1] = 4; r[2] = 4; r[3] = 1; r[4] = 0; r[5] = 21; r[6] = 1; r[7] = (unsigned)&tt; r[8] = 0; if (forward_call(dv, 23, 8, r) == 0 && tt) RVCALL(tt, 2, unsigned (__stdcall *)(void *))(tt); }
            if (pre == 2 || pre == 4 || pre == 7) { r[1] = 0; r[2] = (unsigned)&vb0; r[3] = (unsigned)&o0; r[4] = (unsigned)&s0; forward_call(dv, 101, 4, r); r[1] = (unsigned)&ib0; forward_call(dv, 105, 1, r);
                if (pre == 2 && vb0) { void *pd = 0; if (RVCALL(vb0, 11, long (__stdcall *)(void *, unsigned, unsigned, void **, unsigned))(vb0, 0, 0, &pd, 0x10) == 0) RVCALL(vb0, 12, long (__stdcall *)(void *))(vb0); }
                if (pre == 4 && vb0) { r[1] = 0; r[2] = (unsigned)vb0; r[3] = o0; r[4] = s0; forward_call(dv, 100, 4, r); r[1] = (unsigned)ib0; forward_call(dv, 104, 1, r); }
                if (pre == 7 && vb0) { r[1] = 0; r[2] = 0; r[3] = 0; r[4] = 0; forward_call(dv, 100, 4, r); r[1] = 0; forward_call(dv, 104, 1, r); r[1] = 0; r[2] = (unsigned)vb0; r[3] = o0; r[4] = s0; forward_call(dv, 100, 4, r); r[1] = (unsigned)ib0; forward_call(dv, 104, 1, r); }
                if (vb0) RVCALL(vb0, 2, unsigned (__stdcall *)(void *))(vb0); if (ib0) RVCALL(ib0, 2, unsigned (__stdcall *)(void *))(ib0); }
            if (pre == 3 || pre == 6) { r[1] = 0; r[2] = (unsigned)&t0; forward_call(dv, 64, 2, r); if (pre == 6) { r[1] = 0; r[2] = 0; forward_call(dv, 65, 2, r); } r[1] = 0; r[2] = (unsigned)t0; forward_call(dv, 65, 2, r); if (t0) RVCALL(t0, 2, unsigned (__stdcall *)(void *))(t0); }
            if (pre == 5) { float wm[16]; r[1] = 256; r[2] = (unsigned)wm; forward_call(dv, 45, 2, r); r[1] = 256; r[2] = (unsigned)wm; forward_call(dv, 44, 2, r); }
            if (pre == 8) { unsigned vp[6]; r[1] = (unsigned)vp; forward_call(dv, 48, 1, r); r[1] = (unsigned)vp; forward_call(dv, 47, 1, r); }
            } rsn = 0;
        }
        void *gtx = 0, *otx = 0; if (rsn == 0xFFFF) { r[1] = 0; r[2] = (unsigned)&otx; forward_call(dv, 64, 2, r); r[1] = 512; r[2] = 512; r[3] = 1; r[4] = 0; r[5] = 21; r[6] = 1; r[7] = (unsigned)&gtx; r[8] = 0; if (forward_call(dv, 23, 8, r) == 0 && gtx) { unsigned lr3[2]; if (RVCALL(gtx, 19, long (__stdcall *)(void *, unsigned, void *, void *, unsigned))(gtx, 0, lr3, 0, 0) == 0) { for (int y = 0; y < 512; y++) { unsigned *row = (unsigned *)((unsigned char *)lr3[1] + y * (int)lr3[0]); for (int x = 0; x < 512; x++) row[x] = 0xFF000000u | ((x >> 1) << 16) | ((y >> 1) << 8) | 0x80; } RVCALL(gtx, 20, long (__stdcall *)(void *, unsigned))(gtx, 0); } r[1] = 0; r[2] = (unsigned)gtx; forward_call(dv, 65, 2, r); } rsn = 0; }
        unsigned oldv = 0; if (rsn) { r[1] = rsn; r[2] = (unsigned)&oldv; forward_call(dv, 58, 2, r); r[1] = rsn; r[2] = rsv; forward_call(dv, 57, 2, r); }
        r[1] = a[1]; r[2] = a[2]; r[3] = a[3]; r[4] = a[4]; r[5] = a[5]; r[6] = a[6]; forward_call(dv, 82, 6, r);
        if (rsn) { r[1] = rsn; r[2] = oldv; forward_call(dv, 57, 2, r); }
        if (gtx) { r[1] = 0; r[2] = (unsigned)otx; forward_call(dv, 65, 2, r); RVCALL(gtx, 2, unsigned (__stdcall *)(void *))(gtx); if (otx) RVCALL(otx, 2, unsigned (__stdcall *)(void *))(otx); }
        void *sys = 0; r[1] = desc[6]; r[2] = desc[7]; r[3] = desc[0]; r[4] = 2; r[5] = (unsigned)&sys; r[6] = 0;
        if (forward_call(dv, 36, 6, r) == 0 && sys) { r[1] = (unsigned)sc; r[2] = (unsigned)sys; if (forward_call(dv, 32, 2, r) == 0) { unsigned lr[2]; if (RVCALL(sys, 13, long (__stdcall *)(void *, void *, void *, unsigned))(sys, lr, 0, 0x10) == 0) {
            char path[MAX_PATH]; sprintf(path, "%s_replay%s.bmp", g_dd, tag); write_bmp(path, desc[6], desc[7], (const unsigned char *)lr[1], (int)lr[0]); RVCALL(sys, 14, long (__stdcall *)(void *))(sys); } }
            RVCALL(sys, 2, unsigned (__stdcall *)(void *))(sys); }
        r[1] = 0; r[2] = (unsigned)orig; forward_call(dv, 37, 2, r);
        dd_put(g_dd, "after-replay:\n", 14); dd_fullstate();
        RVCALL(sc, 2, unsigned (__stdcall *)(void *))(sc);
    }
    RVCALL(orig, 2, unsigned (__stdcall *)(void *))(orig);
}
static void dd_replay_up(unsigned *a) {      // same draw through DrawIndexedPrimitiveUP from copies of the bound vertex/index data
    void *dv = g_realDev, *orig = 0, *vb = 0, *ib = 0; unsigned r[12], off = 0, stride = 0; r[1] = 0; r[2] = (unsigned)&orig; if (forward_call(dv, 38, 2, r) != 0 || !orig) return;
    unsigned desc[8]; RVCALL(orig, 12, long (__stdcall *)(void *, void *))(orig, desc);
    r[1] = 0; r[2] = (unsigned)&vb; r[3] = (unsigned)&off; r[4] = (unsigned)&stride; forward_call(dv, 101, 4, r); r[1] = (unsigned)&ib; forward_call(dv, 105, 1, r);
    static unsigned char vtx[4096]; static unsigned short idx[64]; int ok = 0; unsigned nv = a[4], ni = a[6] * 3;
    if (vb && ib && nv * stride <= sizeof vtx && ni <= 64) {
        void *pd = 0; if (RVCALL(vb, 11, long (__stdcall *)(void *, unsigned, unsigned, void **, unsigned))(vb, off + (a[2] + a[3]) * stride, nv * stride, &pd, 0x10) == 0 && pd) { memcpy(vtx, pd, nv * stride); RVCALL(vb, 12, long (__stdcall *)(void *))(vb); ok++; }
        pd = 0; if (RVCALL(ib, 11, long (__stdcall *)(void *, unsigned, unsigned, void **, unsigned))(ib, a[5] * 2, ni * 2, &pd, 0x10) == 0 && pd) { memcpy(idx, pd, ni * 2); RVCALL(ib, 12, long (__stdcall *)(void *))(ib); ok++; }
    }
    char l[300]; int n = sprintf(l, "# REPLAY_UP ok=%d idx:", ok); for (unsigned i = 0; i < ni && i < 12; i++) n += sprintf(l + n, " %u", idx[i]); l[n++] = 10; dd_put(g_dd, l, n);
    void *sc = 0; r[1] = desc[6]; r[2] = desc[7]; r[3] = desc[0]; r[4] = 0; r[5] = 0; r[6] = 0; r[7] = (unsigned)&sc; r[8] = 0;
    if (ok == 2 && forward_call(dv, 28, 8, r) == 0 && sc) {
        r[1] = 0; r[2] = (unsigned)sc; forward_call(dv, 37, 2, r);
        r[1] = 0; r[2] = 0; r[3] = 1; r[4] = 0xFF000000; r[5] = 0x3F800000; r[6] = 0; forward_call(dv, 43, 6, r);
        r[1] = a[1]; r[2] = 0; r[3] = nv; r[4] = a[6]; r[5] = (unsigned)idx; r[6] = 101; r[7] = (unsigned)vtx; r[8] = stride; forward_call(dv, 84, 8, r);
        void *sys = 0; r[1] = desc[6]; r[2] = desc[7]; r[3] = desc[0]; r[4] = 2; r[5] = (unsigned)&sys; r[6] = 0;
        if (forward_call(dv, 36, 6, r) == 0 && sys) { r[1] = (unsigned)sc; r[2] = (unsigned)sys; if (forward_call(dv, 32, 2, r) == 0) { unsigned lr[2]; if (RVCALL(sys, 13, long (__stdcall *)(void *, void *, void *, unsigned))(sys, lr, 0, 0x10) == 0) {
            char path[MAX_PATH]; sprintf(path, "%s_replay_UP.bmp", g_dd); write_bmp(path, desc[6], desc[7], (const unsigned char *)lr[1], (int)lr[0]); RVCALL(sys, 14, long (__stdcall *)(void *))(sys); } }
            RVCALL(sys, 2, unsigned (__stdcall *)(void *))(sys); }
        r[1] = 0; r[2] = (unsigned)orig; forward_call(dv, 37, 2, r); RVCALL(sc, 2, unsigned (__stdcall *)(void *))(sc);
    }
    r[1] = 0; r[2] = (unsigned)vb; r[3] = off; r[4] = stride; forward_call(dv, 100, 4, r); r[1] = (unsigned)ib; forward_call(dv, 104, 1, r);      // UP draws unbind stream 0 and the indices
    if (vb) RVCALL(vb, 2, unsigned (__stdcall *)(void *))(vb); if (ib) RVCALL(ib, 2, unsigned (__stdcall *)(void *))(ib); RVCALL(orig, 2, unsigned (__stdcall *)(void *))(orig);
}
static void dd_replay_exp(unsigned *a) {      // draw the bound quad (UP copy, gradient texture) under variations of the matrices / vertex data, report red (=u) at row 200
    void *dv = g_realDev, *orig = 0, *vb = 0, *ib = 0; unsigned r[12], off = 0, stride = 0; r[1] = 0; r[2] = (unsigned)&orig; if (forward_call(dv, 38, 2, r) != 0 || !orig) return;
    unsigned desc[8]; RVCALL(orig, 12, long (__stdcall *)(void *, void *))(orig, desc);
    r[1] = 0; r[2] = (unsigned)&vb; r[3] = (unsigned)&off; r[4] = (unsigned)&stride; forward_call(dv, 101, 4, r); r[1] = (unsigned)&ib; forward_call(dv, 105, 1, r);
    static unsigned char vtx[4096]; static unsigned short idx[64]; int ok = 0; unsigned nv = a[4], ni = a[6] * 3; char l[600]; int n;
    if (vb && ib && nv * stride <= sizeof vtx && ni <= 64) {
        void *pd = 0; if (RVCALL(vb, 11, long (__stdcall *)(void *, unsigned, unsigned, void **, unsigned))(vb, off + (a[2] + a[3]) * stride, nv * stride, &pd, 0x10) == 0 && pd) { memcpy(vtx, pd, nv * stride); RVCALL(vb, 12, long (__stdcall *)(void *))(vb); ok++; }
        pd = 0; if (RVCALL(ib, 11, long (__stdcall *)(void *, unsigned, unsigned, void **, unsigned))(ib, a[5] * 2, ni * 2, &pd, 0x10) == 0 && pd) { memcpy(idx, pd, ni * 2); RVCALL(ib, 12, long (__stdcall *)(void *))(ib); ok++; }
    }
    float wm[16], vm[16], pm[16]; typedef long (__stdcall *GT)(void *, unsigned, void *); RVCALL(dv, 45, GT)(dv, 256, wm); RVCALL(dv, 45, GT)(dv, 2, vm); RVCALL(dv, 45, GT)(dv, 3, pm);
    n = sprintf(l, "# EXP ok=%d stride %u\n# EXP vtx:", ok, stride); for (unsigned i = 0; i < nv; i++) { float *f = (float *)(vtx + i * stride); n += sprintf(l + n, " (%.9g %.9g %.9g %.9g %.9g)", f[0], f[1], f[2], f[3], f[4]); }
    n += sprintf(l + n, "\n# EXP world:"); for (int i = 0; i < 16; i++) n += sprintf(l + n, " %.9g", wm[i]); n += sprintf(l + n, "\n# EXP view:"); for (int i = 0; i < 16; i++) n += sprintf(l + n, " %.9g", vm[i]); n += sprintf(l + n, "\n# EXP proj:"); for (int i = 0; i < 16; i++) n += sprintf(l + n, " %.9g", pm[i]); l[n++] = 10; dd_put(g_dd, l, n);
    if (ok == 2) for (int mode = 0; mode < 4; mode++) {
        void *gtx = 0, *otx = 0; r[1] = 0; r[2] = (unsigned)&otx; forward_call(dv, 64, 2, r);
        r[1] = 512; r[2] = 512; r[3] = 1; r[4] = 0; r[5] = 21; r[6] = 1; r[7] = (unsigned)&gtx; r[8] = 0; if (forward_call(dv, 23, 8, r) == 0 && gtx) { unsigned lr3[2]; if (RVCALL(gtx, 19, long (__stdcall *)(void *, unsigned, void *, void *, unsigned))(gtx, 0, lr3, 0, 0) == 0) { for (int y = 0; y < 512; y++) { unsigned *row = (unsigned *)((unsigned char *)lr3[1] + y * (int)lr3[0]); for (int x = 0; x < 512; x++) row[x] = 0xFF000000u | ((x >> 1) << 16) | ((y >> 1) << 8) | 0x80; } RVCALL(gtx, 20, long (__stdcall *)(void *, unsigned))(gtx, 0); } r[1] = 0; r[2] = (unsigned)gtx; forward_call(dv, 65, 2, r); }
        unsigned char v2[4096]; memcpy(v2, vtx, sizeof vtx); float w2[16]; memcpy(w2, wm, 64);
        if (mode == 1) { for (unsigned i = 0; i < nv; i++) { float *f = (float *)(v2 + i * stride); f[0] += w2[12]; f[1] += w2[13]; f[2] += w2[14]; } memset(w2, 0, 64); w2[0] = w2[5] = w2[10] = w2[15] = 1; r[1] = 256; r[2] = (unsigned)w2; forward_call(dv, 44, 2, r); }
        if (mode == 2) { float p2[16]; memcpy(p2, pm, 64); r[1] = 3; r[2] = (unsigned)p2; forward_call(dv, 44, 2, r); }
        if (mode == 3) { memset(w2, 0, 64); w2[0] = w2[5] = w2[10] = w2[15] = 1; r[1] = 256; r[2] = (unsigned)w2; forward_call(dv, 44, 2, r); for (unsigned i = 0; i < nv; i++) { float *f = (float *)(v2 + i * stride); f[0] += wm[12]; f[1] += wm[13]; f[2] += wm[14]; } }
        void *sc = 0; r[1] = desc[6]; r[2] = desc[7]; r[3] = desc[0]; r[4] = 0; r[5] = 0; r[6] = 0; r[7] = (unsigned)&sc; r[8] = 0;
        if (forward_call(dv, 28, 8, r) == 0 && sc) {
            r[1] = 0; r[2] = (unsigned)sc; forward_call(dv, 37, 2, r); r[1] = 0; r[2] = 0; r[3] = 1; r[4] = 0xFF000000; r[5] = 0x3F800000; r[6] = 0; forward_call(dv, 43, 6, r);
            r[1] = a[1]; r[2] = 0; r[3] = nv; r[4] = a[6]; r[5] = (unsigned)idx; r[6] = 101; r[7] = (unsigned)v2; r[8] = stride; forward_call(dv, 84, 8, r);
            void *sys = 0; r[1] = desc[6]; r[2] = desc[7]; r[3] = desc[0]; r[4] = 2; r[5] = (unsigned)&sys; r[6] = 0;
            if (forward_call(dv, 36, 6, r) == 0 && sys) { r[1] = (unsigned)sc; r[2] = (unsigned)sys; if (forward_call(dv, 32, 2, r) == 0) { unsigned lr[2]; if (RVCALL(sys, 13, long (__stdcall *)(void *, void *, void *, unsigned))(sys, lr, 0, 0x10) == 0) {
                unsigned *row = (unsigned *)((unsigned char *)lr[1] + 200 * (int)lr[0]); n = sprintf(l, "# EXP mode %d red at x:", mode); static const int xs[] = { 0, 1, 16, 17, 18, 19, 320, 639 }; for (int i = 0; i < 8; i++) n += sprintf(l + n, " %d=%u", xs[i], (row[xs[i]] >> 16) & 255); l[n++] = 10; dd_put(g_dd, l, n);
                RVCALL(sys, 14, long (__stdcall *)(void *))(sys); } } RVCALL(sys, 2, unsigned (__stdcall *)(void *))(sys); }
            r[1] = 0; r[2] = (unsigned)orig; forward_call(dv, 37, 2, r); RVCALL(sc, 2, unsigned (__stdcall *)(void *))(sc);
        }
        r[1] = 0; r[2] = (unsigned)otx; forward_call(dv, 65, 2, r); if (gtx) RVCALL(gtx, 2, unsigned (__stdcall *)(void *))(gtx); if (otx) RVCALL(otx, 2, unsigned (__stdcall *)(void *))(otx);
        r[1] = 256; r[2] = (unsigned)wm; forward_call(dv, 44, 2, r); r[1] = 3; r[2] = (unsigned)pm; forward_call(dv, 44, 2, r);
    }
    r[1] = 0; r[2] = (unsigned)vb; r[3] = off; r[4] = stride; forward_call(dv, 100, 4, r); r[1] = (unsigned)ib; forward_call(dv, 104, 1, r);      // UP draws unbind stream 0 and the indices
    if (vb) RVCALL(vb, 2, unsigned (__stdcall *)(void *))(vb); if (ib) RVCALL(ib, 2, unsigned (__stdcall *)(void *))(ib); RVCALL(orig, 2, unsigned (__stdcall *)(void *))(orig);
}
static void dd_replay_matrix(unsigned *a) {      // texture {gradient, game} x path {UP, game VB/IB, own VB/IB base 0, own VB/IB base 8}: brightness/red profile at row 200
    void *dv = g_realDev, *orig = 0, *vb = 0, *ib = 0; unsigned r[12], off = 0, stride = 0; r[1] = 0; r[2] = (unsigned)&orig; if (forward_call(dv, 38, 2, r) != 0 || !orig) return;
    unsigned desc[8]; RVCALL(orig, 12, long (__stdcall *)(void *, void *))(orig, desc);
    r[1] = 0; r[2] = (unsigned)&vb; r[3] = (unsigned)&off; r[4] = (unsigned)&stride; forward_call(dv, 101, 4, r); r[1] = (unsigned)&ib; forward_call(dv, 105, 1, r);
    static unsigned char vtx[4096]; static unsigned short idx[64]; int ok = 0; unsigned nv = a[4], ni = a[6] * 3; char l[400]; int n;
    if (vb && ib && nv * stride <= 2048 && ni <= 64) {
        void *pd = 0; if (RVCALL(vb, 11, long (__stdcall *)(void *, unsigned, unsigned, void **, unsigned))(vb, off + (a[2] + a[3]) * stride, nv * stride, &pd, 0x10) == 0 && pd) { memcpy(vtx, pd, nv * stride); RVCALL(vb, 12, long (__stdcall *)(void *))(vb); ok++; }
        pd = 0; if (RVCALL(ib, 11, long (__stdcall *)(void *, unsigned, unsigned, void **, unsigned))(ib, a[5] * 2, ni * 2, &pd, 0x10) == 0 && pd) { memcpy(idx, pd, ni * 2); RVCALL(ib, 12, long (__stdcall *)(void *))(ib); ok++; }
    }
    void *gametx = 0; r[1] = 0; r[2] = (unsigned)&gametx; forward_call(dv, 64, 2, r);
    void *gtx = 0; r[1] = 512; r[2] = 512; r[3] = 1; r[4] = 0; r[5] = 21; r[6] = 1; r[7] = (unsigned)&gtx; r[8] = 0; if (forward_call(dv, 23, 8, r) == 0 && gtx) { unsigned lr3[2]; if (RVCALL(gtx, 19, long (__stdcall *)(void *, unsigned, void *, void *, unsigned))(gtx, 0, lr3, 0, 0) == 0) { for (int y = 0; y < 512; y++) { unsigned *row = (unsigned *)((unsigned char *)lr3[1] + y * (int)lr3[0]); for (int x = 0; x < 512; x++) row[x] = 0xFF000000u | ((x >> 1) << 16) | ((y >> 1) << 8) | 0x80; } RVCALL(gtx, 20, long (__stdcall *)(void *, unsigned))(gtx, 0); } }
    // own VB (16 vertices: base 8 holds the quad) and IB
    void *ovb = 0, *oib = 0; r[1] = 16 * stride; r[2] = 0; r[3] = 0; r[4] = 1; r[5] = (unsigned)&ovb; r[6] = 0; forward_call(dv, 26, 6, r); r[1] = 12; r[2] = 0; r[3] = 101; r[4] = 1; r[5] = (unsigned)&oib; r[6] = 0; forward_call(dv, 27, 6, r);
    if (ok == 2 && ovb && oib) { void *pd = 0; if (RVCALL(ovb, 11, long (__stdcall *)(void *, unsigned, unsigned, void **, unsigned))(ovb, 0, 16 * stride, &pd, 0) == 0 && pd) { memset(pd, 0, 16 * stride); memcpy((char *)pd + 8 * stride, vtx, nv * stride); memcpy((char *)pd, vtx, nv * stride); RVCALL(ovb, 12, long (__stdcall *)(void *))(ovb); }
        pd = 0; if (RVCALL(oib, 11, long (__stdcall *)(void *, unsigned, unsigned, void **, unsigned))(oib, 0, 12, &pd, 0) == 0 && pd) { memcpy(pd, idx, 12); RVCALL(oib, 12, long (__stdcall *)(void *))(oib); } }
    for (int tx = 0; tx < 2 && ok == 2 && ovb && oib; tx++) for (int path = 0; path < 4; path++) {
        r[1] = 0; r[2] = (unsigned)(tx ? gametx : gtx); forward_call(dv, 65, 2, r);
        void *sc = 0; r[1] = desc[6]; r[2] = desc[7]; r[3] = desc[0]; r[4] = 0; r[5] = 0; r[6] = 0; r[7] = (unsigned)&sc; r[8] = 0;
        if (forward_call(dv, 28, 8, r) != 0 || !sc) continue;
        r[1] = 0; r[2] = (unsigned)sc; forward_call(dv, 37, 2, r); r[1] = 0; r[2] = 0; r[3] = 1; r[4] = 0xFF000000; r[5] = 0x3F800000; r[6] = 0; forward_call(dv, 43, 6, r);
        if (path == 0) { r[1] = a[1]; r[2] = 0; r[3] = nv; r[4] = a[6]; r[5] = (unsigned)idx; r[6] = 101; r[7] = (unsigned)vtx; r[8] = stride; forward_call(dv, 84, 8, r); }
        else if (path == 1) { r[1] = 0; r[2] = (unsigned)vb; r[3] = off; r[4] = stride; forward_call(dv, 100, 4, r); r[1] = (unsigned)ib; forward_call(dv, 104, 1, r); r[1] = a[1]; r[2] = a[2]; r[3] = a[3]; r[4] = a[4]; r[5] = a[5]; r[6] = a[6]; forward_call(dv, 82, 6, r); }
        else { r[1] = 0; r[2] = (unsigned)ovb; r[3] = 0; r[4] = stride; forward_call(dv, 100, 4, r); r[1] = (unsigned)oib; forward_call(dv, 104, 1, r); r[1] = a[1]; r[2] = path == 3 ? 8 : 0; r[3] = 0; r[4] = nv; r[5] = 0; r[6] = a[6]; forward_call(dv, 82, 6, r); }
        void *sys = 0; r[1] = desc[6]; r[2] = desc[7]; r[3] = desc[0]; r[4] = 2; r[5] = (unsigned)&sys; r[6] = 0;
        if (forward_call(dv, 36, 6, r) == 0 && sys) { r[1] = (unsigned)sc; r[2] = (unsigned)sys; if (forward_call(dv, 32, 2, r) == 0) { unsigned lr[2]; if (RVCALL(sys, 13, long (__stdcall *)(void *, void *, void *, unsigned))(sys, lr, 0, 0x10) == 0) {
            if (tx == 1) { char pth[MAX_PATH]; sprintf(pth, "%s_matrix_p%d.bmp", g_dd, path); write_bmp(pth, desc[6], desc[7], (const unsigned char *)lr[1], (int)lr[0]); }
            unsigned char *row = (unsigned char *)lr[1] + 200 * (int)lr[0]; static const int xs[] = { 0, 8, 16, 17, 18, 19, 320, 639 }; static const char *pn[] = { "UP", "gameVB", "ownVB base0", "ownVB base8" };
            n = sprintf(l, "# MATRIX tex=%s path=%s %s at x:", tx ? "game" : "gradient", pn[path], tx ? "bright" : "red"); for (int i = 0; i < 8; i++) { unsigned char *px = row + xs[i] * 4; n += sprintf(l + n, " %d=%u", xs[i], tx ? (px[0] + px[1] + px[2]) / 3 : px[2]); } l[n++] = 10; dd_put(g_dd, l, n);
            RVCALL(sys, 14, long (__stdcall *)(void *))(sys); } } RVCALL(sys, 2, unsigned (__stdcall *)(void *))(sys); }
        r[1] = 0; r[2] = (unsigned)orig; forward_call(dv, 37, 2, r); RVCALL(sc, 2, unsigned (__stdcall *)(void *))(sc);
    }
    r[1] = 0; r[2] = (unsigned)gametx; forward_call(dv, 65, 2, r); r[1] = 0; r[2] = (unsigned)vb; r[3] = off; r[4] = stride; forward_call(dv, 100, 4, r); r[1] = (unsigned)ib; forward_call(dv, 104, 1, r);
    if (gtx) RVCALL(gtx, 2, unsigned (__stdcall *)(void *))(gtx); if (gametx) RVCALL(gametx, 2, unsigned (__stdcall *)(void *))(gametx); if (ovb) RVCALL(ovb, 2, unsigned (__stdcall *)(void *))(ovb); if (oib) RVCALL(oib, 2, unsigned (__stdcall *)(void *))(oib);
    if (vb) RVCALL(vb, 2, unsigned (__stdcall *)(void *))(vb); if (ib) RVCALL(ib, 2, unsigned (__stdcall *)(void *))(ib); RVCALL(orig, 2, unsigned (__stdcall *)(void *))(orig);
}
static void dd_dump_rt(unsigned frame) {      // OBLIVION_D3D_DRAWDUMP_VTX=2: every render target >= 256 wide, as BMP <dd>_f<frame>_<seq>_<w>x<h>_fmt<fmt>.bmp, at each EndScene of a shot frame
    void *rt = 0; typedef long (__stdcall *GRT)(void *, unsigned, void **); if (RVCALL(g_realDev, 38, GRT)(g_realDev, 0, &rt) != 0 || !rt) return;
    unsigned desc[8]; RVCALL(rt, 12, long (__stdcall *)(void *, void *))(rt, desc);
    if ((desc[0] == 22 || desc[0] == 21 || desc[0] == 113) && desc[6] >= 256) {
        void *sys = 0; long hr = RVCALL(g_realDev, 36, long (__stdcall *)(void *, unsigned, unsigned, unsigned, unsigned, void **, void *))(g_realDev, desc[6], desc[7], desc[0], 2, &sys, 0);
        if (hr == 0 && sys) { if (RVCALL(g_realDev, 32, long (__stdcall *)(void *, void *, void *))(g_realDev, rt, sys) == 0) { unsigned lr[2]; if (RVCALL(sys, 13, long (__stdcall *)(void *, void *, void *, unsigned))(sys, lr, 0, 0x10) == 0) {
            char path[MAX_PATH]; sprintf(path, "%s_f%u_%02d_%ux%u_fmt%u.bmp", g_dd, frame, g_ddSeq++, desc[6], desc[7], desc[0]);
            if (desc[0] == 113) { unsigned char *tmp = (unsigned char *)HeapAlloc(g_heap, 0, desc[6] * desc[7] * 4); for (unsigned y = 0; y < desc[7]; y++) for (unsigned x = 0; x < desc[6]; x++) { unsigned short *h = (unsigned short *)((unsigned char *)lr[1] + y * (int)lr[0] + x * 8); for (int c = 0; c < 3; c++) { float f = dd_half(h[c]); if (f < 0) f = 0; if (f > 1) f = 1; tmp[(y * desc[6] + x) * 4 + (2 - c)] = (unsigned char)(f * 255.f); } } write_bmp(path, desc[6], desc[7], tmp, desc[6] * 4); HeapFree(g_heap, 0, tmp); }
            else write_bmp(path, desc[6], desc[7], (const unsigned char *)lr[1], (int)lr[0]);
            RVCALL(sys, 14, long (__stdcall *)(void *))(sys); } } RVCALL(sys, 2, unsigned (__stdcall *)(void *))(sys); }
    }
    RVCALL(rt, 2, unsigned (__stdcall *)(void *))(rt);
}
static char g_hl[MAX_PATH]; static unsigned g_hlPS = 0, g_hlVS = 0, g_hlFVF = 0, g_hlVB = 0, g_hlIB = 0, g_hlTex0 = 0; static int g_hlN = 0; static int g_ffdup = 1; static unsigned g_ffPS = 0, g_ffF = 0, g_ffDropped = 0; static unsigned long long g_ffCur[256], g_ffPrev[256]; static int g_ffNCur = 0, g_ffNPrev = 0; static unsigned g_hlSkip = 0; static unsigned g_hlLastF = 0;
static int g_selftest = 0; static int g_rebind = 0; static unsigned g_rbTex[8], g_rbVb[4], g_rbOff[4], g_rbStr[4], g_rbIb = 0;
static void st_scan(void *surf, unsigned w, unsigned h, unsigned fmt, const char *what) {      // read a render target and report the red rectangle extents on rows 150 and 20
    void *sys = 0; long hr = RVCALL(g_realDev, 36, long (__stdcall *)(void *, unsigned, unsigned, unsigned, unsigned, void **, void *))(g_realDev, w, h, fmt, 2, &sys, 0); char l[300]; int n;
    if (hr || !sys) { n = sprintf(l, "# SELFTEST %s: sysmem create failed %08X\n", what, (unsigned)hr); dd_put(g_dd, l, n); return; }
    hr = RVCALL(g_realDev, 32, long (__stdcall *)(void *, void *, void *))(g_realDev, surf, sys);
    if (hr == 0) { unsigned lr[2]; if (RVCALL(sys, 13, long (__stdcall *)(void *, void *, void *, unsigned))(sys, lr, 0, 0x10) == 0) {
        int rows[2] = { 150, 300 }; for (int k = 0; k < 2; k++) { unsigned *row = (unsigned *)((unsigned char *)lr[1] + rows[k] * (int)lr[0]); int x0 = -1, x1 = -1; for (unsigned x = 0; x < w; x++) if ((row[x] & 0xFFFFFF) == 0xFF0000) { if (x0 < 0) x0 = x; x1 = x; }
            n = sprintf(l, "# SELFTEST %s %ux%u fmt %u pitch %d row %d: red x %d..%d (expect 100..299)\n", what, w, h, fmt, (int)lr[0], rows[k], x0, x1); dd_put(g_dd, l, n); }
        RVCALL(sys, 14, long (__stdcall *)(void *))(sys); } }
    RVCALL(sys, 2, unsigned (__stdcall *)(void *))(sys);
}
static void st_draw(void) {
    typedef long (__stdcall *R)(void *, unsigned, unsigned); void *dv = g_realDev; unsigned a[10];
    a[1] = 0; forward_call(dv, 107, 1, a); forward_call(dv, 92, 1, a);          // no shaders
    a[1] = 0; a[2] = 0; forward_call(dv, 65, 2, a);                           // no texture
    static const unsigned rs[][2] = { {7, 0}, {137, 0}, {27, 0}, {22, 1}, {174, 0}, {28, 0}, {168, 15}, {15, 0}, {14, 0}, {8, 3} };
    for (int i = 0; i < 10; i++) { a[1] = rs[i][0]; a[2] = rs[i][1]; forward_call(dv, 57, 2, a); }
    a[1] = 0; a[2] = 1; a[3] = 2; forward_call(dv, 67, 3, a); a[1] = 0; a[2] = 2; a[3] = 0; forward_call(dv, 67, 3, a);
    a[1] = 0x44; forward_call(dv, 89, 1, a);
    float v[4][5]; unsigned *vu = (unsigned *)v; float xs[2] = { 99.5f, 299.5f }, ys[2] = { 99.5f, 199.5f };
    for (int i = 0; i < 4; i++) { v[i][0] = xs[i & 1]; v[i][1] = ys[i >> 1]; v[i][2] = 0.5f; v[i][3] = 1.f; vu[i * 5 + 4] = 0xFFFF0000; }
    a[1] = 5; a[2] = 2; a[3] = (unsigned)v; a[4] = 20; forward_call(dv, 83, 4, a);
    // second rectangle on row 20: 100..299, y 10..30
    ys[0] = 9.5f; ys[1] = 29.5f; for (int i = 0; i < 4; i++) { v[i][1] = ys[i >> 1]; }
    a[1] = 5; a[2] = 2; a[3] = (unsigned)v; a[4] = 20; forward_call(dv, 83, 4, a);
}
static void st_draw3d(void) {      // the game's menu camera: untransformed XYZ|DIFFUSE rectangle x -320..0, z -240..0 at y 833.408 (expect red x 160..319, rows 240..359)
    void *dv = g_realDev; unsigned a[20]; float m[16];
    static const unsigned rs[][2] = { {7, 0}, {137, 0}, {27, 0}, {22, 1}, {174, 0}, {28, 0}, {168, 15}, {15, 0}, {14, 0}, {8, 3} };
    a[1] = 0; forward_call(dv, 107, 1, a); forward_call(dv, 92, 1, a); a[1] = 0; a[2] = 0; forward_call(dv, 65, 2, a);
    for (int i = 0; i < 10; i++) { a[1] = rs[i][0]; a[2] = rs[i][1]; forward_call(dv, 57, 2, a); }
    a[1] = 0; a[2] = 1; a[3] = 2; forward_call(dv, 67, 3, a); a[1] = 0; a[2] = 2; a[3] = 0; forward_call(dv, 67, 3, a);
    memset(m, 0, 64); m[0] = m[5] = m[10] = m[15] = 1; a[1] = 256; a[2] = (unsigned)m; forward_call(dv, 44, 2, a);
    memset(m, 0, 64); m[0] = 1; m[6] = 1; m[9] = 1; m[15] = 1; a[1] = 2; a[2] = (unsigned)m; forward_call(dv, 44, 2, a);
    memset(m, 0, 64); m[0] = 1.30323f; m[5] = 1.73763f; m[10] = 1.00049f; m[11] = 1.f; m[14] = -10.0049f; a[1] = 3; a[2] = (unsigned)m; forward_call(dv, 44, 2, a);
    a[1] = 0x42; forward_call(dv, 89, 1, a);
    float v[4][4]; unsigned *vu = (unsigned *)v; float xs[2] = { -320.f, 0.f }, zs[2] = { 0.f, -240.f };
    for (int i = 0; i < 4; i++) { v[i][0] = xs[i & 1]; v[i][1] = 833.408f; v[i][2] = zs[i >> 1]; vu[i * 4 + 3] = 0xFFFF0000; }
    a[1] = 5; a[2] = 2; a[3] = (unsigned)v; a[4] = 16; forward_call(dv, 83, 4, a);
}
static void st_tex(void *bb, unsigned bw, unsigned bh, unsigned bf, int wrapmode) {      // textured full-screen quad through the game's menu camera: texture red = u*255 (512 wide), report the red value at several screen columns
    void *dv = g_realDev; unsigned a[20]; float m[16]; char l[400]; int n; void *tx = 0;
    a[1] = 512; a[2] = 512; a[3] = 1; a[4] = 0; a[5] = 21; a[6] = 1; a[7] = (unsigned)&tx; a[8] = 0; long hr = forward_call(dv, 23, 8, a);
    if (hr || !tx) { n = sprintf(l, "# SELFTEST CreateTexture failed %08X\n", (unsigned)hr); dd_put(g_dd, l, n); return; }
    unsigned lr[2]; if (RVCALL(tx, 19, long (__stdcall *)(void *, unsigned, void *, void *, unsigned))(tx, 0, lr, 0, 0) == 0) {
        for (int y = 0; y < 512; y++) { unsigned *row = (unsigned *)((unsigned char *)lr[1] + y * (int)lr[0]); for (int x = 0; x < 512; x++) row[x] = 0xFF000000u | ((x >> 1) << 16) | ((y >> 1) << 8); }
        RVCALL(tx, 20, long (__stdcall *)(void *, unsigned))(tx, 0); }
    static const unsigned rs[][2] = { {7, 0}, {137, 0}, {27, 0}, {22, 1}, {174, 0}, {28, 0}, {168, 15}, {15, 0}, {14, 0}, {8, 3} };
    a[1] = 0; forward_call(dv, 107, 1, a); forward_call(dv, 92, 1, a);
    for (int i = 0; i < 10; i++) { a[1] = rs[i][0]; a[2] = rs[i][1]; forward_call(dv, 57, 2, a); }
    a[1] = 0; a[2] = 1; a[3] = 2; forward_call(dv, 67, 3, a); a[1] = 0; a[2] = 2; a[3] = 2; forward_call(dv, 67, 3, a);
    for (int s = 1; s <= 3; s++) { a[1] = 0; a[2] = s; a[3] = wrapmode ? 1 : 3; forward_call(dv, 69, 3, a); } a[1] = 0; a[2] = 5; a[3] = 1; forward_call(dv, 69, 3, a); a[1] = 0; a[2] = 6; a[3] = 1; forward_call(dv, 69, 3, a);
    a[1] = 0; a[2] = (unsigned)tx; forward_call(dv, 65, 2, a);
    memset(m, 0, 64); m[0] = m[5] = m[10] = m[15] = 1; a[1] = 256; a[2] = (unsigned)m; forward_call(dv, 44, 2, a);
    memset(m, 0, 64); m[0] = 1; m[6] = 1; m[9] = 1; m[15] = 1; a[1] = 2; a[2] = (unsigned)m; forward_call(dv, 44, 2, a);
    memset(m, 0, 64); m[0] = 1.30323f; m[5] = 1.73763f; m[10] = 1.00049f; m[11] = 1.f; m[14] = -10.0049f; a[1] = 3; a[2] = (unsigned)m; forward_call(dv, 44, 2, a);
    a[1] = 0x102; forward_call(dv, 89, 1, a);
    float v[4][5]; float xs[2] = { -640.f, 640.f }, zs[2] = { 480.f, -480.f };
    for (int i = 0; i < 4; i++) { v[i][0] = xs[i & 1]; v[i][1] = 833.408f; v[i][2] = zs[i >> 1]; v[i][3] = (float)(i & 1); v[i][4] = (float)(i >> 1); }
    a[1] = 0; a[2] = 0; a[3] = 1; a[4] = 0xFF000000; a[5] = 0x3F800000; a[6] = 0; forward_call(dv, 43, 6, a);
    forward_call(dv, 41, 0, a); a[1] = 5; a[2] = 2; a[3] = (unsigned)v; a[4] = 20; forward_call(dv, 83, 4, a); forward_call(dv, 42, 0, a);
    a[1] = 0; a[2] = 0; forward_call(dv, 65, 2, a);
    void *sys = 0; a[1] = bw; a[2] = bh; a[3] = bf; a[4] = 2; a[5] = (unsigned)&sys; a[6] = 0; if (forward_call(dv, 36, 6, a) == 0 && sys) {
        a[1] = (unsigned)bb; a[2] = (unsigned)sys; if (forward_call(dv, 32, 2, a) == 0) { unsigned lr2[2]; if (RVCALL(sys, 13, long (__stdcall *)(void *, void *, void *, unsigned))(sys, lr2, 0, 0x10) == 0) {
            unsigned *row = (unsigned *)((unsigned char *)lr2[1] + 200 * (int)lr2[0]); static const int xs2[] = { 0, 1, 10, 16, 17, 18, 19, 20, 320, 621, 622, 638, 639 };
            n = sprintf(l, "# SELFTEST textured quad (u=0 at screen x=-0.26, red=u*255 expect ~0 at x=0 and ~255 at x=639) addr=%s row 200 red at x:", wrapmode ? "WRAP" : "CLAMP"); for (int i = 0; i < 13; i++) n += sprintf(l + n, " %d=%u", xs2[i], (row[xs2[i]] >> 16) & 255); l[n++] = 10; dd_put(g_dd, l, n);
            RVCALL(sys, 14, long (__stdcall *)(void *))(sys); } }
        RVCALL(sys, 2, unsigned (__stdcall *)(void *))(sys); }
    RVCALL(tx, 2, unsigned (__stdcall *)(void *))(tx);
}
static void selftest(unsigned frame) {       // OBLIVION_D3D_SELFTEST=1 (render diagnostics): after the shot, draw a known XYZRHW rectangle into (a) the back buffer (b) fresh 640x480 and 512x512 render targets and report where it lands
    void *bb = 0; typedef long (__stdcall *GetBB)(void *, unsigned, unsigned, unsigned, void **); typedef long (__stdcall *R3)(void *, void *);
    if (RVCALL(g_realDev, 18, GetBB)(g_realDev, 0, 0, 0, &bb) != 0 || !bb) return;
    unsigned desc[8]; RVCALL(bb, 12, long (__stdcall *)(void *, void *))(bb, desc); unsigned a[10]; char l[200]; int n;
    n = sprintf(l, "# SELFTEST frame %u backbuffer %ux%u fmt %u\n", frame, desc[6], desc[7], desc[0]); dd_put(g_dd, l, n);
        a[1] = 0; a[2] = 0; a[3] = 1; a[4] = 0xFF000000; a[5] = 0x3F800000; a[6] = 0; forward_call(g_realDev, 43, 6, a);
    forward_call(g_realDev, 41, 0, a); st_draw(); forward_call(g_realDev, 42, 0, a);
    st_scan(bb, desc[6], desc[7], desc[0], "backbuffer");
    a[1] = 0; a[2] = 0; a[3] = 1; a[4] = 0xFF000000; a[5] = 0x3F800000; a[6] = 0; forward_call(g_realDev, 43, 6, a);
    forward_call(g_realDev, 41, 0, a); st_draw3d(); forward_call(g_realDev, 42, 0, a);
    st_tex(bb, desc[6], desc[7], desc[0], 1); st_tex(bb, desc[6], desc[7], desc[0], 0);
    st_scan(bb, desc[6], desc[7], desc[0], "backbuffer 3D camera (expect x 160..319 on row 300; rows 20/150 empty)");
    static const unsigned sz[2][2] = { {640, 480}, {512, 512} };
    for (int k = 0; k < 2; k++) {
        void *rt = 0; a[1] = sz[k][0]; a[2] = sz[k][1]; a[3] = 21; a[4] = 0; a[5] = 0; a[6] = 0; a[7] = (unsigned)&rt; a[8] = 0; long hr = forward_call(g_realDev, 28, 8, a);
        if (hr || !rt) { n = sprintf(l, "# SELFTEST CreateRenderTarget %ux%u failed %08X\n", sz[k][0], sz[k][1], (unsigned)hr); dd_put(g_dd, l, n); continue; }
        a[1] = 0; a[2] = (unsigned)rt; forward_call(g_realDev, 37, 2, a);
        a[1] = 0; a[2] = 0; a[3] = 1; a[4] = 0xFF000000; a[5] = 0x3F800000; a[6] = 0; forward_call(g_realDev, 43, 6, a);
        forward_call(g_realDev, 41, 0, a); st_draw(); forward_call(g_realDev, 42, 0, a);
        st_scan(rt, sz[k][0], sz[k][1], 21, "offscreen RT");
        a[1] = 0; a[2] = (unsigned)bb; forward_call(g_realDev, 37, 2, a);
        RVCALL(rt, 2, unsigned (__stdcall *)(void *))(rt);
    }
    RVCALL(bb, 2, unsigned (__stdcall *)(void *))(bb);
}
static void dd_state(unsigned *a) {      // full fixed-function state dump for one draw (the hair mesh)
    char l[2048]; int n = 0; typedef long (__stdcall *GRS)(void *, unsigned, unsigned *); void *dv = g_realDev;
    static const unsigned rs[] = { 7, 14, 15, 19, 20, 23, 24, 25, 27, 29, 137, 139, 141, 142, 143, 145, 146, 147, 148, 52, 53, 54, 55, 8, 22, 168 };
    n += sprintf(l + n, "STATE rs:"); for (unsigned i = 0; i < sizeof rs / 4; i++) { unsigned v = 0xDEAD; RVCALL(dv, 58, GRS)(dv, rs[i], &v); n += sprintf(l + n, " %u=%X", rs[i], v); }
    n += sprintf(l + n, "\nSTATE tss0:"); for (unsigned i = 1; i <= 13; i++) { unsigned v = 0xDEAD; RVCALL(dv, 66, long (__stdcall *)(void *, unsigned, unsigned, unsigned *))(dv, 0, i, &v); n += sprintf(l + n, " %u=%X", i, v); }
    n += sprintf(l + n, "\nSTATE tss1:"); for (unsigned i = 1; i <= 6; i++) { unsigned v = 0xDEAD; RVCALL(dv, 66, long (__stdcall *)(void *, unsigned, unsigned, unsigned *))(dv, 1, i, &v); n += sprintf(l + n, " %u=%X", i, v); }
    float mt[17]; memset(mt, 0, sizeof mt); RVCALL(dv, 50, long (__stdcall *)(void *, void *))(dv, mt); n += sprintf(l + n, "\nSTATE material:"); for (int i = 0; i < 17; i++) n += sprintf(l + n, " %g", mt[i]);
    for (unsigned li = 0; li < 6; li++) { unsigned lt[26]; memset(lt, 0, sizeof lt); int en = 0; if (RVCALL(dv, 52, long (__stdcall *)(void *, unsigned, void *))(dv, li, lt) == 0) { RVCALL(dv, 54, long (__stdcall *)(void *, unsigned, int *))(dv, li, &en); float *f = (float *)lt; n += sprintf(l + n, "\nSTATE light%u en=%d type=%u diff %g %g %g amb %g %g %g spec %g %g %g pos %g %g %g", li, en, lt[0], f[1], f[2], f[3], f[5], f[6], f[7], f[9], f[10], f[11], f[13], f[14], f[15]); } }
    void *vb = 0; unsigned off = 0, stride = 0; if (RVCALL(dv, 101, long (__stdcall *)(void *, unsigned, void **, unsigned *, unsigned *))(dv, 0, &vb, &off, &stride) == 0 && vb) {
        void *pd = 0; if (RVCALL(vb, 11, long (__stdcall *)(void *, unsigned, unsigned, void **, unsigned))(vb, 0, stride * 6, &pd, 0x10) == 0 && pd) { n += sprintf(l + n, "\nSTATE vb stride %u:", stride); for (unsigned i = 0; i < stride * 6 / 4; i++) { if (i % (stride / 4) == 0) n += sprintf(l + n, " |"); n += sprintf(l + n, " %08X", ((unsigned *)pd)[i]); } RVCALL(vb, 12, long (__stdcall *)(void *))(vb); }
        else n += sprintf(l + n, "\nSTATE vb lock failed stride %u", stride);
        RVCALL(vb, 2, unsigned (__stdcall *)(void *))(vb);
    }
    l[n++] = 10; dd_put(g_dd, l, n);
}
static void dd_log(MDesc *d, unsigned *a, unsigned ret, bool on) {
    char *b = (char *)HeapAlloc(g_heap, 0, 70000); int n = 0; const char *nm = d->name;
    if (!strcmp(nm, "CreatePixelShader") || !strcmp(nm, "CreateVertexShader")) {
        Obj tmp; memset(&tmp, 0, sizeof tmp); shader_blob(&tmp, (const unsigned *)a[1]); void *po = a[2] ? *(void **)a[2] : 0;
        char p[MAX_PATH]; strcpy(p, g_dd); strcat(p, ".shaders"); n = sprintf(b, "%s %08X len %u :", nm[6] == 'P' ? "PS" : "VS", (unsigned)po, tmp.bloblen);
        for (unsigned i = 0; i + 3 < tmp.bloblen && n < 65000; i += 4) n += sprintf(b + n, " %08X", *(unsigned *)(tmp.blob + i)); b[n++] = '\n'; dd_put(p, b, n); if (tmp.blob) HeapFree(g_heap, 0, tmp.blob); HeapFree(g_heap, 0, b); return;
    }
    if (g_ddVtx >= 2 && !strcmp(nm, "EndScene")) dd_dump_rt(g_frame + 1);
    n = sprintf(b, "F%u %s", g_frame + 1, nm); for (int i = 1; i <= d->nargs && i <= 12; i++) n += sprintf(b + n, " %X", a[i]);
    if (!strcmp(nm, "SetPixelShaderConstantF") || !strcmp(nm, "SetVertexShaderConstantF")) { n += sprintf(b + n, " :"); float *f = (float *)a[2]; for (unsigned i = 0; i < a[3] * 4 && i < 512; i++) n += sprintf(b + n, " %g", f[i]); }
    else if (!strcmp(nm, "SetViewport") && a[1] && readable((void *)a[1], 24)) { n += sprintf(b + n, " : vp"); for (int i = 0; i < 4; i++) n += sprintf(b + n, " %u", ((unsigned *)a[1])[i]); n += sprintf(b + n, " z %g %g", ((float *)a[1])[4], ((float *)a[1])[5]); }
    else if (!strcmp(nm, "GetViewport") && a[1] && readable((void *)a[1], 24)) { n += sprintf(b + n, " : vp"); for (int i = 0; i < 4; i++) n += sprintf(b + n, " %u", ((unsigned *)a[1])[i]); }
    else if (!strcmp(nm, "SetTransform") && a[2] && readable((void *)a[2], 64)) { n += sprintf(b + n, " :"); for (int i = 0; i < 16; i++) n += sprintf(b + n, " %g", ((float *)a[2])[i]); }
    else if (!strcmp(nm, "SetMaterial")) { n += sprintf(b + n, " :"); float *f = (float *)a[1]; for (int i = 0; i < 17; i++) n += sprintf(b + n, " %g", f[i]); }
    else if (!strcmp(nm, "SetTexture") && a[2]) { unsigned ds[8]; memset(ds, 0, sizeof ds); void *tx = (void *)a[2]; unsigned ty = RVCALL(tx, 10, unsigned (__stdcall *)(void *))(tx); n += sprintf(b + n, " : type %u", ty); if (ty == 3) { RVCALL(tx, 17, long (__stdcall *)(void *, unsigned, void *))(tx, 0, ds); n += sprintf(b + n, " fmt %X %ux%u", ds[0], ds[6], ds[7]);
        if (g_ddTexHash) {      // OBLIVION_D3D_DRAWDUMP_TEXHASH=1: FNV of every mip level of the bound 2D texture (read-only lock), to find textures whose CONTENT differs between runs
            unsigned lv = RVCALL(tx, 13, unsigned (__stdcall *)(void *))(tx); unsigned long long hh = 1469598103934665603ULL, h0 = 0; bool okl = true;
            for (unsigned L = 0; L < lv && L < 14; L++) { unsigned ld[8]; memset(ld, 0, sizeof ld); RVCALL(tx, 17, long (__stdcall *)(void *, unsigned, void *))(tx, L, ld); unsigned lr[2]; if (RVCALL(tx, 19, long (__stdcall *)(void *, unsigned, void *, void *, unsigned))(tx, L, lr, 0, 0x10) != 0) { okl = false; break; }
                unsigned rows = (ds[0] == 0x31545844 || ds[0] == 0x33545844 || ds[0] == 0x35545844) ? (ld[7] + 3) / 4 : ld[7]; unsigned rb = (ds[0] == 0x31545844 || ds[0] == 0x33545844 || ds[0] == 0x35545844) ? ((ld[6] + 3) / 4) * (ds[0] == 0x31545844 ? 8 : 16) : 0;
                if (!rb) { unsigned bpp = (ds[0] == 0x74 || ds[0] == 0x71) ? 16 : (ds[0] == 0x72 || ds[0] == 0x70 || ds[0] == 0x15 || ds[0] == 0x16 || ds[0] == 0x14) ? 4 : (ds[0] == 0x32 || ds[0] == 0x1C) ? 1 : 2; if (ds[0] == 0x74) bpp = 16; if (ds[0] == 0x71) bpp = 8; rb = ld[6] * bpp; }
                for (unsigned y = 0; y < rows; y++) hh = fnv64((const char *)lr[1] + y * (int)lr[0], (int)rb, hh);
                RVCALL(tx, 20, long (__stdcall *)(void *, unsigned))(tx, L); if (L == 0) h0 = hh; }
            n += sprintf(b + n, " TEXH %s L%u %016I64X", okl ? "ok" : "lockfail", lv, hh); (void)h0;
        }
        if (g_ddVtx >= 3 && ds[6] == 512 && ds[7] == 512 && ds[0] == 0x33545844) { unsigned lr[2]; if (RVCALL(tx, 19, long (__stdcall *)(void *, unsigned, void *, void *, unsigned))(tx, 0, lr, 0, 0x10) == 0) { char pth[MAX_PATH]; sprintf(pth, "%s_tex%08X.dxt3", g_dd, a[2]); HANDLE h = CreateFileA(pth, GENERIC_WRITE, 0, 0, CREATE_ALWAYS, 0, 0); if (h != INVALID_HANDLE_VALUE) { DWORD w; WriteFile(h, (void *)lr[1], 262144, &w, 0); CloseHandle(h); } n += sprintf(b + n, " dumped pitch %d", (int)lr[0]); RVCALL(tx, 20, long (__stdcall *)(void *, unsigned))(tx, 0); } } } }
    if (g_ddTexHash && !strcmp(nm, "SetStreamSource") && a[1] == 0) { g_ddVB = a[2]; g_ddVBoff = a[3]; g_ddVBstr = a[4]; }
    if (g_ddTexHash && !strcmp(nm, "SetIndices")) g_ddIB = a[1];
    if (g_ddTexHash && !strcmp(nm, "DrawIndexedPrimitive") && g_ddVB && g_ddIB) {      // vertex / index data hashes of the draw (read-only locks): geometry that differs between runs
        unsigned long long hv = 0, hi = 0; void *pd = 0; void *vb = (void *)g_ddVB, *ib = (void *)g_ddIB; unsigned nv = a[4] ? a[4] : 1, ni = (a[1] == 4 ? a[6] * 3 : a[6] + 2) * 2;
        if (RVCALL(vb, 11, long (__stdcall *)(void *, unsigned, unsigned, void **, unsigned))(vb, g_ddVBoff + ((int)a[2] + (int)a[3]) * g_ddVBstr, nv * g_ddVBstr, &pd, 0x10) == 0 && pd) { hv = fnv64(pd, (int)(nv * g_ddVBstr), 1469598103934665603ULL); RVCALL(vb, 12, long (__stdcall *)(void *))(vb); }
        pd = 0; if (RVCALL(ib, 11, long (__stdcall *)(void *, unsigned, unsigned, void **, unsigned))(ib, a[5] * 2, ni, &pd, 0x10) == 0 && pd) { hi = fnv64(pd, (int)ni, 1469598103934665603ULL); RVCALL(ib, 12, long (__stdcall *)(void *))(ib); }
        n += sprintf(b + n, " VH %016I64X IH %016I64X", hv, hi);
    }
    if (!strcmp(nm, "DrawIndexedPrimitive") && a[4] == 0x688 && a[6] == 0x905) dd_state(a);
    if (!strcmp(nm, "DrawIndexedPrimitive") && a[4] <= 8 && a[4] >= 3 && g_ddVtx) {      // OBLIVION_D3D_DRAWDUMP_VTX=1: raw vertices of small draws (full-screen quads)
        void *vb = 0; unsigned off = 0, stride = 0; typedef long (__stdcall *GSS)(void *, unsigned, void **, unsigned *, unsigned *);
        if (RVCALL(g_realDev, 101, GSS)(g_realDev, 0, &vb, &off, &stride) == 0 && vb) {
            void *pd = 0; unsigned first = a[2] + a[3]; if (RVCALL(vb, 11, long (__stdcall *)(void *, unsigned, unsigned, void **, unsigned))(vb, off + first * stride, stride * a[4], &pd, 0x10) == 0 && pd) {
                n += sprintf(b + n, "\n  VTX stride %u:", stride); for (unsigned i = 0; i < a[4]; i++) { n += sprintf(b + n, "\n   "); for (unsigned k = 0; k < stride / 4; k++) { unsigned u = ((unsigned *)((char *)pd + i * stride))[k]; float f = *(float *)&u; n += sprintf(b + n, " %g/%X", f, u); } }
                RVCALL(vb, 12, long (__stdcall *)(void *))(vb); }
            RVCALL(vb, 2, unsigned (__stdcall *)(void *))(vb); } }
    if (!strncmp(nm, "DrawIndexedPrimitive", 20) || !strcmp(nm, "DrawPrimitive")) { static const int xy[6] = { 340, 260, 310, 300, 360, 230 }; unsigned px[3]; if (dd_probe(px, 3, xy)) n += sprintf(b + n, " : px %06X %06X %06X seam18 %d col300 %d", px[0], px[1], px[2], g_ddSeamA, g_ddSeamB); if (g_ddReplay && g_ddDraw == g_ddReplay && !strcmp(nm, "DrawIndexedPrimitive")) { dd_replay_matrix(a); for (unsigned pq = 0x1009; pq <= 0x1009; pq++) { char tg[16]; sprintf(tg, "_pre%u", pq - 0x1000); dd_replay(a, tg, pq, 0); } dd_replay(a, "N", 0, 0); dd_replay(a, "_gradtex", 0xFFFF, 0); dd_replay_up(a); dd_replay_exp(a); static const unsigned mods[][2] = { {137, 0}, {7, 0}, {22, 1}, {27, 0}, {136, 0}, {53, 0}, {54, 0}, {55, 0}, {56, 0}, {19, 2}, {20, 1}, {23, 8}, {14, 0}, {171, 0}, {161, 0}, {145, 0}, {141, 0}, {207, 0}, {208, 0}, {209, 0}, {186, 0}, {187, 0}, {188, 0}, {8, 1}, {168, 15} }; for (unsigned q = 0; q < sizeof mods / sizeof mods[0]; q++) { char tg[32]; sprintf(tg, "_rs%u_%u", mods[q][0], mods[q][1]); dd_replay(a, tg, mods[q][0], mods[q][1]); } } }
    b[n++] = '\n'; dd_put(g_dd, b, n); HeapFree(g_heap, 0, b);
}
static int g_qwrap = 0; static unsigned g_qNotReady = 0, g_qCalls = 0;
static unsigned call_render_query(MDesc *d, unsigned *a) {      // wrapped real query: forward; GetData(slot 7) polls until the result is ready (bounded), so the answer never depends on how fast the software rasterizer is
    Obj *o = (Obj *)a[0]; unsigned s = d->slot; void *rq = o->real; unsigned b[6];
    if (o->type == 9 && s == 6) g_occLastFrame = g_frame + 1;
    if (s == 7) { g_qCalls++; unsigned r = 0; b[1] = a[1]; b[2] = a[2]; b[3] = a[3];
        for (int i = 0; i < 200000; i++) { r = forward_call(rq, 7, 3, b); if (r != 1) break; if (i == 0) g_qNotReady++; b[3] = 1; Sleep(0); }
        return r; }
    if (s == 3) { g_dev->refs++; return put_obj(a[1], g_dev); }
    b[1] = a[1]; b[2] = a[2]; b[3] = a[3]; return forward_call(rq, (int)s, d->nargs, b);
}
static int g_rtclear = 1;      // OBLIVION_D3D_RTCLEAR (default 1, 0 = off; render mode): zero every new render-target texture / render-target surface right after creation (state saved + restored); fresh REF render targets hold UNINITIALISED memory
static void rt_zero_surface(void *surf, bool ds) {
    if (!surf) return; void *dv = g_realDev; unsigned a[8]; void *oRT = 0, *oDS = 0; unsigned vp[6]; memset(vp, 0, sizeof vp);
    a[1] = 0; a[2] = (unsigned)&oRT; forward_call(dv, 38, 2, a); a[1] = (unsigned)&oDS; forward_call(dv, 40, 1, a); a[1] = (unsigned)vp; forward_call(dv, 48, 1, a);
    if (ds) { a[1] = (unsigned)surf; forward_call(dv, 39, 1, a); a[1] = 0; a[2] = 0; a[3] = 2 | 4; a[4] = 0; a[5] = 0x3F800000; a[6] = 0; forward_call(dv, 43, 6, a); }
    else { a[1] = 0; a[2] = (unsigned)surf; forward_call(dv, 37, 2, a); a[1] = 0; a[2] = 0; a[3] = 1; a[4] = 0; a[5] = 0x3F800000; a[6] = 0; forward_call(dv, 43, 6, a); }
    a[1] = 0; a[2] = (unsigned)oRT; forward_call(dv, 37, 2, a); a[1] = (unsigned)oDS; forward_call(dv, 39, 1, a); a[1] = (unsigned)vp; forward_call(dv, 47, 1, a);
    if (oRT) RVCALL(oRT, 2, unsigned (__stdcall *)(void *))(oRT); if (oDS) RVCALL(oDS, 2, unsigned (__stdcall *)(void *))(oDS);
}
static void rt_zero_new(unsigned s, unsigned *a) {
    if (s == 23 && (a[4] & 1) && a[7]) { void *tx = *(void **)a[7]; void *sf = 0; if (tx && RVCALL(tx, 18, long (__stdcall *)(void *, unsigned, void **))(tx, 0, &sf) == 0 && sf) { rt_zero_surface(sf, false); RVCALL(sf, 2, unsigned (__stdcall *)(void *))(sf); } }
    else if (s == 28 && a[7]) rt_zero_surface(*(void **)a[7], false);
    else if (s == 29 && a[7]) rt_zero_surface(*(void **)a[7], true);
}
static unsigned call_render(MDesc *d, unsigned *a) {
    unsigned s = d->slot; rtdbg(d->kind == K_D3D ? "call_render D3D slot %d tick %u\r\n" : "call_render DEV slot %d tick %u\r\n", s, GetTickCount());
    if (d->kind == K_D3D) {
        if (s == 0) { const unsigned *iid = (const unsigned *)a[1]; if (!a[2]) return 0x80004003u; if (iid && readable(iid, 16) && (iid[0] == 0xB18B10CEu || iid[0] == 0x02177241u)) { *(void **)a[2] = 0; return 0x80004002u; } g_d3d->refs++; *(Obj **)a[2] = g_d3d; return 0; }
        if (s == 1) return ++g_d3d->refs;
        if (s == 2) { if (g_d3d->refs > 0) g_d3d->refs--; return g_d3d->refs; }
        if (s == 16) {      // CreateDevice(adapter, devtype, hwnd, behavior, pPP, ppDevice)
            RCreate c; memset(&c, 0, sizeof c); c.adapter = 0; c.devtype = g_devtype; c.behavior = a[4]; if (!a[5] || !a[6]) return E_INVALIDCALL; memcpy(c.pp, (void *)a[5], 56); c.done = CreateEventA(0, TRUE, FALSE, 0);
            g_hwnd = (HWND)a[3]; g_behavior = a[4];
            PostThreadMessageA(g_rtid, WM_APP + 2, 0, (LPARAM)&c); WaitForSingleObject(c.done, 120000); CloseHandle(c.done);
            if (c.hr != 0 || !g_realDev) { extra(" real CreateDevice failed %08X", (unsigned)c.hr); return (unsigned)c.hr ? (unsigned)c.hr : E_NOTAVAILABLE; }
            unsigned *gp = (unsigned *)a[5]; gp[0] = g_realPP[0]; gp[1] = g_realPP[1]; gp[2] = g_realPP[2]; gp[3] = g_realPP[3]; memcpy(g_pp, g_realPP, 56); g_pp[7] = (unsigned)g_hwnd;
            g_nback = 1; if (!g_dev) { g_dev = newobj(K_DEV); } else g_dev->refs++; g_dev->real = g_realDev; *(Obj **)a[6] = g_dev; extra(" ->#%d devtype %u", g_dev->id, g_devtype);   /* no real pointer here: it would make render-mode frame hashes differ run to run */ return 0;
        }
        if (s == 6 || s == 7 || s == 8) return call_d3d(d, a);        // the display-mode list is the stand-in's (3 sizes, X8R8G8B8 + R5G6B5): the real list (31+ modes, no 16-bit) makes the game's adapter scan fail
        unsigned *b = (unsigned *)HeapAlloc(g_heap, 0, (d->nargs + 1) * 4); memcpy(b, a, (d->nargs + 1) * 4); if (s >= 5 && s <= 16) b[1] = 0;     // adapter ordinal 0 = the real adapter 0
        // The game insists on a 16-bit display mode list (R5G6B5 / X1R5G5B5 / A1R5G5B5); this Windows has none (it normally emulates them with a compatibility shim). Answer 16-bit adapter-format queries with the 32-bit X8R8G8B8 data.
        if ((s >= 9 && s <= 11) || s == 14) { if (b[2] == 1 || b[2] == 2) b[2] = (unsigned)g_devtype; }       // device-type queries (CheckDeviceType/Format/MultiSample, GetDeviceCaps): match configured devtype on the Default-desktop render thread
        if (s == 12 || s == 13) { if (b[2] == 1 || b[2] == 2) b[2] = (unsigned)g_devtype; }
        unsigned fmt16 = 0;
        if ((s == 6 || s == 7 || s == 9 || s == 10 || s == 11 || s == 12 || s == 13) && (b[s == 6 || s == 7 ? 2 : 3] == 23 || b[s == 6 || s == 7 ? 2 : 3] == 24 || b[s == 6 || s == 7 ? 2 : 3] == 25)) { int ix = (s == 6 || s == 7) ? 2 : 3; fmt16 = b[ix]; b[ix] = 22; }
        if ((s == 9 || s == 12) && (b[4] == 23 || b[4] == 24 || b[4] == 25)) b[4] = 22;                  // back buffer format 16-bit -> 32-bit
        if (s == 7 && fmt16 && a[4]) { unsigned r = rt_forward(g_realD3D, 7, 4, b); if (r == 0) ((unsigned *)a[4])[3] = fmt16; HeapFree(g_heap, 0, b); return r; }
        unsigned r = rt_forward(g_realD3D, (int)s, d->nargs, b); if (s == 14 && r == 0 && a[3]) caps_dump((const unsigned *)a[3]); HeapFree(g_heap, 0, b); return r;
    }
    // device
    if (s == 0) { const unsigned *iid = (const unsigned *)a[1]; if (!a[2]) return 0x80004003u; if (iid && readable(iid, 16) && (iid[0] == 0xB18B10CEu || iid[0] == 0x02177241u)) { *(void **)a[2] = 0; return 0x80004002u; }
        if (!iid || iid[0] == 0xD0223B96u || iid[0] == 0) { g_dev->refs++; *(Obj **)a[2] = g_dev; return 0; } return forward_call(g_realDev, 0, 2, a); }
    if (s == 1) return ++g_dev->refs;
    if (s == 2) { if (g_dev->refs > 0) g_dev->refs--; return g_dev->refs; }
    if (s == 6) { g_d3d->refs++; *(Obj **)a[1] = g_d3d; return 0; }                                     // GetDirect3D -> the wrapper
    if (s == 118 && (g_qwrap || (g_occWindow > 0 && a[1] == 9)) && a[2]) {      // CreateQuery: wrap real query for QWRAP polling or occlusion-window frame tracking (D3DQUERYTYPE_OCCLUSION == 9)
        unsigned b[4] = { a[0], a[1], 0, a[3] }; void *rq = 0; b[2] = (unsigned)&rq; unsigned r = forward_call(g_realDev, 118, 2, b); if (r != 0 || !rq) return r;
        Obj *o = newobj(K_QUERY); o->type = a[1]; o->real = rq; return put_obj(a[2], o); }
    if (s == 10 || s == 11 || s == 12 || s == 20 || s == 21 || s == 22) return 0;                       // cursor and gamma: never touch the owner's real display state
    if (g_hl[0] || g_hlSkip) {      // OBLIVION_D3D_HAIRSKIP=<mask>: experiment, skips the i-th hair draw of every frame when bit i is set.  OBLIVION_D3D_HAIRLOG=<file>: every frame, one line per draw of the player's hair mesh (0x688 vertices, 0x905 triangles): bound shaders / FVF / stream / index buffer / texture 0
        if (s == 107) g_hlPS = a[1]; else if (s == 92) g_hlVS = a[1]; else if (s == 89) g_hlFVF = a[1]; else if (s == 104) g_hlIB = a[1]; else if (s == 100 && a[1] == 0) g_hlVB = a[2]; else if (s == 65 && a[1] == 0) g_hlTex0 = a[2];
        else if (s == 82 && a[4] == 0x688 && a[6] == 0x905) { unsigned f = g_frame + 1; if (f != g_hlLastF) { g_hlLastF = f; g_hlN = 0; } int idx = g_hlN++; if (g_hl[0]) { char l[200]; int n = sprintf(l, "F%u #%d PS %08X VS %08X FVF %X VB %08X IB %08X T0 %08X\n", f, idx, g_hlPS, g_hlVS, g_hlFVF, g_hlVB, g_hlIB, g_hlTex0); dd_put(g_hl, l, n); } if (g_hlSkip && idx < 32 && ((g_hlSkip >> idx) & 1)) return 0; }
    }
    if (g_ffdup) {      // render-mode fidelity filter (docs/RENDER_FIDELITY.md): the game re-draws the hair mesh of the player/NPCs through the FIXED-FUNCTION pipeline (an ambient pass tinted by the hair vertex colour 0.078,1,1 = teal) next to the real shader pass, in the alpha-sorted list; whichever of the passes is drawn LAST
        // wins the pixels and the order flips with camera micro-motion (teal hair toggling between shots).  A fixed-function indexed draw with the same vertex/primitive counts (>= 64 vertices) as a shader draw of this or the previous frame is dropped.  OBLIVION_D3D_FFDUP=0 turns it off.
        if (s == 107) g_ffPS = a[1];
        else if (s == 82 && a[4] >= 64) {
            unsigned f = g_frame + 1; if (f != g_ffF) { memcpy(g_ffPrev, g_ffCur, sizeof g_ffCur); g_ffNPrev = g_ffNCur; g_ffNCur = 0; g_ffF = f; }
            unsigned long long key = ((unsigned long long)a[4] << 32) | a[6]; bool seen = false;
            for (int i = 0; i < g_ffNCur; i++) if (g_ffCur[i] == key) seen = true;
            if (g_ffPS) { if (!seen && g_ffNCur < 256) g_ffCur[g_ffNCur++] = key; }
            else { bool dup = seen; for (int i = 0; i < g_ffNPrev && !dup; i++) if (g_ffPrev[i] == key) dup = true; if (dup) { g_ffDropped++; return 0; } }
        }
    }
    if (g_renderOnRtCreate && g_skipdraw && g_frame > 0 && ((s == 23 && (a[4] & 1)) || s == 28)) {
        // Opt-in (OBLIVION_D3D_RENDER_RT_CREATE=1): creating a new offscreen render target mid-run
        // (e.g. Main::spMenuBGTexture on first menu open, or TESObjectCELL::TakeLocalMapPicture spResult)
        // means this frame populates a persistent offscreen texture that later shot frames will sample.
        g_forceRenderFrame = g_frame + 1;
    }
    if (g_skipdraw && (s == 43 || s == 81 || s == 82 || s == 83 || s == 84)) {     // OBLIVION_D3D_RENDER_WINDOW=N: only frames shot-N+1..shot (plus opt-in g_renderFrames / g_forceRenderFrame / occlusion window) are really drawn (the software rasterizer costs seconds per world frame); state, resources and queries are still forwarded
        unsigned next = g_frame + 1;
        int win = g_skipdraw;
        if (g_occWindow > win && g_occLastFrame != 0 && next >= g_occLastFrame && (next - g_occLastFrame) <= 2)
            win = g_occWindow;
        bool on = (g_forceRenderFrame == next);
        for (int i = 0; !on && i < g_nshot; i++) if (next + (unsigned)win > g_shotFrames[i] && next <= g_shotFrames[i]) on = true;
        for (int i = 0; !on && i < g_nrender; i++) if (g_renderFrames[i] == next) on = true;
        if (!on) return 0;
    }
    if (s == 17) {      // Present: shots, then the frame counter / workers / exit logic of the stand-in, then the real Present
        unsigned next = g_frame + 1; for (int i = 0; i < g_nshot; i++) if (g_shotFrames[i] == next && g_shotDir[0]) { shot(next); if (g_selftest && g_dd[0]) selftest(next); }
        call_dev(d, a);
        unsigned b[5] = { a[0], 0, 0, 0, 0 }; return forward_call(g_realDev, 17, 4, b);
    }
    if (s == 16) {      // Reset(pPP): keep our hidden window, windowed, no multisampling
        unsigned *gp = (unsigned *)a[1]; unsigned pp[14]; if (!gp) return E_INVALIDCALL; memcpy(pp, gp, 56); pp[7] = (unsigned)g_rwnd; pp[8] = 1; pp[4] = 0; pp[5] = 0; pp[12] = 0; pp[13] = 0x80000000u; if (!pp[2] || pp[2] == 23) pp[2] = 22;
        unsigned b[3] = { a[0], (unsigned)pp, 0 }; unsigned r = forward_call(g_realDev, 16, 1, b); if (r == 0) { memcpy(g_realPP, pp, 56); gp[0] = pp[0]; gp[1] = pp[1]; gp[2] = pp[2]; } return r; }
    if (g_dd[0]) {      // OBLIVION_D3D_DRAWDUMP=<file>: render-mode diagnostics (colour investigation); off by default, never active in headless runs
        unsigned next = g_frame + 1; bool on = false; for (int i = 0; i < g_nshot; i++) if (g_shotFrames[i] == next) on = true;
        bool isShader = !strcmp(d->name, "CreatePixelShader") || !strcmp(d->name, "CreateVertexShader");
        if (on || isShader) {
            unsigned r = forward_call(g_realDev, (int)s, d->nargs, a);
            __try { dd_log(d, a, r, on); } __except (EXCEPTION_EXECUTE_HANDLER) {}
            return r;
        }
    }
    if (g_rebind) {      // OBLIVION_D3D_REBIND bit0: re-issue the cached textures before every draw, bit1: the cached stream 0 + indices (experiment: stale-state hypothesis)
        if (s == 65 && a[1] < 8) g_rbTex[a[1]] = a[2];
        else if (s == 100 && a[1] < 4) { g_rbVb[a[1]] = a[2]; g_rbOff[a[1]] = a[3]; g_rbStr[a[1]] = a[4]; }
        else if (s == 104) g_rbIb = a[1];
        else if (s == 81 || s == 82) {
            unsigned r[6];
            if (g_rebind & 1) for (unsigned i = 0; i < 8; i++) { r[1] = i; r[2] = g_rbTex[i]; forward_call(g_realDev, 65, 2, r); }
            if (g_rebind & 2) { for (unsigned i = 0; i < 4; i++) if (g_rbVb[i]) { r[1] = i; r[2] = g_rbVb[i]; r[3] = g_rbOff[i]; r[4] = g_rbStr[i]; forward_call(g_realDev, 100, 4, r); } if (g_rbIb) { r[1] = g_rbIb; forward_call(g_realDev, 104, 1, r); } }
        }
    }
    { unsigned r = forward_call(g_realDev, (int)s, d->nargs, a); if (r == 0 && g_rtclear && (s == 23 || s == 28 || s == 29)) rt_zero_new(s, a); return r; }
}
// ===================== end render mode =====================
// Render-mode CONTENT hash (owner 2026-11-17, docs/DEFECTS.md A60): in render mode the game's vertex / index buffers are the REAL Direct3D objects, so their Lock/Unlock never reach the logger and the frame hash did not cover
// geometry data at all (headless hashes every Unlock).  OBLIVION_D3D_DRAWHASH (default 1 in render mode, 0 turns it off) hashes the bound vertex range and index range of every DrawIndexedPrimitive / DrawPrimitive (read-only lock of the real buffer) and
// appends " VH <hash> IH <hash>" to the draw call's logged line, which is part of the frame hash.  A failed lock logs "VH lockfail" (consistent in both instances).  Default off (costs a lock per draw).
static int g_drawHash = 1; static unsigned g_dhVB = 0, g_dhIB = 0, g_dhOff = 0, g_dhStr = 0;
static unsigned long long dh_range(void *buf, unsigned off, unsigned size, bool *ok) {
    void *pd = 0; unsigned long long h = 1469598103934665603ULL; *ok = false; if (!buf || !size || size > 0x4000000) return h;
    if (RVCALL(buf, 11, long (__stdcall *)(void *, unsigned, unsigned, void **, unsigned))(buf, off, size, &pd, 0x10) == 0 && pd) { h = fnv64(pd, (int)size, h); RVCALL(buf, 12, long (__stdcall *)(void *))(buf); *ok = true; }
    return h;
}
// OBLIVION_D3D_TEXHASH=1 (render mode, experimental, default 0): the content of every 2D texture bound at a draw (all mip levels, read-only lock of the real texture) is hashed once per texture per frame and
// appended as " TH <stage>:<hash>" to the draw's logged line, so a texture CONTENT difference between two instances makes the frame hash differ (A60 follow-up; the near-identical shot rule cannot tell noise from content).
static int g_texHash = 0; static unsigned g_thBound[16]; static struct { unsigned ptr, frame; unsigned long long h; bool ok; } g_thCache[512];
static unsigned long long tex_hash(unsigned ptr, bool *ok) {
    unsigned slot = (ptr >> 4) & 511; if (g_thCache[slot].ptr == ptr && g_thCache[slot].frame == g_frame + 1) { *ok = g_thCache[slot].ok; return g_thCache[slot].h; }
    void *tx = (void *)ptr; unsigned long long hh = 1469598103934665603ULL; *ok = true;
    unsigned ty = RVCALL(tx, 10, unsigned (__stdcall *)(void *))(tx); if (ty != 3) { *ok = false; return ty; }
    unsigned ds[8]; memset(ds, 0, sizeof ds); RVCALL(tx, 17, long (__stdcall *)(void *, unsigned, void *))(tx, 0, ds);
    unsigned lv = RVCALL(tx, 13, unsigned (__stdcall *)(void *))(tx); bool dxt = ds[0] == 0x31545844 || ds[0] == 0x33545844 || ds[0] == 0x35545844;
    for (unsigned L = 0; L < lv && L < 14; L++) {
        unsigned ld[8]; memset(ld, 0, sizeof ld); RVCALL(tx, 17, long (__stdcall *)(void *, unsigned, void *))(tx, L, ld); unsigned lr[2];
        if (RVCALL(tx, 19, long (__stdcall *)(void *, unsigned, void *, void *, unsigned))(tx, L, lr, 0, 0x10) != 0) { *ok = false; hh = L; break; }
        unsigned rows = dxt ? (ld[7] + 3) / 4 : ld[7]; unsigned rb = dxt ? ((ld[6] + 3) / 4) * (ds[0] == 0x31545844 ? 8 : 16) : 0;
        if (!rb) { unsigned bpp = (ds[0] == 0x74) ? 16 : (ds[0] == 0x71) ? 8 : (ds[0] == 0x72 || ds[0] == 0x70 || ds[0] == 0x15 || ds[0] == 0x16 || ds[0] == 0x14) ? 4 : (ds[0] == 0x32 || ds[0] == 0x1C) ? 1 : 2; rb = ld[6] * bpp; }
        for (unsigned y = 0; y < rows; y++) hh = fnv64((const char *)lr[1] + y * (int)lr[0], (int)rb, hh);
        RVCALL(tx, 20, long (__stdcall *)(void *, unsigned))(tx, L);
    }
    g_thCache[slot].ptr = ptr; g_thCache[slot].frame = g_frame + 1; g_thCache[slot].h = hh; g_thCache[slot].ok = *ok; return hh;
}
static void tex_hash_draw(MDesc *d, unsigned *a) {
    unsigned s = d->slot;
    if (s == 65) { if (a[1] < 16) g_thBound[a[1]] = a[2]; return; }
    if (s != 81 && s != 82) return;
    for (unsigned i = 0; i < 16; i++) if (g_thBound[i]) { bool ok; unsigned long long h = tex_hash(g_thBound[i], &ok); extra(" TH %u:%s%016I64X", i, ok ? "" : "x", h); }
}
static void draw_hash(MDesc *d, unsigned *a) {
    unsigned s = d->slot; bool ok1, ok2;
    if (s == 100) { if (a[1] == 0) { g_dhVB = a[2]; g_dhOff = a[3]; g_dhStr = a[4]; } return; }
    if (s == 104) { g_dhIB = a[1]; return; }
    if (s == 82 && g_dhVB) {      // DrawIndexedPrimitive(Type, BaseVertexIndex, MinVertexIndex, NumVertices, StartIndex, PrimCount)
        unsigned nv = a[4] ? a[4] : 1, ni = (a[1] == 4 ? a[6] * 3 : a[6] + 2) * 2;
        unsigned long long hv = dh_range((void *)g_dhVB, g_dhOff + ((int)a[2] + (int)a[3]) * g_dhStr, nv * g_dhStr, &ok1), hi = g_dhIB ? dh_range((void *)g_dhIB, a[5] * 2, ni, &ok2) : 0; if (!g_dhIB) ok2 = false;
        extra(" VH %s%016I64X IH %s%016I64X", ok1 ? "" : "lockfail:", hv, ok2 ? "" : "lockfail:", hi);
    } else if (s == 81 && g_dhVB) {      // DrawPrimitive(Type, StartVertex, PrimCount)
        unsigned nv = vcount(a[1], a[3]);
        unsigned long long hv = dh_range((void *)g_dhVB, g_dhOff + a[2] * g_dhStr, nv * g_dhStr, &ok1);
        extra(" VH %s%016I64X", ok1 ? "" : "lockfail:", hv);
    }
}
// A66: the stand-in runs on the GAME's stack and leaves residue (pointers, hashes, the real device's frames) below its frame; the original game code reads UNINITIALISED stack slots (found: 0x005E583A passes an
// uninitialised `recurse` argument to 0x00470D20, whose low byte decides the animation-group search), so a residue difference between two instances (heap addresses) changes game behaviour.  Zeroing the area below the handler
// before it returns makes the residue identical in both instances (OBLIVION_D3D_SCRUB=0 turns it off; render mode only).
static int g_scrub = 0;
static __declspec(noinline) void scrub_stack(void) { volatile unsigned buf[4096]; for (int i = 0; i < 4096; i++) buf[i] = 0; }
// H-141: the real device is created on the stand-in's render thread with FPU_PRESERVE, so the system runtime never touches the GAME thread's x87 control word. Real D3D9 (measured on
// this host, SysWOW64 d3d9.dll 10.0.26100) loads x87 CW 0x007F (24-bit precision, round to nearest, all exceptions masked) on the CALLING thread when CreateDevice or Reset succeeds
// and the device was created without D3DCREATE_FPU_PRESERVE (0x2); no other call (draws, Present, locks, queries) and no other thread is changed, and MXCSR control bits are kept.
// Oblivion 1.2.0416 passes 0x54, so its game thread runs x87 at 24 bits. Same here, on the thread that made the call. OBLIVION_D3D_FPU_PRESERVE=1 keeps the old behaviour (A/B only).
static int g_fpuPreserve = 0;
static void fpu_like_d3d9() {
    if (g_fpuPreserve || (g_behavior & 0x2u)) return;
    unsigned short before, after, cw = 0x007F;
    __asm { fnstcw before }
    __asm { fldcw cw }
    __asm { fnstcw after }
    extra(" fpu_cw %04X->%04X", before, after);
}
static unsigned __cdecl handler(MDesc *d, unsigned *a) {
    EnterCriticalSection(&g_log.cs);
    g_extralen = 0; g_extra[0] = 0; d->count++;
    if (g_drawHash && g_render && d->kind == K_DEV) __try { draw_hash(d, a); } __except (EXCEPTION_EXECUTE_HANDLER) { extra(" VH exception"); }
    if (g_texHash && g_render && d->kind == K_DEV) __try { tex_hash_draw(d, a); } __except (EXCEPTION_EXECUTE_HANDLER) { extra(" TH exception"); }
    unsigned hr = E_INVALIDCALL; bool lsp = false; unsigned lsN = 0, lsC = 0; unsigned long long lsH = 0; int lsB = 0;
    __try {
        if (g_render && (d->kind == K_D3D || d->kind == K_DEV)) hr = call_render(d, a);
        else if (g_render && d->kind == K_QUERY && d->slot >= 3 && ((Obj *)a[0])->real) hr = call_render_query(d, a);
        else if (d->slot < 3 && d->kind != K_D3D) hr = call_other(d, a);
        else if (d->kind == K_D3D) hr = call_d3d(d, a);
        else if (d->kind == K_DEV) hr = call_dev(d, a);
        else hr = call_other(d, a);
    } __except (EXCEPTION_EXECUTE_HANDLER) { hr = E_INVALIDCALL; extra(" EXCEPTION"); }
    if (hr == 0 && d->slot == 16 && (d->kind == K_D3D || d->kind == K_DEV)) fpu_like_d3d9();     // IDirect3D9::CreateDevice / IDirect3DDevice9::Reset
    if ((g_log.on || g_fh != INVALID_HANDLE_VALUE) && (g_level >= 2 || d->slot >= 3)) {
        char line[4096]; char args[3072]; fmt_args(args, d, a);
        if (d->kind == K_DEV && (d->slot == 83 || d->slot == 84)) {   // UP draws: hash the vertex (and index) data
            unsigned type = a[1]; if (d->slot == 83) { unsigned n = vcount(type, a[2]) * a[4]; hashtok(args, a[3], n); }
            else { unsigned ix = vcount(type, a[4]) * (a[6] == 101 ? 2 : 4); hashtok(args, a[5], ix); hashtok(args, a[7], a[3] * a[8]); }
        }
        char who[16]; if (d->kind == K_DEV || d->kind == K_D3D) strcpy(who, ""); else sprintf(who, "#%d.", ((Obj *)a[0])->id);
        int ti = thread_ord();
        char tt[8]; if (ti) sprintf(tt, "T%d ", ti); else tt[0] = 0;   /* thread ordinal in order of first call; the first thread (T0) is not tagged */
        int n = _snprintf(line, sizeof line - 2, "F%u %s%s%s::%s%s = %X%s\n", g_frame, tt, who, kname[d->kind], d->name, args, hr, g_extra);
        if (n < 0) n = sizeof line - 2; if (g_frame >= g_logFrom || !strncmp(d->name, "Create", 6) || !strncmp(d->name, "Check", 5) || !strcmp(d->name, "GetDeviceCaps")) { g_log.put(line, n); if (g_sync) g_log.flush_nolock(); }   // OBLIVION_D3D_LOG_FROM=<frame>: before it only resource creation and capability queries are written
        if (g_fh != INVALID_HANDLE_VALUE) {   // per-frame hash file: one record per Present = frame, number of logged lines, FNV-64 of all their text
            // pointer mask (docs/LOCKSTEP.md): SetRenderState 89 is passed a HEAP ADDRESS by the game at the driver probe (frame 641/642, value differs by 0x10000 between two instances under load): the hash (and the lockstep dump) sees "PTR",
            // the log text keeps the raw value.  Table of masked calls: slot 57 (SetRenderState), state 0x89 (the log prints hex), value in 0x00C10000..0xFFFEFFFF.  OBLIVION_D3D_PTRMASK=0 turns it off.
            char hl[4096]; const char *hp = line; int hn = n;
            if (g_ptrmask && d->kind == K_DEV && d->slot == 57 && a[1] == 0x89 && a[2] >= 0x00C10000u && a[2] <= 0xFFFEFFFFu) { hn = _snprintf(hl, sizeof hl - 2, "F%u %s%s%s::%s %X PTR = %X%s\n", g_frame, tt, who, kname[d->kind], d->name, a[1], hr, g_extra); if (hn < 0) hn = sizeof hl - 2; hp = hl; if (g_ptrMasked++ == 0 || a[2] != g_ptrLast) { if (g_lsRole >= 0 && g_ptrNlog < 12) { g_ptrNlog++; ls_log("raw ptr value of SetRenderState 0x89 at frame %u: %X", g_frame, a[2]); } } g_ptrLast = a[2]; }
            g_fhash = fnv64(hp, hn, g_fhash); g_fcnt++; if (g_lsRole >= 0) ls_append(hp, hn);
            if (d->kind == K_DEV && d->slot == 17) { char r[96]; int m = sprintf(r, "%u %u %016I64x\n", g_frame, g_fcnt, g_fhash); DWORD w; WriteFile(g_fh, r, m, &w, 0);
                if (g_lsRole >= 0) { lsp = true; lsN = g_frame; lsH = g_fhash; lsC = g_fcnt; lsB = (int)g_lsCur; g_lsFrameOf[g_lsCur] = g_frame; g_lsCur = (g_lsCur + 1) % 3; g_lsLen[g_lsCur] = 0; g_lsTrunc[g_lsCur] = false; g_lsFrameOf[g_lsCur] = 0; }
                g_fhash = 1469598103934665603ULL; g_fcnt = 0; }
        }
    }
    int sleepms = (d->kind == K_DEV && d->slot == 17) ? g_frameMs : 0;
    LeaveCriticalSection(&g_log.cs);
    if (sleepms) Sleep(sleepms);
    if (lsp) ls_barrier(lsN, lsH, lsC, lsB);
    if (g_scrub && g_render && d->kind == K_DEV) scrub_stack();
    return hr;
}

static void dump_counts() {
    { char qp[MAX_PATH]; if (g_render && GetEnvironmentVariableA("OBLIVION_D3D_QSTAT", qp, MAX_PATH)) { FILE *qf = fopen(qp, "w"); if (qf) { fprintf(qf, "frames %u query_getdata %u notready_first_poll %u ffdup_dropped %u\n", g_frame, g_qCalls, g_qNotReady, (unsigned)g_ffDropped); fclose(qf); } } }
    char path[MAX_PATH]; if (!GetEnvironmentVariableA("OBLIVION_D3D_LOG", path, MAX_PATH)) return; strcat(path, ".counts");
    FILE *f = fopen(path, "w"); if (!f) return;
    fprintf(f, "frames %u\n", g_frame);
    for (int k = 0; k < K_COUNT; k++) for (int i = 0; i < g_tabn[k]; i++) if (g_tab[k][i].count) fprintf(f, "%s::%s %u\n", kname[k], g_tab[k][i].name, g_tab[k][i].count);
    fclose(f);
}
static void init_tab(int k, MDesc *t, int n) { g_tab[k] = t; g_tabn[k] = n; for (int i = 0; i < n; i++) { t[i].kind = k; t[i].slot = i; if (k == K_DEV && i == 80) t[i].retfloat = true; } g_vt[k] = make_vtable(t, n, handler); }
#define INIT(k, t) init_tab(k, t, sizeof(t) / sizeof(t[0]))
static void init_all() {
    static bool done = false; if (done) return; done = true;
    g_heap = HeapCreate(0, 0x100000, 0); g_log.init("OBLIVION_D3D_LOG");
    { char fp[MAX_PATH]; if (GetEnvironmentVariableA("OBLIVION_D3D_FRAMEHASH", fp, MAX_PATH)) g_fh = CreateFileA(fp, GENERIC_WRITE, FILE_SHARE_READ, 0, CREATE_ALWAYS, 0, 0); }
    char e[32]; if (GetEnvironmentVariableA("OBLIVION_D3D_LOG_LEVEL", e, 32)) g_level = atoi(e); if (GetEnvironmentVariableA("OBLIVION_D3D_LOG_FROM", e, 32)) g_logFrom = (unsigned)atoi(e); if (GetEnvironmentVariableA("OBLIVION_D3D_QWRAP", e, 32)) g_qwrap = atoi(e); if (GetEnvironmentVariableA("OBLIVION_D3D_RTCLEAR", e, 32)) g_rtclear = atoi(e); if (GetEnvironmentVariableA("OBLIVION_D3D_DRAWDUMP_TEXHASH", e, 32)) g_ddTexHash = atoi(e);
    if (GetEnvironmentVariableA("OBLIVION_D3D_LOG_SYNC", e, 32)) g_sync = atoi(e);
    if (GetEnvironmentVariableA("OBLIVION_D3D_PTRMASK", e, 32)) g_ptrmask = atoi(e) != 0;
    if (GetEnvironmentVariableA("OBLIVION_D3D_CPTRMASK", e, 32)) g_cptrmask = atoi(e) != 0;
    { char cp[MAX_PATH]; if (GetEnvironmentVariableA("OBLIVION_D3D_CAPS", cp, MAX_PATH)) caps_load(cp); }
    { char cp[MAX_PATH]; if (GetEnvironmentVariableA("OBLIVION_D3D_CAPSBLOB", cp, MAX_PATH)) caps_blob_load(cp); }
    { char dh[8]; if (GetEnvironmentVariableA("OBLIVION_D3D_DRAWHASH", dh, 8)) g_drawHash = atoi(dh) != 0; }
    { char th[8]; if (GetEnvironmentVariableA("OBLIVION_D3D_TEXHASH", th, 8)) g_texHash = atoi(th) != 0; }
    { char sc[8]; if (GetEnvironmentVariableA("OBLIVION_D3D_SCRUB", sc, 8)) g_scrub = atoi(sc) != 0; }
    { char fp[8]; if (GetEnvironmentVariableA("OBLIVION_D3D_FPU_PRESERVE", fp, 8)) g_fpuPreserve = atoi(fp) != 0; }
    if (GetEnvironmentVariableA("OBLIVION_D3D_RENDER", e, 32)) g_render = atoi(e) != 0;
    if (GetEnvironmentVariableA("OBLIVION_D3D_RENDER_WINDOW", e, 32)) g_skipdraw = atoi(e);
    if (GetEnvironmentVariableA("OBLIVION_D3D_RENDER_OCCLUSION_WINDOW", e, 32)) g_occWindow = atoi(e);
    if (GetEnvironmentVariableA("OBLIVION_D3D_RENDER_RT_CREATE", e, 32)) g_renderOnRtCreate = atoi(e) != 0;
    { char rfr[8192]; if (GetEnvironmentVariableA("OBLIVION_D3D_RENDER_FRAMES", rfr, sizeof rfr)) for (char *q = rfr; *q && g_nrender < 1024;) { while (*q == ' ' || *q == ',') q++; if (*q) { g_renderFrames[g_nrender++] = (unsigned)atoi(q); while (*q && *q != ',') q++; } } }
    if (GetEnvironmentVariableA("OBLIVION_D3D_DEVTYPE", e, 32)) g_devtype = (e[0] == 'h' || e[0] == 'H') ? 1 : 2;
    GetEnvironmentVariableA("OBLIVION_D3D_DRAWDUMP", g_dd, MAX_PATH); GetEnvironmentVariableA("OBLIVION_D3D_HAIRLOG", g_hl, MAX_PATH); { char t3[8]; if (GetEnvironmentVariableA("OBLIVION_D3D_FFDUP", t3, 8)) g_ffdup = atoi(t3) != 0; } { char t2[16]; if (GetEnvironmentVariableA("OBLIVION_D3D_HAIRSKIP", t2, 16)) g_hlSkip = (unsigned)strtoul(t2, 0, 0); } { char t[8]; g_selftest = GetEnvironmentVariableA("OBLIVION_D3D_SELFTEST", t, 8) ? atoi(t) : 0; g_rebind = GetEnvironmentVariableA("OBLIVION_D3D_REBIND", t, 8) ? atoi(t) : 0; g_ddReplay = GetEnvironmentVariableA("OBLIVION_D3D_REPLAY", t, 8) ? atoi(t) : 0; g_ddVtx = GetEnvironmentVariableA("OBLIVION_D3D_DRAWDUMP_VTX", t, 8) ? atoi(t) : 0;  char bl[512]; if (GetEnvironmentVariableA("OBLIVION_D3D_DRAWDUMP_BMPS", bl, 512)) for (char *q = bl; *q && g_ddNb < 64;) { while (*q == ' ' || *q == ',') q++; if (*q) { g_ddBmps[g_ddNb++] = atoi(q); while (*q && *q != ',') q++; } } }
    if (GetEnvironmentVariableA("OBLIVION_SHOT_DIR", g_shotDir, MAX_PATH)) { CreateDirectoryA(g_shotDir, 0); GetEnvironmentVariableA("OBLIVION_SHOT_TAG", g_shotTag, 64); char fr[1024]; if (GetEnvironmentVariableA("OBLIVION_SHOT_FRAMES", fr, 1024)) for (char *q = fr; *q && g_nshot < 256;) { while (*q == ' ' || *q == ',') q++; if (*q) { g_shotFrames[g_nshot++] = (unsigned)atoi(q); while (*q && *q != ',') q++; } } }
    if (GetEnvironmentVariableA("OBLIVION_FRAME_MS", e, 32)) g_frameMs = atoi(e);
    if (GetEnvironmentVariableA("OBLIVION_STANDIN_EXIT_FRAME", e, 32)) g_exitFrame = (unsigned)atoi(e);
    st_init(); ls_init();
    INIT(K_D3D, t_d3d); INIT(K_DEV, t_dev); INIT(K_SC, t_sc); INIT(K_TEX, t_tex); INIT(K_CUBE, t_cube); INIT(K_VOL, t_vol); INIT(K_SURF, t_surf);
    INIT(K_VB, t_buf); g_vt[K_IB] = g_vt[K_VB]; g_tab[K_IB] = t_buf; g_tabn[K_IB] = 0;
    INIT(K_VDECL, t_blob); INIT(K_VS, t_blob); INIT(K_PS, t_blob); INIT(K_QUERY, t_query); INIT(K_SB, t_sb);
}

extern "C" void *__stdcall Direct3DCreate9(unsigned sdk) {
    init_all(); EnterCriticalSection(&g_log.cs);
    if (!g_d3d) { g_d3d = newobj(K_D3D);
        if (g_render) { char sd[MAX_PATH]; GetSystemDirectoryA(sd, MAX_PATH); lstrcatA(sd, "\\d3d9.dll"); { char rp[MAX_PATH]; if (GetEnvironmentVariableA("OBLIVION_REAL_D3D9", rp, MAX_PATH)) lstrcpyA(sd, rp); } HMODULE m = LoadLibraryA(sd); g_realCreate = m ? (void *(__stdcall *)(unsigned))GetProcAddress(m, "Direct3DCreate9") : 0; g_realSdk = sdk; start_render_thread(); g_d3d->real = g_realD3D; if (!g_realD3D) g_render = 0; } }
    else g_d3d->refs++;
    if (g_log.on) { char l[128]; int n = sprintf(l, "F%u Direct3DCreate9 %X = #%d\n", g_frame, sdk, g_d3d->id); g_log.put(l, n); }
    LeaveCriticalSection(&g_log.cs); return g_d3d;
}
BOOL WINAPI DllMain(HINSTANCE h, DWORD why, LPVOID) {
    if (why == DLL_PROCESS_ATTACH) { DisableThreadLibraryCalls(h); init_all(); }
    else if (why == DLL_PROCESS_DETACH) { st_exit(); g_log.flush(); dump_counts(); }
    return TRUE;
}

















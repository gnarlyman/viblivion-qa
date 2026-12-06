// 64-bit deterministic QA proxy shim for SDL2.dll ("Tier-2" harness).
// Placed at <sandbox>\viblivion\SDL2.dll with the original renamed to SDL2_real.dll.
// All non-wrapped SDL2 exports are forwarded via vib_sdl2_shim.def -> SDL2_real.<sym>.
//
// Activated only when VIBQA_SHIM_ENABLED=1. Otherwise acts as a transparent pass-through.
//
// Env vars:
//   VIBQA_SHIM_ENABLED=1          Enable virtual clock + raw input replay
//   VIBQA_SHIM_FPS=<n>            Virtual FPS rate in Hz (1..1000, default: 60)
//   VIBQA_INPUT_SCRIPT=<path>     Frame-numbered input script (<frame> mouse_move|mouse_button|key_down|key_up|text)
//   VIBQA_ANCHOR_MODE=world|boot  "world" (default): script frames are 0-based since Harness.log "in world"
//                                 "boot": script frames are 0-based since first presented frame
//   VIBQA_RETAIL_WORLD_FRAME=<n>  Optional offset subtracted from script frames in world mode (default 0)
//   VIBQA_EXIT_FRAME=<n>          Optional safety-net frame (relative to anchor) to push SDL_QUIT
//   VIBQA_SHIM_LOG=<path>         Optional path for shim.log (default: "shim.log" in cwd)

#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "vib_sdl2_forwards.inc"

// ---- Minimal SDL2-2.30 ABI definitions (no external SDL header dependency) ----

typedef uint8_t  Uint8;
typedef uint16_t Uint16;
typedef uint32_t Uint32;
typedef int32_t  Sint32;
typedef uint64_t Uint64;

enum {
    SDL_QUIT_EVENT            = 0x100,
    SDL_WINDOWEVENT_ID        = 0x200,
    SDL_KEYDOWN_EVENT         = 0x300,
    SDL_KEYUP_EVENT           = 0x301,
    SDL_MOUSEMOTION_EVENT     = 0x400,
    SDL_MOUSEBUTTONDOWN_EVENT = 0x401,
    SDL_MOUSEBUTTONUP_EVENT   = 0x402,
    SDL_MOUSEWHEEL_EVENT      = 0x403,

    SDL_WINDOWEVENT_FOCUS_GAINED = 12,
    SDL_WINDOWEVENT_FOCUS_LOST   = 13,

    SDL_WINDOW_MINIMIZED   = 0x00000040u,
    SDL_WINDOW_INPUT_FOCUS = 0x00000200u,
    SDL_WINDOW_MOUSE_FOCUS = 0x00000400u,

    SDL_ADDEVENT  = 0,
    SDL_PEEKEVENT = 1,
    SDL_GETEVENT  = 2,

    SDL_NUM_SCANCODES_VAL = 512,
};

struct SDL_Keysym_Abi {
    int32_t scancode;
    int32_t sym;
    Uint16  mod;
    Uint32  unused;
};

struct SDL_KeyboardEvent_Abi {
    Uint32 type;
    Uint32 timestamp;
    Uint32 windowID;
    Uint8  state;
    Uint8  repeat;
    Uint8  padding2;
    Uint8  padding3;
    SDL_Keysym_Abi keysym;
};

struct SDL_WindowEvent_Abi {
    Uint32 type;
    Uint32 timestamp;
    Uint32 windowID;
    Uint8  event;
    Uint8  padding1;
    Uint8  padding2;
    Uint8  padding3;
    Sint32 data1;
    Sint32 data2;
};

struct SDL_MouseButtonEvent_Abi {
    Uint32 type;
    Uint32 timestamp;
    Uint32 windowID;
    Uint32 which;
    Uint8  button;
    Uint8  state;
    Uint8  clicks;
    Uint8  padding1;
    Sint32 x;
    Sint32 y;
};

union SDL_Event_Abi {
    Uint32 type;
    SDL_WindowEvent_Abi window;
    SDL_KeyboardEvent_Abi key;
    SDL_MouseButtonEvent_Abi button;
    Uint8 padding[56];
};

static_assert(sizeof(SDL_Event_Abi) == 56, "SDL_Event size mismatch");

// ---- Vulkan minimal typedefs ----
typedef void (*PFN_vkVoidFunction)(void);
typedef PFN_vkVoidFunction (__stdcall *PFN_vkGetInstanceProcAddr)(void* instance, const char* pName);
typedef PFN_vkVoidFunction (__stdcall *PFN_vkGetDeviceProcAddr)(void* device, const char* pName);
typedef int32_t (__stdcall *PFN_vkQueuePresentKHR)(void* queue, const void* pPresentInfo);

// ---- Real SDL2 function pointers ----
typedef Uint64 (*PFN_SDL_GetPerformanceCounter)(void);
typedef Uint64 (*PFN_SDL_GetPerformanceFrequency)(void);
typedef void*  (*PFN_SDL_Vulkan_GetVkGetInstanceProcAddr)(void);
typedef void   (*PFN_SDL_PumpEvents)(void);
typedef int    (*PFN_SDL_PeepEvents)(SDL_Event_Abi* events, int numevents, int action, Uint32 minType, Uint32 maxType);
typedef int    (*PFN_SDL_PushEvent)(SDL_Event_Abi* event);
typedef const Uint8* (*PFN_SDL_GetKeyboardState)(int* numkeys);
typedef Uint32 (*PFN_SDL_GetRelativeMouseState)(int* x, int* y);
typedef Uint32 (*PFN_SDL_GetWindowFlags)(void* window);
typedef void*  (*PFN_SDL_CreateWindow)(const char* title, int x, int y, int w, int h, Uint32 flags);

static HMODULE g_hSelf = nullptr;
static HMODULE g_hRealSdl = nullptr;

static PFN_SDL_GetPerformanceCounter           g_realSdlGetPerfCounter = nullptr;
static PFN_SDL_GetPerformanceFrequency         g_realSdlGetPerfFreq = nullptr;
static PFN_SDL_Vulkan_GetVkGetInstanceProcAddr g_realSdlVkGetInstProc = nullptr;
static PFN_SDL_PumpEvents                      g_realSdlPumpEvents = nullptr;
static PFN_SDL_PeepEvents                      g_realSdlPeepEvents = nullptr;
static PFN_SDL_PushEvent                       g_realSdlPushEvent = nullptr;
static PFN_SDL_GetKeyboardState                g_realSdlGetKeyboardState = nullptr;
static PFN_SDL_GetRelativeMouseState           g_realSdlGetRelMouseState = nullptr;
static PFN_SDL_GetWindowFlags                  g_realSdlGetWindowFlags = nullptr;
static PFN_SDL_CreateWindow                    g_realSdlCreateWindow = nullptr;

// Real Vulkan pointers
static PFN_vkGetInstanceProcAddr g_realVkGetInstanceProcAddr = nullptr;
static PFN_vkGetDeviceProcAddr   g_realVkGetDeviceProcAddr = nullptr;
static PFN_vkQueuePresentKHR     g_realVkQueuePresentKHR = nullptr;

// Real Win32 time pointers
typedef BOOL  (WINAPI *PFN_QPC)(LARGE_INTEGER*);
typedef DWORD (WINAPI *PFN_GetTickCount)(void);
typedef ULONGLONG (WINAPI *PFN_GetTickCount64)(void);
typedef VOID  (WINAPI *PFN_GetSystemTimeAsFileTime)(LPFILETIME);
typedef VOID  (WINAPI *PFN_GetSystemTime)(LPSYSTEMTIME);
typedef VOID  (WINAPI *PFN_GetLocalTime)(LPSYSTEMTIME);
typedef FARPROC (WINAPI *PFN_GetProcAddress)(HMODULE, LPCSTR);

static PFN_QPC                     g_realQPC = nullptr;
static PFN_GetTickCount            g_realGetTickCount = nullptr;
static PFN_GetTickCount64          g_realGetTickCount64 = nullptr;
static PFN_GetSystemTimeAsFileTime g_realGetSysTimeFT = nullptr;
static PFN_GetSystemTime           g_realGetSysTime = nullptr;
static PFN_GetLocalTime            g_realGetLocalTime = nullptr;
static PFN_GetProcAddress          g_realGetProcAddress = nullptr;

// ---- Minimal OpenAL ABI definitions for virtual-clock callback audio ----
typedef int32_t  ALint;
typedef uint32_t ALuint;
typedef int32_t  ALsizei;
typedef int32_t  ALenum;
typedef void     ALvoid;
typedef ALsizei (*PFN_ALBufferCallbackSOFT)(ALvoid* userptr, ALvoid* sampledata, ALsizei numbytes);
typedef void    (*PFN_alBufferCallbackSOFT)(ALuint buffer, ALenum format, ALsizei freq, PFN_ALBufferCallbackSOFT callback, ALvoid* userptr);
typedef void*   (*PFN_alGetProcAddress)(const char* fname);
typedef void    (*PFN_alDeleteBuffers)(ALsizei n, const ALuint* buffers);
typedef void    (*PFN_alDeleteSources)(ALsizei n, const ALuint* sources);
typedef void    (*PFN_alSourcei)(ALuint source, ALenum param, ALint value);
typedef void    (*PFN_alSourcePlay)(ALuint source);
typedef void    (*PFN_alSourceStop)(ALuint source);
typedef void    (*PFN_alSourcePause)(ALuint source);
typedef void    (*PFN_alGetSourcei)(ALuint source, ALenum param, ALint* value);

enum {
    SHIM_AL_BUFFER           = 0x1009,
    SHIM_AL_SOURCE_STATE     = 0x1010,
    SHIM_AL_INITIAL          = 0x1011,
    SHIM_AL_PLAYING          = 0x1012,
    SHIM_AL_PAUSED           = 0x1013,
    SHIM_AL_STOPPED          = 0x1014,
    SHIM_AL_FORMAT_MONO8     = 0x1100,
    SHIM_AL_FORMAT_MONO16    = 0x1101,
    SHIM_AL_FORMAT_STEREO8   = 0x1102,
    SHIM_AL_FORMAT_STEREO16  = 0x1103,
};

static HMODULE              g_hRealOpenAL = nullptr;
static PFN_alGetProcAddress g_realAlGetProcAddress = nullptr;
static PFN_alDeleteBuffers  g_realAlDeleteBuffers = nullptr;
static PFN_alDeleteSources  g_realAlDeleteSources = nullptr;
static PFN_alSourcei        g_realAlSourcei = nullptr;
static PFN_alSourcePlay     g_realAlSourcePlay = nullptr;
static PFN_alSourceStop     g_realAlSourceStop = nullptr;
static PFN_alSourcePause    g_realAlSourcePause = nullptr;
static PFN_alGetSourcei     g_realAlGetSourcei = nullptr;

struct VirtualAlBuffer {
    ALuint buffer;
    uint32_t freq;
    uint32_t blockAlign;
    PFN_ALBufferCallbackSOFT callback;
    ALvoid* userptr;
    bool inUse;
};

struct VirtualAlSource {
    ALuint source;
    ALuint buffer;
    ALint state;
    uint64_t sampleRem;
    bool inUse;
};

static const int kMaxVirtualAlSlots = 512;
static CRITICAL_SECTION g_alCs;
static VirtualAlBuffer g_alBufs[kMaxVirtualAlSlots];
static VirtualAlSource g_alSrcs[kMaxVirtualAlSlots];

// ---- Shim state ----
static bool   g_enabled = false;
static bool   g_bootAnchor = false;
static DWORD  g_mainTid = 0;
static LONG64 g_virtualFps = 60;
static LONGLONG g_realQpf = 10000000LL;
static LONGLONG g_baseQpc = 0;
static ULONGLONG g_baseTick = 0;

static volatile LONG64 g_frame = 0;
static LONG64 g_lastQpcFrame = -1;
static uint32_t g_sameFrameQpcCalls = 0;
static LONG64 g_lastTickFrame = -1;
static uint32_t g_sameFrameTickCalls = 0;

static bool   g_worldAnchored = false;
static LONG64 g_worldAnchorFrame = 0;
static LONG64 g_retailWorldOffset = 0;
static LONG64 g_exitFrame = -1;
static bool   g_exitSent = false;
static DWORD  g_harnessLogLastSize = 0;

// ---- Logging ----
static CRITICAL_SECTION g_logCs;
static HANDLE g_logFile = INVALID_HANDLE_VALUE;

static void ShimLog(const char* fmt, ...) {
    if (g_logFile == INVALID_HANDLE_VALUE)
        return;
    char buf[512];
    va_list ap;
    va_start(ap, fmt);
    int n = _vsnprintf_s(buf, sizeof(buf) - 2, _TRUNCATE, fmt, ap);
    va_end(ap);
    if (n <= 0)
        return;
    if (buf[n - 1] != '\n') {
        buf[n++] = '\n';
        buf[n] = '\0';
    }
    EnterCriticalSection(&g_logCs);
    DWORD written = 0;
    WriteFile(g_logFile, buf, (DWORD)n, &written, nullptr);
    LeaveCriticalSection(&g_logCs);
}

// ---- DIK -> SDL Scancode table (exact inverse of InputSDL.cpp s_akKeyMap) ----
static uint16_t g_dikToScancode[256];

static void InitDikTable() {
    memset(g_dikToScancode, 0, sizeof(g_dikToScancode));
    static const struct { uint8_t dik; uint16_t sc; } kMap[] = {
        { 0x01, 41  }, // ESCAPE
        { 0x02, 30  }, { 0x03, 31  }, { 0x04, 32  }, { 0x05, 33  }, { 0x06, 34  },
        { 0x07, 35  }, { 0x08, 36  }, { 0x09, 37  }, { 0x0A, 38  }, { 0x0B, 39  }, // 1..0
        { 0x0C, 45  }, { 0x0D, 46  }, { 0x0E, 42  }, { 0x0F, 43  }, // - = BACKSPACE TAB
        { 0x10, 20  }, { 0x11, 26  }, { 0x12, 8   }, { 0x13, 21  }, { 0x14, 23  },
        { 0x15, 28  }, { 0x16, 24  }, { 0x17, 12  }, { 0x18, 18  }, { 0x19, 19  }, // Q..P
        { 0x1A, 47  }, { 0x1B, 48  }, { 0x1C, 40  }, { 0x1D, 224 }, // [ ] RETURN LCTRL
        { 0x1E, 4   }, { 0x1F, 22  }, { 0x20, 7   }, { 0x21, 9   }, { 0x22, 10  },
        { 0x23, 11  }, { 0x24, 13  }, { 0x25, 14  }, { 0x26, 15  }, // A..L
        { 0x27, 51  }, { 0x28, 52  }, { 0x29, 53  }, { 0x2A, 225 }, { 0x2B, 49  }, // ; ' ` LSHIFT backslash
        { 0x2C, 29  }, { 0x2D, 27  }, { 0x2E, 6   }, { 0x2F, 25  }, { 0x30, 5   },
        { 0x31, 17  }, { 0x32, 16  }, // Z..M
        { 0x33, 54  }, { 0x34, 55  }, { 0x35, 56  }, { 0x36, 229 }, { 0x37, 85  }, // , . / RSHIFT KP_*
        { 0x38, 226 }, { 0x39, 44  }, { 0x3A, 57  }, // LALT SPACE CAPSLOCK
        { 0x3B, 58  }, { 0x3C, 59  }, { 0x3D, 60  }, { 0x3E, 61  }, { 0x3F, 62  },
        { 0x40, 63  }, { 0x41, 64  }, { 0x42, 65  }, { 0x43, 66  }, { 0x44, 67  }, // F1..F10
        { 0x45, 83  }, { 0x46, 71  }, // NUMLOCK SCROLLLOCK
        { 0x47, 95  }, { 0x48, 96  }, { 0x49, 97  }, { 0x4A, 86  }, { 0x4B, 92  },
        { 0x4C, 93  }, { 0x4D, 94  }, { 0x4E, 87  }, { 0x4F, 89  }, { 0x50, 90  },
        { 0x51, 91  }, { 0x52, 98  }, { 0x53, 99  }, // KP
        { 0x57, 68  }, { 0x58, 69  }, // F11 F12
        { 0x9C, 88  }, { 0x9D, 228 }, { 0xB5, 84  }, { 0xB7, 70  }, { 0xB8, 230 },
        { 0xC5, 72  }, { 0xC7, 74  }, { 0xC8, 82  }, { 0xC9, 75  }, { 0xCB, 80  },
        { 0xCD, 79  }, { 0xCF, 77  }, { 0xD0, 81  }, { 0xD1, 78  }, { 0xD2, 73  },
        { 0xD3, 76  },
    };
    for (size_t i = 0; i < sizeof(kMap) / sizeof(kMap[0]); ++i)
        g_dikToScancode[kMap[i].dik] = kMap[i].sc;
}

// ---- Scripted input storage ----
enum EvType {
    EV_KEY_DOWN = 0,
    EV_KEY_UP   = 1,
    EV_MOUSE_MOVE = 2,
    EV_MOUSE_BTN_DOWN = 3,
    EV_MOUSE_BTN_UP   = 4,
};

struct ScriptEv {
    LONG64 frame;
    int type;
    int a;
    int b;
};

static ScriptEv* g_events = nullptr;
static int g_numEvents = 0;
static int g_capEvents = 0;
static int g_evCursor = 0;

// Synthetic device state
static Uint8  g_keyState[SDL_NUM_SCANCODES_VAL];
static int    g_mouseDx = 0;
static int    g_mouseDy = 0;
static Uint32 g_mouseBtnMask = 0;

// Synthetic SDL_Event ring queue (delivered via SDL_PeepEvents)
static const int kSynthQueueCap = 256;
static SDL_Event_Abi g_synthQ[kSynthQueueCap];
static int g_synthHead = 0;
static int g_synthCount = 0;

static void PushSynthEvent(const SDL_Event_Abi& ev) {
    if (g_synthCount >= kSynthQueueCap)
        return;
    g_synthQ[(g_synthHead + g_synthCount) % kSynthQueueCap] = ev;
    ++g_synthCount;
}

static bool PopSynthEvent(SDL_Event_Abi& out) {
    if (g_synthCount <= 0)
        return false;
    out = g_synthQ[g_synthHead];
    g_synthHead = (g_synthHead + 1) % kSynthQueueCap;
    --g_synthCount;
    return true;
}

static void AddEvent(LONG64 frame, int type, int a, int b) {
    if (g_numEvents == g_capEvents) {
        int newCap = g_capEvents ? g_capEvents * 2 : 256;
        ScriptEv* next = (ScriptEv*)realloc(g_events, (size_t)newCap * sizeof(ScriptEv));
        if (!next)
            return;
        g_events = next;
        g_capEvents = newCap;
    }
    g_events[g_numEvents++] = { frame, type, a, b };
}

static void TextCharToDik(char c, int* dik, int* shift) {
    static const char* row1 = "qwertyuiop";
    static const char* row2 = "asdfghjkl";
    static const char* row3 = "zxcvbnm";
    *shift = 0;
    *dik = 0;
    if (c >= 'A' && c <= 'Z') {
        *shift = 1;
        c = (char)(c - 'A' + 'a');
    }
    const char* p = nullptr;
    if (c >= 'a' && c <= 'z') {
        if ((p = strchr(row1, c))) *dik = 0x10 + (int)(p - row1);
        else if ((p = strchr(row2, c))) *dik = 0x1E + (int)(p - row2);
        else if ((p = strchr(row3, c))) *dik = 0x2C + (int)(p - row3);
        return;
    }
    if (c >= '1' && c <= '9') { *dik = 2 + (c - '1'); return; }
    if (c == '0') { *dik = 0x0B; return; }
    static const char* sh = "!@#$%^&*()";
    if (c && (p = strchr(sh, c))) { *shift = 1; *dik = 2 + (int)(p - sh); return; }
    switch (c) {
        case ' ':  *dik = 0x39; break;
        case '\n': *dik = 0x1C; break;
        case '-':  *dik = 0x0C; break;
        case '_':  *dik = 0x0C; *shift = 1; break;
        case '=':  *dik = 0x0D; break;
        case '+':  *dik = 0x0D; *shift = 1; break;
        case '[':  *dik = 0x1A; break;
        case '{':  *dik = 0x1A; *shift = 1; break;
        case ']':  *dik = 0x1B; break;
        case '}':  *dik = 0x1B; *shift = 1; break;
        case ';':  *dik = 0x27; break;
        case ':':  *dik = 0x27; *shift = 1; break;
        case '\'': *dik = 0x28; break;
        case '"':  *dik = 0x28; *shift = 1; break;
        case ',':  *dik = 0x33; break;
        case '<':  *dik = 0x33; *shift = 1; break;
        case '.':  *dik = 0x34; break;
        case '>':  *dik = 0x34; *shift = 1; break;
        case '/':  *dik = 0x35; break;
        case '?':  *dik = 0x35; *shift = 1; break;
        case '\\': *dik = 0x2B; break;
        case '|':  *dik = 0x2B; *shift = 1; break;
        case '`':  *dik = 0x29; break;
        case '~':  *dik = 0x29; *shift = 1; break;
    }
}

static void LoadInputScript() {
    char path[MAX_PATH] = {};
    DWORD n = GetEnvironmentVariableA("VIBQA_INPUT_SCRIPT", path, sizeof(path));
    if (n == 0 || n >= sizeof(path))
        return;
    FILE* f = nullptr;
    if (fopen_s(&f, path, "r") != 0 || !f) {
        ShimLog("script: failed to open '%s'", path);
        return;
    }
    char line[1024];
    while (fgets(line, sizeof(line), f)) {
        char* p = line;
        while (*p == ' ' || *p == '\t') ++p;
        if (*p == '#' || *p == '\r' || *p == '\n' || !*p)
            continue;
        char* e = nullptr;
        LONG64 fr = _strtoi64(p, &e, 10);
        if (e == p)
            continue;
        p = e;
        while (*p == ' ' || *p == '\t') ++p;
        char verb[32] = {};
        int vn = 0;
        while (*p && *p != ' ' && *p != '\t' && *p != '\r' && *p != '\n' && vn < 31)
            verb[vn++] = *p++;
        verb[vn] = '\0';
        while (*p == ' ' || *p == '\t') ++p;

        LONG64 adj = g_bootAnchor ? fr : (fr - g_retailWorldOffset);
        if (adj < 0)
            continue;

        if (strcmp(verb, "key_down") == 0) {
            AddEvent(adj, EV_KEY_DOWN, (int)strtol(p, nullptr, 0), 0);
        } else if (strcmp(verb, "key_up") == 0) {
            AddEvent(adj, EV_KEY_UP, (int)strtol(p, nullptr, 0), 0);
        } else if (strcmp(verb, "mouse_move") == 0) {
            int dx = (int)strtol(p, &e, 0);
            int dy = (int)strtol(e, nullptr, 0);
            AddEvent(adj, EV_MOUSE_MOVE, dx, dy);
        } else if (strcmp(verb, "mouse_button") == 0) {
            int b = (int)strtol(p, &e, 0);
            while (*e == ' ' || *e == '\t') ++e;
            bool down = (strncmp(e, "down", 4) == 0);
            AddEvent(adj, down ? EV_MOUSE_BTN_DOWN : EV_MOUSE_BTN_UP, b, 0);
        } else if (strcmp(verb, "text") == 0) {
            size_t len = strlen(p);
            while (len > 0 && (p[len - 1] == '\n' || p[len - 1] == '\r'))
                p[--len] = '\0';
            ShimLog("script: text f=%lld %s", (long long)adj, p);
            LONG64 at = adj;
            for (size_t i = 0; i < len; ++i) {
                int dik = 0, sh = 0;
                TextCharToDik(p[i], &dik, &sh);
                if (!dik) continue;
                if (sh) AddEvent(at, EV_KEY_DOWN, 0x2A, 0);
                AddEvent(at, EV_KEY_DOWN, dik, 0);
                AddEvent(at + 1, EV_KEY_UP, dik, 0);
                if (sh) AddEvent(at + 1, EV_KEY_UP, 0x2A, 0);
                at += 2;
            }
        }
    }
    fclose(f);
    // Stable insertion sort by frame
    for (int i = 1; i < g_numEvents; ++i) {
        ScriptEv x = g_events[i];
        int j = i - 1;
        while (j >= 0 && g_events[j].frame > x.frame) {
            g_events[j + 1] = g_events[j];
            --j;
        }
        g_events[j + 1] = x;
    }
    ShimLog("script: loaded %d events from '%s' (anchor=%s offset=%lld)",
            g_numEvents, path, g_bootAnchor ? "boot" : "world", (long long)g_retailWorldOffset);
}

// ---- Virtual FPS clock helpers ----
static LONGLONG VirtualQpcForFrame(LONG64 frame) {
    // Exact N Hz without 64-bit overflow: (frame / fps) * freq + ((frame % fps) * freq) / fps
    LONGLONG fps  = g_virtualFps > 0 ? g_virtualFps : 60;
    LONGLONG secs = frame / fps;
    LONGLONG rem  = frame % fps;
    return g_baseQpc + secs * g_realQpf + (rem * g_realQpf) / fps;
}

static ULONGLONG VirtualTickForFrame(LONG64 frame) {
    LONGLONG fps = g_virtualFps > 0 ? g_virtualFps : 60;
    return g_baseTick + (ULONGLONG)((frame * 1000LL) / fps);
}

static BOOL WINAPI HkQPC(LARGE_INTEGER* lpPerfCount) {
    if (!g_enabled || GetCurrentThreadId() != g_mainTid) {
        return g_realQPC(lpPerfCount);
    }
    LONG64 f = g_frame;
    if (f != g_lastQpcFrame) {
        g_lastQpcFrame = f;
        g_sameFrameQpcCalls = 0;
    } else {
        ++g_sameFrameQpcCalls;
    }
    LONGLONG val = VirtualQpcForFrame(f);
    // Spin-wait safety valve: only advance intra-frame time if a loop polls QPC > 64 times in one frame.
    if (g_sameFrameQpcCalls > 64) {
        val += (LONGLONG)(g_sameFrameQpcCalls - 64) * (g_realQpf / 10000LL);
    }
    if (lpPerfCount)
        lpPerfCount->QuadPart = val;
    return TRUE;
}

static DWORD WINAPI HkGetTickCount(void) {
    if (!g_enabled || GetCurrentThreadId() != g_mainTid) {
        return g_realGetTickCount();
    }
    LONG64 f = g_frame;
    if (f != g_lastTickFrame) {
        g_lastTickFrame = f;
        g_sameFrameTickCalls = 0;
    } else {
        ++g_sameFrameTickCalls;
    }
    ULONGLONG ms = VirtualTickForFrame(f);
    if (g_sameFrameTickCalls > 64) {
        ms += (ULONGLONG)(g_sameFrameTickCalls - 64);
    }
    return (DWORD)ms;
}

static ULONGLONG WINAPI HkGetTickCount64(void) {
    if (!g_enabled || GetCurrentThreadId() != g_mainTid) {
        return g_realGetTickCount64();
    }
    LONG64 f = g_frame;
    ULONGLONG ms = VirtualTickForFrame(f);
    return ms;
}

// Fixed wall-clock matching Retail standin binkw32.cpp (OBLIVION_FIXED_CLOCK=1):
// FILETIME = 127900000000000000ULL + (100s + frame * 1/fps) * 10_000_000.
// Gives srand((UInt32)time(0)) in GlobalFunc.cpp a deterministic epoch matching Retail.
static ULONGLONG VirtualFileTimeForFrame(LONG64 frame) {
    ULONGLONG fps = (ULONGLONG)(g_virtualFps > 0 ? g_virtualFps : 60);
    ULONGLONG us = 100000000ULL + ((ULONGLONG)frame * 1000000ULL) / fps;
    return 127900000000000000ULL + us * 10ULL;
}

static VOID WINAPI HkGetSystemTimeAsFileTime(LPFILETIME lpSystemTimeAsFileTime) {
    if (!g_enabled || !lpSystemTimeAsFileTime) {
        if (g_realGetSysTimeFT)
            g_realGetSysTimeFT(lpSystemTimeAsFileTime);
        return;
    }
    ULONGLONG v = VirtualFileTimeForFrame(g_frame);
    lpSystemTimeAsFileTime->dwLowDateTime  = (DWORD)(v & 0xFFFFFFFFULL);
    lpSystemTimeAsFileTime->dwHighDateTime = (DWORD)(v >> 32);
}

static VOID WINAPI HkGetSystemTime(LPSYSTEMTIME lpSystemTime) {
    if (!g_enabled || !lpSystemTime) {
        if (g_realGetSysTime)
            g_realGetSysTime(lpSystemTime);
        return;
    }
    FILETIME ft;
    HkGetSystemTimeAsFileTime(&ft);
    FileTimeToSystemTime(&ft, lpSystemTime);
}

static VOID WINAPI HkGetLocalTime(LPSYSTEMTIME lpSystemTime) {
    if (!g_enabled || !lpSystemTime) {
        if (g_realGetLocalTime)
            g_realGetLocalTime(lpSystemTime);
        return;
    }
    HkGetSystemTime(lpSystemTime);
}

// MSVC 2022 /MT UCRT time(0) resolves GetSystemTimePreciseAsFileTime dynamically via GetProcAddress.
// Intercept it so srand((UInt32)time(0)) in GlobalFunc.cpp gets the deterministic virtual epoch.
static FARPROC WINAPI HkGetProcAddress(HMODULE hModule, LPCSTR lpProcName) {
    if (g_enabled && lpProcName && ((uintptr_t)lpProcName > 0xFFFF)) {
        if (strcmp(lpProcName, "GetSystemTimePreciseAsFileTime") == 0 ||
            strcmp(lpProcName, "GetSystemTimeAsFileTime") == 0) {
            return (FARPROC)&HkGetSystemTimeAsFileTime;
        }
    }
    return g_realGetProcAddress ? g_realGetProcAddress(hModule, lpProcName)
                                : GetProcAddress(hModule, lpProcName);
}

// ---- Virtual-clock OpenAL callback audio (matches Retail dsound.cpp 1/fps per frame) ----
static bool EnsureRealOpenAL() {
    if (g_hRealOpenAL)
        return true;
    wchar_t path[MAX_PATH + 32] = {};
    DWORD n = GetModuleFileNameW(g_hSelf, path, MAX_PATH);
    while (n > 0 && path[n - 1] != L'\\' && path[n - 1] != L'/')
        --n;
    wcscpy_s(path + n, (sizeof(path) / sizeof(path[0])) - n, L"OpenAL32.dll");
    g_hRealOpenAL = LoadLibraryW(path);
    if (!g_hRealOpenAL)
        g_hRealOpenAL = LoadLibraryW(L"OpenAL32.dll");
    if (!g_hRealOpenAL)
        return false;
    g_realAlGetProcAddress = (PFN_alGetProcAddress)GetProcAddress(g_hRealOpenAL, "alGetProcAddress");
    g_realAlDeleteBuffers  = (PFN_alDeleteBuffers)GetProcAddress(g_hRealOpenAL, "alDeleteBuffers");
    g_realAlDeleteSources  = (PFN_alDeleteSources)GetProcAddress(g_hRealOpenAL, "alDeleteSources");
    g_realAlSourcei        = (PFN_alSourcei)GetProcAddress(g_hRealOpenAL, "alSourcei");
    g_realAlSourcePlay     = (PFN_alSourcePlay)GetProcAddress(g_hRealOpenAL, "alSourcePlay");
    g_realAlSourceStop     = (PFN_alSourceStop)GetProcAddress(g_hRealOpenAL, "alSourceStop");
    g_realAlSourcePause    = (PFN_alSourcePause)GetProcAddress(g_hRealOpenAL, "alSourcePause");
    g_realAlGetSourcei     = (PFN_alGetSourcei)GetProcAddress(g_hRealOpenAL, "alGetSourcei");
    return true;
}

static uint32_t AlFormatBlockAlign(ALenum fmt) {
    switch (fmt) {
        case SHIM_AL_FORMAT_MONO8:    return 1;
        case SHIM_AL_FORMAT_MONO16:   return 2;
        case SHIM_AL_FORMAT_STEREO8:  return 2;
        case SHIM_AL_FORMAT_STEREO16: return 4;
        default:                      return 2;
    }
}

static VirtualAlBuffer* FindAlBuffer(ALuint buf, bool create) {
    if (!buf) return nullptr;
    VirtualAlBuffer* freeSlot = nullptr;
    for (int i = 0; i < kMaxVirtualAlSlots; ++i) {
        if (g_alBufs[i].inUse && g_alBufs[i].buffer == buf)
            return &g_alBufs[i];
        if (!g_alBufs[i].inUse && !freeSlot)
            freeSlot = &g_alBufs[i];
    }
    if (create && freeSlot) {
        memset(freeSlot, 0, sizeof(*freeSlot));
        freeSlot->buffer = buf;
        freeSlot->inUse = true;
        return freeSlot;
    }
    return nullptr;
}

static VirtualAlSource* FindAlSource(ALuint src, bool create) {
    if (!src) return nullptr;
    VirtualAlSource* freeSlot = nullptr;
    for (int i = 0; i < kMaxVirtualAlSlots; ++i) {
        if (g_alSrcs[i].inUse && g_alSrcs[i].source == src)
            return &g_alSrcs[i];
        if (!g_alSrcs[i].inUse && !freeSlot)
            freeSlot = &g_alSrcs[i];
    }
    if (create && freeSlot) {
        memset(freeSlot, 0, sizeof(*freeSlot));
        freeSlot->source = src;
        freeSlot->state = SHIM_AL_INITIAL;
        freeSlot->inUse = true;
        return freeSlot;
    }
    return nullptr;
}

static void HkAlBufferCallbackSOFT(ALuint buffer, ALenum format, ALsizei freq, PFN_ALBufferCallbackSOFT callback, ALvoid* userptr) {
    EnterCriticalSection(&g_alCs);
    VirtualAlBuffer* b = FindAlBuffer(buffer, true);
    if (b) {
        b->freq = freq > 0 ? (uint32_t)freq : 44100u;
        b->blockAlign = AlFormatBlockAlign(format);
        b->callback = callback;
        b->userptr = userptr;
    }
    LeaveCriticalSection(&g_alCs);
}

static void* HkAlGetProcAddress(const char* fname) {
    if (g_enabled && fname && strcmp(fname, "alBufferCallbackSOFT") == 0) {
        return (void*)HkAlBufferCallbackSOFT;
    }
    EnsureRealOpenAL();
    return g_realAlGetProcAddress ? g_realAlGetProcAddress(fname) : nullptr;
}

static void HkAlSourcei(ALuint source, ALenum param, ALint value) {
    if (g_enabled && param == SHIM_AL_BUFFER) {
        EnterCriticalSection(&g_alCs);
        if (value == 0) {
            VirtualAlSource* s = FindAlSource(source, false);
            if (s) {
                s->buffer = 0;
                s->state = SHIM_AL_STOPPED;
                s->inUse = false;
            }
            LeaveCriticalSection(&g_alCs);
            EnsureRealOpenAL();
            if (g_realAlSourcei) g_realAlSourcei(source, param, value);
            return;
        }
        VirtualAlBuffer* b = FindAlBuffer((ALuint)value, false);
        if (b && b->callback) {
            VirtualAlSource* s = FindAlSource(source, true);
            if (s) {
                s->buffer = (ALuint)value;
                s->state = SHIM_AL_INITIAL;
                s->sampleRem = 0;
            }
            LeaveCriticalSection(&g_alCs);
            return; // Keep callback buffer off real OpenAL mixer thread
        }
        LeaveCriticalSection(&g_alCs);
    }
    EnsureRealOpenAL();
    if (g_realAlSourcei) g_realAlSourcei(source, param, value);
}

static void HkAlSourcePlay(ALuint source) {
    if (g_enabled) {
        EnterCriticalSection(&g_alCs);
        VirtualAlSource* s = FindAlSource(source, false);
        if (s && s->buffer) {
            s->state = SHIM_AL_PLAYING;
            s->sampleRem = 0;
            LeaveCriticalSection(&g_alCs);
            return;
        }
        LeaveCriticalSection(&g_alCs);
    }
    EnsureRealOpenAL();
    if (g_realAlSourcePlay) g_realAlSourcePlay(source);
}

static void HkAlSourceStop(ALuint source) {
    if (g_enabled) {
        EnterCriticalSection(&g_alCs);
        VirtualAlSource* s = FindAlSource(source, false);
        if (s && s->buffer) {
            s->state = SHIM_AL_STOPPED;
            s->sampleRem = 0;
            LeaveCriticalSection(&g_alCs);
            return;
        }
        LeaveCriticalSection(&g_alCs);
    }
    EnsureRealOpenAL();
    if (g_realAlSourceStop) g_realAlSourceStop(source);
}

static void HkAlSourcePause(ALuint source) {
    if (g_enabled) {
        EnterCriticalSection(&g_alCs);
        VirtualAlSource* s = FindAlSource(source, false);
        if (s && s->buffer) {
            if (s->state == SHIM_AL_PLAYING)
                s->state = SHIM_AL_PAUSED;
            LeaveCriticalSection(&g_alCs);
            return;
        }
        LeaveCriticalSection(&g_alCs);
    }
    EnsureRealOpenAL();
    if (g_realAlSourcePause) g_realAlSourcePause(source);
}

static void HkAlGetSourcei(ALuint source, ALenum param, ALint* value) {
    if (g_enabled && param == SHIM_AL_SOURCE_STATE && value) {
        EnterCriticalSection(&g_alCs);
        VirtualAlSource* s = FindAlSource(source, false);
        if (s && s->buffer) {
            *value = s->state;
            LeaveCriticalSection(&g_alCs);
            return;
        }
        LeaveCriticalSection(&g_alCs);
    }
    EnsureRealOpenAL();
    if (g_realAlGetSourcei) g_realAlGetSourcei(source, param, value);
}

static void HkAlDeleteSources(ALsizei n, const ALuint* sources) {
    if (g_enabled && sources && n > 0) {
        EnterCriticalSection(&g_alCs);
        for (ALsizei i = 0; i < n; ++i) {
            VirtualAlSource* s = FindAlSource(sources[i], false);
            if (s) s->inUse = false;
        }
        LeaveCriticalSection(&g_alCs);
    }
    EnsureRealOpenAL();
    if (g_realAlDeleteSources) g_realAlDeleteSources(n, sources);
}

static void HkAlDeleteBuffers(ALsizei n, const ALuint* buffers) {
    if (g_enabled && buffers && n > 0) {
        EnterCriticalSection(&g_alCs);
        for (ALsizei i = 0; i < n; ++i) {
            VirtualAlBuffer* b = FindAlBuffer(buffers[i], false);
            if (b) b->inUse = false;
        }
        LeaveCriticalSection(&g_alCs);
    }
    EnsureRealOpenAL();
    if (g_realAlDeleteBuffers) g_realAlDeleteBuffers(n, buffers);
}

static void StepVirtualAudio() {
    uint64_t fps = (uint64_t)(g_virtualFps > 0 ? g_virtualFps : 60);
    uint8_t scratch[4096];
    EnterCriticalSection(&g_alCs);
    for (int i = 0; i < kMaxVirtualAlSlots; ++i) {
        VirtualAlSource* s = &g_alSrcs[i];
        if (!s->inUse || s->state != SHIM_AL_PLAYING || !s->buffer)
            continue;
        VirtualAlBuffer* b = FindAlBuffer(s->buffer, false);
        if (!b || !b->callback) {
            s->state = SHIM_AL_STOPPED;
            continue;
        }
        uint64_t num = (uint64_t)b->freq + s->sampleRem;
        uint64_t samples = num / fps;
        s->sampleRem = num % fps;
        uint32_t bytesLeft = (uint32_t)(samples * b->blockAlign);
        while (bytesLeft > 0) {
            uint32_t chunk = bytesLeft > sizeof(scratch) ? (uint32_t)sizeof(scratch) : bytesLeft;
            chunk -= chunk % b->blockAlign;
            if (chunk == 0) break;
            ALsizei got = b->callback(b->userptr, scratch, (ALsizei)chunk);
            if (got < (ALsizei)chunk) {
                s->state = SHIM_AL_STOPPED;
                break;
            }
            bytesLeft -= chunk;
        }
    }
    LeaveCriticalSection(&g_alCs);
}

// ---- World anchor detection (watches Harness.log for "in world") ----
static void CheckWorldAnchor() {
    if (!g_enabled || g_worldAnchored)
        return;
    if (g_bootAnchor) {
        g_worldAnchored = true;
        g_worldAnchorFrame = g_frame;
        ShimLog("anchor: boot mode anchored at frame=%lld", (long long)g_worldAnchorFrame);
        return;
    }
    WIN32_FILE_ATTRIBUTE_DATA fad;
    if (!GetFileAttributesExA("Harness.log", GetFileExInfoStandard, &fad))
        return;
    if (fad.nFileSizeLow == g_harnessLogLastSize)
        return;
    g_harnessLogLastSize = fad.nFileSizeLow;

    HANDLE h = CreateFileA("Harness.log", GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE,
                           nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE)
        return;
    DWORD sz = fad.nFileSizeLow;
    if (sz > 65536) sz = 65536;
    char* buf = (char*)malloc(sz + 1);
    if (buf) {
        DWORD rd = 0;
        if (ReadFile(h, buf, sz, &rd, nullptr)) {
            buf[rd] = '\0';
            if (strstr(buf, " in world\n") || strstr(buf, " in world\r")) {
                g_worldAnchored = true;
                g_worldAnchorFrame = g_frame;
                ShimLog("anchor: detected 'in world' in Harness.log at frame=%lld", (long long)g_worldAnchorFrame);
            }
        }
        free(buf);
    }
    CloseHandle(h);
}

// ---- Advance scripted input to current relative frame ----
static Uint8 ScriptBtnToSdlBtn(int idx) {
    // Matches InputSDL.cpp line 190:
    // { SDL_BUTTON_LEFT(1), SDL_BUTTON_RIGHT(3), SDL_BUTTON_MIDDLE(2), SDL_BUTTON_X1(4), SDL_BUTTON_X2(5) }
    switch (idx) {
        case 0: return 1; // left
        case 1: return 3; // right
        case 2: return 2; // middle
        case 3: return 4; // X1
        case 4: return 5; // X2
        default: return 0;
    }
}

static void AdvanceInputScript() {
    if (!g_enabled)
        return;
    CheckWorldAnchor();
    if (!g_worldAnchored)
        return;

    LONG64 relFrame = g_frame - g_worldAnchorFrame;
    Uint32 ts = (Uint32)VirtualTickForFrame(g_frame);

    while (g_evCursor < g_numEvents && g_events[g_evCursor].frame <= relFrame) {
        const ScriptEv& ev = g_events[g_evCursor++];
        if (ev.type == EV_KEY_DOWN || ev.type == EV_KEY_UP) {
            int dik = ev.a & 0xFF;
            uint16_t sc = g_dikToScancode[dik];
            if (sc > 0 && sc < SDL_NUM_SCANCODES_VAL) {
                bool down = (ev.type == EV_KEY_DOWN);
                g_keyState[sc] = down ? 1 : 0;
                SDL_Event_Abi sev;
                memset(&sev, 0, sizeof(sev));
                sev.key.type = down ? SDL_KEYDOWN_EVENT : SDL_KEYUP_EVENT;
                sev.key.timestamp = ts;
                sev.key.windowID = 1;
                sev.key.state = down ? 1 : 0;
                sev.key.repeat = 0;
                sev.key.keysym.scancode = (int32_t)sc;
                PushSynthEvent(sev);
                ShimLog("IN f=%lld rel=%lld kbd dik=0x%02X sc=%u %s",
                        (long long)g_frame, (long long)relFrame, dik, (unsigned)sc, down ? "down" : "up");
            }
        } else if (ev.type == EV_MOUSE_MOVE) {
            g_mouseDx += ev.a;
            g_mouseDy += ev.b;
            ShimLog("IN f=%lld rel=%lld mouse dx=%d dy=%d",
                    (long long)g_frame, (long long)relFrame, ev.a, ev.b);
        } else if (ev.type == EV_MOUSE_BTN_DOWN || ev.type == EV_MOUSE_BTN_UP) {
            Uint8 sdlBtn = ScriptBtnToSdlBtn(ev.a);
            if (sdlBtn >= 1 && sdlBtn <= 5) {
                bool down = (ev.type == EV_MOUSE_BTN_DOWN);
                Uint32 bit = 1u << (sdlBtn - 1);
                if (down) g_mouseBtnMask |= bit;
                else      g_mouseBtnMask &= ~bit;
                SDL_Event_Abi sev;
                memset(&sev, 0, sizeof(sev));
                sev.button.type = down ? SDL_MOUSEBUTTONDOWN_EVENT : SDL_MOUSEBUTTONUP_EVENT;
                sev.button.timestamp = ts;
                sev.button.windowID = 1;
                sev.button.button = sdlBtn;
                sev.button.state = down ? 1 : 0;
                sev.button.clicks = 1;
                PushSynthEvent(sev);
                ShimLog("IN f=%lld rel=%lld btn=%d sdl=%u %s",
                        (long long)g_frame, (long long)relFrame, ev.a, (unsigned)sdlBtn, down ? "down" : "up");
            }
        }
    }
}

// ---- Vulkan Present hook ----
static int32_t __stdcall HkVkQueuePresentKHR(void* queue, const void* pPresentInfo) {
    int32_t r = g_realVkQueuePresentKHR(queue, pPresentInfo);
    if (g_enabled) {
        CheckWorldAnchor();
        StepVirtualAudio();
        LONG64 nextFrame = InterlockedIncrement64(&g_frame);
        if (g_worldAnchored && g_exitFrame >= 0 && !g_exitSent) {
            LONG64 rel = nextFrame - g_worldAnchorFrame;
            if (rel >= g_exitFrame) {
                g_exitSent = true;
                ShimLog("exit: reached rel=%lld >= exit_frame=%lld, pushing SDL_QUIT",
                        (long long)rel, (long long)g_exitFrame);
                if (g_realSdlPushEvent) {
                    SDL_Event_Abi qe;
                    memset(&qe, 0, sizeof(qe));
                    qe.type = SDL_QUIT_EVENT;
                    g_realSdlPushEvent(&qe);
                }
            }
        }
    }
    return r;
}

static PFN_vkVoidFunction __stdcall HkVkGetDeviceProcAddr(void* device, const char* pName) {
    PFN_vkVoidFunction fn = g_realVkGetDeviceProcAddr(device, pName);
    if (!fn || !pName)
        return fn;
    if (strcmp(pName, "vkQueuePresentKHR") == 0) {
        g_realVkQueuePresentKHR = (PFN_vkQueuePresentKHR)fn;
        ShimLog("vk: hooked vkQueuePresentKHR via vkGetDeviceProcAddr");
        return (PFN_vkVoidFunction)HkVkQueuePresentKHR;
    }
    return fn;
}

static PFN_vkVoidFunction __stdcall HkVkGetInstanceProcAddr(void* instance, const char* pName) {
    PFN_vkVoidFunction fn = g_realVkGetInstanceProcAddr(instance, pName);
    if (!fn || !pName)
        return fn;
    if (strcmp(pName, "vkGetDeviceProcAddr") == 0) {
        g_realVkGetDeviceProcAddr = (PFN_vkGetDeviceProcAddr)fn;
        ShimLog("vk: hooked vkGetDeviceProcAddr");
        return (PFN_vkVoidFunction)HkVkGetDeviceProcAddr;
    }
    if (strcmp(pName, "vkQueuePresentKHR") == 0) {
        g_realVkQueuePresentKHR = (PFN_vkQueuePresentKHR)fn;
        ShimLog("vk: hooked vkQueuePresentKHR via vkGetInstanceProcAddr");
        return (PFN_vkVoidFunction)HkVkQueuePresentKHR;
    }
    return fn;
}

// ---- 64-bit IAT patching (Oblivion64.exe main image only) ----
static bool PatchExeIat(const char* dllName, const char* funcName, void* hookFn, void** outOrig) {
    uint8_t* base = (uint8_t*)GetModuleHandleA(nullptr);
    if (!base)
        return false;
    IMAGE_DOS_HEADER* dos = (IMAGE_DOS_HEADER*)base;
    if (dos->e_magic != IMAGE_DOS_SIGNATURE)
        return false;
    IMAGE_NT_HEADERS64* nt = (IMAGE_NT_HEADERS64*)(base + dos->e_lfanew);
    if (nt->Signature != IMAGE_NT_SIGNATURE)
        return false;
    IMAGE_DATA_DIRECTORY dd = nt->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_IMPORT];
    if (!dd.VirtualAddress)
        return false;

    for (IMAGE_IMPORT_DESCRIPTOR* id = (IMAGE_IMPORT_DESCRIPTOR*)(base + dd.VirtualAddress); id->Name; ++id) {
        const char* curDll = (const char*)(base + id->Name);
        if (_stricmp(curDll, dllName) != 0)
            continue;
        IMAGE_THUNK_DATA64* oft = (IMAGE_THUNK_DATA64*)(base + (id->OriginalFirstThunk ? id->OriginalFirstThunk : id->FirstThunk));
        IMAGE_THUNK_DATA64* ft  = (IMAGE_THUNK_DATA64*)(base + id->FirstThunk);
        for (; oft->u1.AddressOfData; ++oft, ++ft) {
            if (IMAGE_SNAP_BY_ORDINAL64(oft->u1.Ordinal))
                continue;
            IMAGE_IMPORT_BY_NAME* imp = (IMAGE_IMPORT_BY_NAME*)(base + oft->u1.AddressOfData);
            if (strcmp((const char*)imp->Name, funcName) == 0) {
                DWORD oldProt = 0;
                if (VirtualProtect(&ft->u1.Function, sizeof(ULONGLONG), PAGE_READWRITE, &oldProt)) {
                    if (outOrig)
                        *outOrig = (void*)(uintptr_t)ft->u1.Function;
                    ft->u1.Function = (ULONGLONG)(uintptr_t)hookFn;
                    VirtualProtect(&ft->u1.Function, sizeof(ULONGLONG), oldProt, &oldProt);
                    return true;
                }
            }
        }
    }
    return false;
}

// ---- 64-bit Delay-Load IAT patching (Oblivion64.exe main image only) ----
static bool PatchExeDelayIat(const char* dllName, const char* funcName, void* hookFn) {
    uint8_t* base = (uint8_t*)GetModuleHandleA(nullptr);
    if (!base)
        return false;
    IMAGE_DOS_HEADER* dos = (IMAGE_DOS_HEADER*)base;
    if (dos->e_magic != IMAGE_DOS_SIGNATURE)
        return false;
    IMAGE_NT_HEADERS64* nt = (IMAGE_NT_HEADERS64*)(base + dos->e_lfanew);
    if (nt->Signature != IMAGE_NT_SIGNATURE)
        return false;
    IMAGE_DATA_DIRECTORY dd = nt->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_DELAY_IMPORT];
    if (!dd.VirtualAddress)
        return false;

    for (IMAGE_DELAYLOAD_DESCRIPTOR* d = (IMAGE_DELAYLOAD_DESCRIPTOR*)(base + dd.VirtualAddress); d->DllNameRVA; ++d) {
        const char* curDll = (const char*)(base + d->DllNameRVA);
        if (_stricmp(curDll, dllName) != 0)
            continue;
        IMAGE_THUNK_DATA64* intT = (IMAGE_THUNK_DATA64*)(base + d->ImportNameTableRVA);
        IMAGE_THUNK_DATA64* iatT = (IMAGE_THUNK_DATA64*)(base + d->ImportAddressTableRVA);
        for (; intT->u1.AddressOfData; ++intT, ++iatT) {
            if (IMAGE_SNAP_BY_ORDINAL64(intT->u1.Ordinal))
                continue;
            IMAGE_IMPORT_BY_NAME* imp = (IMAGE_IMPORT_BY_NAME*)(base + intT->u1.AddressOfData);
            if (strcmp((const char*)imp->Name, funcName) == 0) {
                DWORD oldProt = 0;
                if (VirtualProtect(&iatT->u1.Function, sizeof(ULONGLONG), PAGE_READWRITE, &oldProt)) {
                    iatT->u1.Function = (ULONGLONG)(uintptr_t)hookFn;
                    VirtualProtect(&iatT->u1.Function, sizeof(ULONGLONG), oldProt, &oldProt);
                    return true;
                }
            }
        }
    }
    return false;
}

// ---- Load SDL2_real.dll from the same directory as this shim ----
static bool EnsureRealSdl() {
    if (g_hRealSdl)
        return true;
    wchar_t path[MAX_PATH + 32] = {};
    DWORD n = GetModuleFileNameW(g_hSelf, path, MAX_PATH);
    while (n > 0 && path[n - 1] != L'\\' && path[n - 1] != L'/')
        --n;
    wcscpy_s(path + n, (sizeof(path) / sizeof(path[0])) - n, L"SDL2_real.dll");
    g_hRealSdl = LoadLibraryW(path);
    if (!g_hRealSdl)
        g_hRealSdl = LoadLibraryW(L"SDL2_real.dll");
    if (!g_hRealSdl)
        return false;

    g_realSdlGetPerfCounter   = (PFN_SDL_GetPerformanceCounter)GetProcAddress(g_hRealSdl, "SDL_GetPerformanceCounter");
    g_realSdlGetPerfFreq      = (PFN_SDL_GetPerformanceFrequency)GetProcAddress(g_hRealSdl, "SDL_GetPerformanceFrequency");
    g_realSdlVkGetInstProc    = (PFN_SDL_Vulkan_GetVkGetInstanceProcAddr)GetProcAddress(g_hRealSdl, "SDL_Vulkan_GetVkGetInstanceProcAddr");
    g_realSdlPumpEvents       = (PFN_SDL_PumpEvents)GetProcAddress(g_hRealSdl, "SDL_PumpEvents");
    g_realSdlPeepEvents       = (PFN_SDL_PeepEvents)GetProcAddress(g_hRealSdl, "SDL_PeepEvents");
    g_realSdlPushEvent        = (PFN_SDL_PushEvent)GetProcAddress(g_hRealSdl, "SDL_PushEvent");
    g_realSdlGetKeyboardState = (PFN_SDL_GetKeyboardState)GetProcAddress(g_hRealSdl, "SDL_GetKeyboardState");
    g_realSdlGetRelMouseState = (PFN_SDL_GetRelativeMouseState)GetProcAddress(g_hRealSdl, "SDL_GetRelativeMouseState");
    g_realSdlGetWindowFlags   = (PFN_SDL_GetWindowFlags)GetProcAddress(g_hRealSdl, "SDL_GetWindowFlags");
    g_realSdlCreateWindow     = (PFN_SDL_CreateWindow)GetProcAddress(g_hRealSdl, "SDL_CreateWindow");
    return true;
}

// ---- Exported SDL2 wrappers ----
extern "C" {

void* Shim_SDL_CreateWindow(const char* title, int x, int y, int w, int h, Uint32 flags) {
    EnsureRealSdl();
    if (g_enabled)
        g_mainTid = GetCurrentThreadId();
    return g_realSdlCreateWindow ? g_realSdlCreateWindow(title, x, y, w, h, flags) : nullptr;
}

void* Shim_SDL_Vulkan_GetVkGetInstanceProcAddr(void) {
    EnsureRealSdl();
    void* realFn = g_realSdlVkGetInstProc ? g_realSdlVkGetInstProc() : nullptr;
    if (!g_enabled || !realFn)
        return realFn;
    g_realVkGetInstanceProcAddr = (PFN_vkGetInstanceProcAddr)realFn;
    ShimLog("vk: wrapped SDL_Vulkan_GetVkGetInstanceProcAddr");
    return (void*)HkVkGetInstanceProcAddr;
}

Uint64 Shim_SDL_GetPerformanceCounter(void) {
    EnsureRealSdl();
    if (g_enabled && GetCurrentThreadId() == g_mainTid) {
        return (Uint64)VirtualQpcForFrame(g_frame);
    }
    return g_realSdlGetPerfCounter ? g_realSdlGetPerfCounter() : 0;
}

Uint64 Shim_SDL_GetPerformanceFrequency(void) {
    EnsureRealSdl();
    if (g_enabled) {
        return (Uint64)g_realQpf;
    }
    return g_realSdlGetPerfFreq ? g_realSdlGetPerfFreq() : 10000000ULL;
}

void Shim_SDL_PumpEvents(void) {
    EnsureRealSdl();
    if (g_realSdlPumpEvents)
        g_realSdlPumpEvents();
    if (g_enabled && GetCurrentThreadId() == g_mainTid)
        AdvanceInputScript();
}

int Shim_SDL_PeepEvents(SDL_Event_Abi* events, int numevents, int action, Uint32 minType, Uint32 maxType) {
    EnsureRealSdl();
    if (!g_enabled || action != SDL_GETEVENT || !events || numevents <= 0) {
        return g_realSdlPeepEvents ? g_realSdlPeepEvents(events, numevents, action, minType, maxType) : 0;
    }

    if (GetCurrentThreadId() == g_mainTid)
        AdvanceInputScript();

    int outCount = 0;
    // 1. Drain real OS events, filtering out stray user input and FOCUS_LOST
    while (outCount < numevents && g_realSdlPeepEvents) {
        SDL_Event_Abi ev;
        int got = g_realSdlPeepEvents(&ev, 1, SDL_GETEVENT, minType, maxType);
        if (got <= 0)
            break;
        if (ev.type == SDL_KEYDOWN_EVENT || ev.type == SDL_KEYUP_EVENT ||
            ev.type == SDL_MOUSEMOTION_EVENT || ev.type == SDL_MOUSEBUTTONDOWN_EVENT ||
            ev.type == SDL_MOUSEBUTTONUP_EVENT || ev.type == SDL_MOUSEWHEEL_EVENT) {
            continue; // ignore real desktop input during deterministic replay
        }
        if (ev.type == SDL_WINDOWEVENT_ID && ev.window.event == SDL_WINDOWEVENT_FOCUS_LOST) {
            continue; // never deactivate window during background QA run
        }
        events[outCount++] = ev;
    }

    // 2. Append synthetic scripted events
    while (outCount < numevents) {
        SDL_Event_Abi sev;
        if (!PopSynthEvent(sev))
            break;
        if (sev.type >= minType && sev.type <= maxType) {
            events[outCount++] = sev;
        }
    }
    return outCount;
}

const Uint8* Shim_SDL_GetKeyboardState(int* numkeys) {
    EnsureRealSdl();
    if (!g_enabled) {
        return g_realSdlGetKeyboardState ? g_realSdlGetKeyboardState(numkeys) : nullptr;
    }
    if (GetCurrentThreadId() == g_mainTid)
        AdvanceInputScript();
    if (numkeys)
        *numkeys = SDL_NUM_SCANCODES_VAL;
    return g_keyState;
}

Uint32 Shim_SDL_GetRelativeMouseState(int* x, int* y) {
    EnsureRealSdl();
    if (!g_enabled) {
        return g_realSdlGetRelMouseState ? g_realSdlGetRelMouseState(x, y) : 0;
    }
    // Drain real relative mouse state so OS cursor deltas don't accumulate
    int dummyX = 0, dummyY = 0;
    if (g_realSdlGetRelMouseState)
        g_realSdlGetRelMouseState(&dummyX, &dummyY);
    if (GetCurrentThreadId() == g_mainTid)
        AdvanceInputScript();
    if (x) *x = g_mouseDx;
    if (y) *y = g_mouseDy;
    g_mouseDx = 0;
    g_mouseDy = 0;
    return g_mouseBtnMask;
}

Uint32 Shim_SDL_GetWindowFlags(void* window) {
    EnsureRealSdl();
    Uint32 flags = g_realSdlGetWindowFlags ? g_realSdlGetWindowFlags(window) : 0;
    if (g_enabled && window) {
        flags |= (SDL_WINDOW_INPUT_FOCUS | SDL_WINDOW_MOUSE_FOCUS);
        flags &= ~SDL_WINDOW_MINIMIZED;
    }
    return flags;
}

} // extern "C"

// ---- DllMain ----
static void InitShim() {
    InitializeCriticalSection(&g_logCs);
    InitializeCriticalSection(&g_alCs);
    EnsureRealSdl();

    char en[16] = {};
    if (GetEnvironmentVariableA("VIBQA_SHIM_ENABLED", en, sizeof(en)) == 0 || en[0] != '1') {
        g_enabled = false;
        return;
    }
    g_enabled = true;
    g_mainTid = GetCurrentThreadId();
    InitDikTable();

    char logPath[MAX_PATH] = "shim.log";
    char envLog[MAX_PATH] = {};
    if (GetEnvironmentVariableA("VIBQA_SHIM_LOG", envLog, sizeof(envLog)) > 0 && envLog[0]) {
        strcpy_s(logPath, envLog);
    }
    g_logFile = CreateFileA(logPath, GENERIC_WRITE, FILE_SHARE_READ, nullptr,
                            CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, nullptr);

    char anchorMode[32] = {};
    if (GetEnvironmentVariableA("VIBQA_ANCHOR_MODE", anchorMode, sizeof(anchorMode)) > 0) {
        g_bootAnchor = (_stricmp(anchorMode, "boot") == 0);
    }

    char offBuf[32] = {};
    if (GetEnvironmentVariableA("VIBQA_RETAIL_WORLD_FRAME", offBuf, sizeof(offBuf)) > 0) {
        g_retailWorldOffset = _strtoi64(offBuf, nullptr, 10);
    }

    char exitBuf[32] = {};
    if (GetEnvironmentVariableA("VIBQA_EXIT_FRAME", exitBuf, sizeof(exitBuf)) > 0) {
        g_exitFrame = _strtoi64(exitBuf, nullptr, 10);
    }

    char fpsBuf[32] = {};
    if (GetEnvironmentVariableA("VIBQA_SHIM_FPS", fpsBuf, sizeof(fpsBuf)) > 0) {
        LONG64 parsedFps = _strtoi64(fpsBuf, nullptr, 10);
        if (parsedFps >= 1 && parsedFps <= 1000) {
            g_virtualFps = parsedFps;
        }
    }

    LARGE_INTEGER freq = {}, now = {};
    QueryPerformanceFrequency(&freq);
    QueryPerformanceCounter(&now);
    g_realQpf = freq.QuadPart > 0 ? freq.QuadPart : 10000000LL;
    g_baseQpc = now.QuadPart;
    g_baseTick = GetTickCount64();

    // Patch only Oblivion64.exe's IAT for main-thread virtual clock & deterministic system time
    bool okQpc = PatchExeIat("KERNEL32.dll", "QueryPerformanceCounter", (void*)HkQPC, (void**)&g_realQPC);
    bool okGtc = PatchExeIat("KERNEL32.dll", "GetTickCount", (void*)HkGetTickCount, (void**)&g_realGetTickCount);
    bool okGtc64 = PatchExeIat("KERNEL32.dll", "GetTickCount64", (void*)HkGetTickCount64, (void**)&g_realGetTickCount64);
    bool okFt  = PatchExeIat("KERNEL32.dll", "GetSystemTimeAsFileTime", (void*)HkGetSystemTimeAsFileTime, (void**)&g_realGetSysTimeFT);
    bool okSt  = PatchExeIat("KERNEL32.dll", "GetSystemTime", (void*)HkGetSystemTime, (void**)&g_realGetSysTime);
    bool okLt  = PatchExeIat("KERNEL32.dll", "GetLocalTime", (void*)HkGetLocalTime, (void**)&g_realGetLocalTime);
    bool okGpa = PatchExeIat("KERNEL32.dll", "GetProcAddress", (void*)HkGetProcAddress, (void**)&g_realGetProcAddress);
    if (!g_realQPC) g_realQPC = QueryPerformanceCounter;
    if (!g_realGetTickCount) g_realGetTickCount = GetTickCount;
    if (!g_realGetTickCount64) g_realGetTickCount64 = GetTickCount64;
    if (!g_realGetSysTimeFT) g_realGetSysTimeFT = GetSystemTimeAsFileTime;
    if (!g_realGetSysTime) g_realGetSysTime = GetSystemTime;
    if (!g_realGetLocalTime) g_realGetLocalTime = GetLocalTime;
    if (!g_realGetProcAddress) g_realGetProcAddress = GetProcAddress;

    // Patch Oblivion64.exe's delay-load IAT for OpenAL32.dll so callback audio advances at 1/fps per virtual frame
    int alHooks = 0;
    alHooks += PatchExeDelayIat("OpenAL32.dll", "alGetProcAddress", (void*)HkAlGetProcAddress) ? 1 : 0;
    alHooks += PatchExeDelayIat("OpenAL32.dll", "alDeleteBuffers",  (void*)HkAlDeleteBuffers)  ? 1 : 0;
    alHooks += PatchExeDelayIat("OpenAL32.dll", "alDeleteSources",  (void*)HkAlDeleteSources)  ? 1 : 0;
    alHooks += PatchExeDelayIat("OpenAL32.dll", "alSourcei",        (void*)HkAlSourcei)        ? 1 : 0;
    alHooks += PatchExeDelayIat("OpenAL32.dll", "alSourcePlay",     (void*)HkAlSourcePlay)     ? 1 : 0;
    alHooks += PatchExeDelayIat("OpenAL32.dll", "alSourceStop",     (void*)HkAlSourceStop)     ? 1 : 0;
    alHooks += PatchExeDelayIat("OpenAL32.dll", "alSourcePause",    (void*)HkAlSourcePause)    ? 1 : 0;
    alHooks += PatchExeDelayIat("OpenAL32.dll", "alGetSourcei",     (void*)HkAlGetSourcei)     ? 1 : 0;

    ShimLog("init: enabled=1 fps=%lld mainTid=%lu qpf=%lld baseQpc=%lld iat(QPC=%d GTC=%d GTC64=%d FT=%d ST=%d LT=%d GPA=%d) openal=%d/8",
            (long long)g_virtualFps, (unsigned long)g_mainTid, (long long)g_realQpf, (long long)g_baseQpc,
            (int)okQpc, (int)okGtc, (int)okGtc64, (int)okFt, (int)okSt, (int)okLt, (int)okGpa, alHooks);

    LoadInputScript();
}

BOOL WINAPI DllMain(HINSTANCE hInst, DWORD reason, LPVOID) {
    if (reason == DLL_PROCESS_ATTACH) {
        g_hSelf = hInst;
        DisableThreadLibraryCalls(hInst);
        InitShim();
    } else if (reason == DLL_PROCESS_DETACH) {
        if (g_enabled) {
            ShimLog("exit: final_frame=%lld anchored=%d anchor_frame=%lld events_delivered=%d/%d",
                    (long long)g_frame, (int)g_worldAnchored, (long long)g_worldAnchorFrame,
                    g_evCursor, g_numEvents);
        }
        if (g_logFile != INVALID_HANDLE_VALUE) {
            CloseHandle(g_logFile);
            g_logFile = INVALID_HANDLE_VALUE;
        }
        if (g_events) {
            free(g_events);
            g_events = nullptr;
        }
    }
    return TRUE;
}

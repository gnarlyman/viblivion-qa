// 64-bit deterministic QA proxy shim for SDL2.dll ("Tier-2" harness).
// Placed at <sandbox>\viblivion\SDL2.dll with the original renamed to SDL2_real.dll.
// All non-wrapped SDL2 exports are forwarded via vib_sdl2_shim.def -> SDL2_real.<sym>.
//
// Activated only when VIBQA_SHIM_ENABLED=1. Otherwise acts as a transparent pass-through.
//
// Env vars:
//   VIBQA_HEADLESS=0              Show the Vulkan window for interactive diagnosis (hidden by default).
//   VIBQA_SHIM_ENABLED=1          Enable virtual clock + raw input replay
//   VIBQA_SHIM_FPS=<n>            Virtual FPS rate in Hz (1..1000, default: 60)
//   VIBQA_INPUT_SCRIPT=<path>     Frame-numbered input script (<frame> mouse_move|mouse_button|key_down|key_up|text)
//   pad_axis <0..3> <-32768..32767> controls virtual LX, LY, RX, RY (SDL Y grows down).
//   VIBQA_ANCHOR_MODE=world|boot  "world" (default): script frames are 0-based since Harness.log "in world"
//                                 "boot": script frames are 0-based since first presented frame
//   VIBQA_RETAIL_WORLD_FRAME=<n>  Optional offset subtracted from script frames in world mode (default 0)
//   VIBQA_FILETIME_FRAME_OFFSET=<n> Optional frame offset added to virtual FILETIME clock (default: retail_world - 95)
//   VIBQA_FILETIME_WORLD_FRAME=<n>  Optional Retail world-entry frame; once anchored, pins FILETIME to n + (frame - anchor)
//   VIBQA_EXIT_FRAME=<n>          Optional safety-net frame (relative to anchor) to push SDL_QUIT
//   VIBQA_FORCE_HIGH_VA=1         Reserve free < 4 GB virtual address space at startup (64-bit pointer stress mode)
//   VIBQA_SHIM_LOG=<path>         Optional path for shim.log (default: "shim.log" in cwd)
//   VIBQA_STATE_LOG=<path>        Optional output JSONL path for per-frame SEH-guarded PDB telemetry
//   VIBQA_PDB_RVAS=<spec>         Compact JSON or "k=v;..." hex RVAs & struct offsets for PDB telemetry / face
//   VIBQA_STATE_EVERY=<n>         Optional sampling stride in frames (default: 1 = every frame)
//   VIBQA_THREAD_MODE=sched       H-69: deterministic baton scheduling of the game's worker threads (off by default).
//                                 The thread start routines to schedule come from VIBQA_PDB_RVAS keys "thread_proc_*".
//   VIBQA_THREAD_ROUNDS=<n>       Baton rounds per present in sched mode (default 1, like OBLIVION_THREAD_ROUNDS)
//   VIBQA_THREAD_PROBE_MS=<n>     Main-thread real wait before a hand-off on an unsatisfied wait (default 2, 0..50)
//   VIBQA_HARNESS_SHOTS=<list>    H-87: the full sHarnessShots list when it is longer than the game's 255-char INI
//                                 cap; needs VIBQA_PDB_RVAS key "harness_shots" (the sHarnessShots setting)
//   VIBQA_LIVE_VIDEO=0            Turn session only: do not offer pictures and sound to a live viewer (live_video.inl,
//                                 live_sound.inl).
//   VIBQA_VK_SHOT_FRAMES=<csv>    Optional 1-based present frame numbers to capture directly from the Vulkan
//                                 swapchain before vkQueuePresentKHR (works from Present #1 without a PDB).
//   VIBQA_VK_SHOT_DIR=<dir>       Output directory for VIBQA_VK_SHOT_FRAMES (writes vk_shot_<N>.bmp).

#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <intrin.h>
#include <tlhelp32.h>
#include <math.h>
#include <stdint.h>
#include <atomic>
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

    SDL_WINDOW_SHOWN       = 0x00000004u,
    SDL_WINDOW_HIDDEN      = 0x00000008u,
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

struct SDL_MouseWheelEvent_Abi {
    Uint32 type;
    Uint32 timestamp;
    Uint32 windowID;
    Uint32 which;
    Sint32 x;
    Sint32 y;          // positive scrolls up
    Uint32 direction;  // 0 = SDL_MOUSEWHEEL_NORMAL
    float  preciseX;
    float  preciseY;
};

union SDL_Event_Abi {
    Uint32 type;
    SDL_MouseWheelEvent_Abi wheel;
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
typedef void   (*PFN_SDL_WindowAction)(void* window);
typedef void*  (*PFN_SDL_CreateWindow)(const char* title, int x, int y, int w, int h, Uint32 flags);
typedef int    (*PFN_SDL_HasClipboardText)(void);
typedef char*  (*PFN_SDL_GetClipboardText)(void);
typedef int    (*PFN_SDL_SetClipboardText)(const char* text);
typedef void*  (*PFN_SDL_malloc)(size_t size);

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
static PFN_SDL_WindowAction                     g_realSdlShowWindow = nullptr;
static PFN_SDL_WindowAction                     g_realSdlRaiseWindow = nullptr;
static PFN_SDL_CreateWindow                    g_realSdlCreateWindow = nullptr;
static PFN_SDL_HasClipboardText                g_realSdlHasClipboardText = nullptr;
static PFN_SDL_GetClipboardText                g_realSdlGetClipboardText = nullptr;
static PFN_SDL_SetClipboardText                g_realSdlSetClipboardText = nullptr;
static PFN_SDL_malloc                          g_realSdlMalloc = nullptr;

// Real Vulkan pointers
static PFN_vkGetInstanceProcAddr g_realVkGetInstanceProcAddr = nullptr;
static PFN_vkGetDeviceProcAddr   g_realVkGetDeviceProcAddr = nullptr;
static PFN_vkQueuePresentKHR     g_realVkQueuePresentKHR = nullptr;

// Real Win32 time pointers
typedef BOOL  (WINAPI *PFN_QPC)(LARGE_INTEGER*);
typedef BOOL  (WINAPI *PFN_QPF)(LARGE_INTEGER*);
typedef DWORD (WINAPI *PFN_GetTickCount)(void);
typedef ULONGLONG (WINAPI *PFN_GetTickCount64)(void);
typedef VOID  (WINAPI *PFN_GetSystemTimeAsFileTime)(LPFILETIME);
typedef VOID  (WINAPI *PFN_GetSystemTime)(LPSYSTEMTIME);
typedef VOID  (WINAPI *PFN_GetLocalTime)(LPSYSTEMTIME);
typedef FARPROC (WINAPI *PFN_GetProcAddress)(HMODULE, LPCSTR);

static PFN_QPC                     g_realQPC = nullptr;
static PFN_QPF                     g_realQPF = nullptr;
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
    ALenum format;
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
    LONG64 sndFrame;                 // live_sound.inl: the last frame it was heard, with what volume and value
    float sndGain[2], sndLast[2];
};

static const int kMaxVirtualAlSlots = 512;
static CRITICAL_SECTION g_alCs;
static VirtualAlBuffer g_alBufs[kMaxVirtualAlSlots];
static VirtualAlSource g_alSrcs[kMaxVirtualAlSlots];

// ---- Shim state ----
static bool   g_enabled = false;
static bool   g_headless = false;
static bool   g_bootAnchor = false;
static DWORD  g_mainTid = 0;
static LONG64 g_virtualFps = 60;
static const int kMaxJitterRates = 64;
static LONG64 g_jitterRates[kMaxJitterRates] = {};
static LONG64 g_jitterStepUs[kMaxJitterRates] = {};
static LONG64 g_jitterPrefixUs[kMaxJitterRates + 1] = {};
static int    g_jitterCount = 0;
static LONG64 g_jitterCycleUs = 0;
static LONG64 g_jitterAnchorUs = 0;
static LONGLONG g_realQpf = 10000000LL;
static LONGLONG g_baseQpc = 100LL * 10000000LL;
static ULONGLONG g_baseTick = 100000ULL;
static LONG64 g_fileTimeFrameOffset = 0;
static LONG64 g_fileTimeWorldFrame = -1;

static volatile LONG64 g_frame = 0;
static LONG64 g_lastQpcFrame = -1;
static uint32_t g_sameFrameQpcCalls = 0;
static LONG64 g_lastTickFrame = -1;
static uint32_t g_sameFrameTickCalls = 0;
static LONG64   g_sleptFrame = -1;      // AI play, main thread: the frame it last slept in, and for how long
static LONG64   g_sleptMs = 0;

static bool   g_worldAnchored = false;
static LONG64 g_worldAnchorFrame = 0;
static LONG64 g_retailWorldOffset = 0;
static LONG64 g_exitFrame = -1;
static bool   g_exitSent = false;
static DWORD  g_harnessLogLastSize = 0;
static bool   g_allowRealAltF4Pump = false;
static bool   g_realQuitDelivered = false;
static LONG64 g_quitDeliveredFrame = -1;
static int    g_postQuitPresents = 0;

// ---- H-23 / H-31 load-paused script clock (VIBQA_LOAD_PAUSE=1) ----
// The scripted-input clock stops while a cell-changing load runs: from the first frame a
// new parent cell is seen during a menu-mode span (or the span starts <= 3 frames after a
// mode-1 cell change) until menu mode returns to 1, capped at g_loadPauseCap frames after
// the cell change. This mirrors the Retail-side load exclusion in
// state_diff.build_shim_frame_lookup(load_from_cell_change=True), so post-load events fire
// relative to the end of *this* run's load instead of a fixed frame count from the anchor.
// HarnessTick (sHarnessShots / sHarnessConsole / fHarnessQuitAfter) reads the same clock:
// QueryPerformanceCounter calls returning into [g_harnessTickLo, g_harnessTickHi) get
// time minus the paused frames, so shots and harness commands stay in step with input.
static bool      g_loadPause = false;
static LONG64    g_loadPauseCap = 120;
static volatile LONG64 g_pausedFrames = 0;
static uint64_t  g_rvaHarnessTick = 0;
static uint64_t  g_harnessTickSize = 0;
static uintptr_t g_harnessTickLo = 0;
static uintptr_t g_harnessTickHi = 0;
// H-87: the game reads INI string settings with a 0x100-byte buffer (XINISetting.cpp), so it keeps
// only 255 characters of sHarnessShots. With VIBQA_HARNESS_SHOTS (the full list) and the PDB RVA of
// the sHarnessShots Setting, the shim points its value (Setting::uValue.str, offset 0) at the full
// list. The game never frees that pointer: the INI string lives in the setting's pKey allocation.
static uint64_t  g_rvaHarnessShots = 0;
static char*     g_harnessShotsFull = nullptr;
static bool      g_harnessShotsOff = false;
static uint32_t  g_lpPrevCell = 0;
static bool      g_lpInRun = false;
static bool      g_lpSawChange = false;
static LONG64    g_lpChangeFrame = -1;
static LONG64    g_lpMode1ChangeFrame = -1000;
static LONG64    g_lpPauseStartFrame = -1;
static LONG64    g_lpPauseSpans = 0;
static LONG64    g_harnessQpcCalls = 0;
// load_mark directives: Retail's load-start script frames. When this run's load starts within
// kLoadMarkWindow frames of the next unused mark, the held clock is snapped to the mark, so a
// +/-1 frame jitter in when the game begins the load cannot shift every later input.
static const int    kMaxLoadMarks = 512;
static const LONG64 kLoadMarkWindow = 15;
static LONG64    g_loadMarks[kMaxLoadMarks];
// H-108: `load_mark <f> jump` marks a load that stays in the same cell (map fast travel inside one
// exterior cell). There is no cell change to see, so such a load starts on a player position jump
// of at least kSameCellLoadJump units between two menu-mode frames in the same cell, and only when
// the next unused mark is a jump mark within kLoadMarkWindow (otherwise the jump is ignored, e.g. a
// console SetPos, and does not skip the run). Must match SAME_CELL_LOAD_JUMP in state_diff.py.
static bool      g_loadMarkJump[kMaxLoadMarks];
static const float kSameCellLoadJump = 300.0f;
static bool      g_lpHavePrevPos = false;
static float     g_lpPrevPos[3] = {};
static int       g_lpPrevMode = 1;
static LONG64    g_lpJumpLoads = 0;
static int       g_numLoadMarks = 0;
static int       g_loadMarkCursor = 0;
static LONG64    g_loadMarkSnaps = 0;
// Current non-game run is a load Retail did not have (no load_mark matched): not paused.
static bool      g_lpSkipRun = false;
static LONG64    g_lpSkippedLoads = 0;

static LONG64 ScriptRelFrame() {
    return g_frame - g_worldAnchorFrame - g_pausedFrames;
}

// ---- H-109 Retail game clock (VIBQA_RETAIL_CLOCK=1, opt-in) ----
// Retail's appTimer.fDelta comes from GetTickCount milliseconds of the stand-in clock (16667 us per
// present), so it is 0.016f / 0.017f in the pattern 16, 17, 17: the tick during Retail frame F is
// floor(16667 * (F - 1) / 1000) ms. The default shim steps QPC by exactly 1/60 s, so float timing
// edges ("N frames vs N/60 s") fall one frame later than on Retail (G-67). With this clock the game's
// QPC, GetTickCount(64) and SDL_GetPerformanceCounter advance by whole milliseconds, d(f) = ms(L) -
// ms(L - 1) per frame, with L the Retail frame index (minus 1) this shim frame stands for:
//   before the world anchor: L = f (any phase; nothing is compared there);
//   after it: L = retail_world_frame + rel + clock_offset(rel) - 1 + phase, where rel is the script
//   frame (ScriptRelFrame) and clock_offset the Retail frames the script mapping excluded before rel
//   (loads, save blocks; `<rel> clock_offset <n>` script lines). During a held load rel stands still,
//   so the clock steps a constant 16 or 17 ms per frame. QPC = base + vms * QPF / 1000.
// HarnessTick (shots, harness console, quit) keeps the exact f/60 clock, so the runner's shot
// encoding (_shot_fire_frame) is unchanged. VIBQA_RETAIL_CLOCK_PHASE (default 0) shifts L for tests.
static bool      g_retailClock = false;
static LONG64    g_rcPhase = 0;
static LONG64    g_rcVms = 0;          // virtual ms of frame g_rcVmsFrame (main thread writes)
static LONG64    g_rcVmsPrev = 0;      // virtual ms of frame g_rcVmsFrame - 1
static LONG64    g_rcVmsFrame = 0;
static LONG64    g_rcLastL = 0;
static const int kMaxClockOffsets = 1024;
static LONG64    g_rcOffRel[kMaxClockOffsets];
static LONG64    g_rcOffVal[kMaxClockOffsets];
static int       g_rcNumOffsets = 0;

static LONG64 FloorDiv(LONG64 a, LONG64 b) {
    LONG64 q = a / b;
    if ((a % b != 0) && ((a < 0) != (b < 0)))
        --q;
    return q;
}

// Retail stand-in tick (ms past its 100 s base) at stand-in frame counter L.
static LONG64 RetailMs(LONG64 L) { return FloorDiv(L * 16667LL, 1000LL); }

static LONG64 RetailClockOffset(LONG64 rel) {
    LONG64 off = 0;
    for (int i = 0; i < g_rcNumOffsets && g_rcOffRel[i] <= rel; ++i)
        off = g_rcOffVal[i];
    return off;
}

// ---- Logging ----
static CRITICAL_SECTION g_logCs;
static HANDLE g_logFile = INVALID_HANDLE_VALUE;
// VIBQA_AUDIO_LOG=1: log OpenAL source play/stop/pause, buffer attach/delete and virtual-source ends
// (diagnostic, G-57). VIBQA_AUDIO_LOG=2 also sends each line to OutputDebugString, so a debugger
// attached to the game shows them in order with its own breakpoint output.
static int g_audioLog = 0;
static void AudLog(const char* fmt, ...);
#define AUDLOG(fmt, ...) \
    do { if (g_audioLog) AudLog("AUD F%lld " fmt, (long long)g_frame, __VA_ARGS__); } while (0)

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

static void AudLog(const char* fmt, ...) {
    char buf[512];
    va_list ap;
    va_start(ap, fmt);
    int n = _vsnprintf_s(buf, sizeof(buf) - 2, _TRUNCATE, fmt, ap);
    va_end(ap);
    if (n <= 0)
        return;
    ShimLog("%s", buf);
    if (g_audioLog >= 2) {
        buf[n] = '\n';
        buf[n + 1] = '\0';
        OutputDebugStringA(buf);
    }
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
    EV_ALT_F4   = 5,
    EV_FACE     = 6,
    EV_CLIPBOARD = 7,
    EV_PAD_AXIS = 8,
    EV_MOUSE_WHEEL = 9,
};

static const int kMaxClipTexts = 64;
static char* g_clipTexts[kMaxClipTexts] = {};
static int g_numClipTexts = 0;
static const char* g_synthClipboard = nullptr;
static char* g_synthClipboardOwned = nullptr;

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

// AI play turn gate (VIBQA_TURN_DIR). g_turn is false unless that variable is set; every turn-gate code
// path checks it first, so scripted runs never execute any of it. Inputs delivered during a turn are
// counted here by AdvanceInputScript and reported in the next observation.
static bool g_turn = false;
static bool g_turnNewGame = false;
static bool g_turnVision = false;
static std::atomic<bool> g_turnEnteredWorld{false};
struct TurnDelivered {
    LONG64 keyDown, keyUp, mouseDx, mouseDy, btnDown, btnUp, forcedRelease;
};
static TurnDelivered g_turnDel = {};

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
        case '\t': *dik = 0x0F; break;
        case '\r': *dik = 0x1C; break;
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

// Verbs a turn file (VIBQA_TURN_DIR) may use: physical keys, mouse motion, mouse buttons and the wheel.
static bool IsTurnVerb(const char* verb) {
    return strcmp(verb, "key_down") == 0 || strcmp(verb, "key_up") == 0 ||
           strcmp(verb, "mouse_move") == 0 || strcmp(verb, "mouse_button") == 0 ||
           strcmp(verb, "mouse_wheel") == 0;
}

// One script line "<frame> <verb> <args>" -> events at frame (baseFrame + <frame>); lines whose frame
// lands before 0 are dropped. Returns 1 when the line was a frame-numbered directive, 0 for comments
// and non-numbered lines, and -1 when turnOnly is set and the verb is not a turn verb (nothing added).
// The startup script passes baseFrame 0 (boot anchor) or -VIBQA_RETAIL_WORLD_FRAME (world anchor),
// exactly the adjustment LoadInputScript always applied.
static int ParseScriptLine(char* line, LONG64 baseFrame, bool turnOnly, LONG64* outRel = nullptr) {
    char* p = line;
    while (*p == ' ' || *p == '\t') ++p;
    if (*p == '#' || *p == '\r' || *p == '\n' || !*p)
        return 0;
    char* e = nullptr;
    LONG64 fr = _strtoi64(p, &e, 10);
    if (e == p)
        return 0;
    p = e;
    while (*p == ' ' || *p == '\t') ++p;
    char verb[32] = {};
    int vn = 0;
    while (*p && *p != ' ' && *p != '\t' && *p != '\r' && *p != '\n' && vn < 31)
        verb[vn++] = *p++;
    verb[vn] = '\0';
    while (*p == ' ' || *p == '\t') ++p;

    if (turnOnly && !IsTurnVerb(verb))
        return -1;
    if (outRel)
        *outRel = fr;
    LONG64 adj = baseFrame + fr;
    if (adj < 0)
        return 1;

    {
        if (strcmp(verb, "key_down") == 0) {
            AddEvent(adj, EV_KEY_DOWN, (int)strtol(p, nullptr, 0), 0);
        } else if (strcmp(verb, "key_up") == 0) {
            AddEvent(adj, EV_KEY_UP, (int)strtol(p, nullptr, 0), 0);
        } else if (strcmp(verb, "mouse_move") == 0) {
            int dx = (int)strtol(p, &e, 0);
            int dy = (int)strtol(e, nullptr, 0);
            AddEvent(adj, EV_MOUSE_MOVE, dx, dy);
        } else if (strcmp(verb, "pad_axis") == 0) {
            char* next = nullptr;
            long axis = strtol(p, &e, 10);
            long value = strtol(e, &next, 10);
            if (p == e || next == e || axis < 0 || axis > 3 || value < -32768 || value > 32767)
                ShimLog("pad: invalid axis event at rel=%lld", (long long)adj);
            else
                AddEvent(adj, EV_PAD_AXIS, (int)axis, (int)value);
        } else if (strcmp(verb, "mouse_button") == 0) {
            int b = (int)strtol(p, &e, 0);
            while (*e == ' ' || *e == '\t') ++e;
            bool down = (strncmp(e, "down", 4) == 0);
            AddEvent(adj, down ? EV_MOUSE_BTN_DOWN : EV_MOUSE_BTN_UP, b, 0);
        } else if (strcmp(verb, "mouse_wheel") == 0) {
            // Notches, positive up. A list moves one row a notch, all of them at once (AI-846).
            AddEvent(adj, EV_MOUSE_WHEEL, (int)strtol(p, nullptr, 0), 0);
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
        } else if (strcmp(verb, "alt_f4") == 0) {
            AddEvent(adj, EV_ALT_F4, 0, 0);
        } else if (strcmp(verb, "face") == 0) {
            unsigned long formId = strtoul(p, nullptr, 16);
            AddEvent(adj, EV_FACE, (int)(uint32_t)formId, 0);
        } else if (strcmp(verb, "clipboard") == 0) {
            size_t len = strlen(p);
            while (len > 0 && (p[len - 1] == '\n' || p[len - 1] == '\r'))
                p[--len] = '\0';
            if (g_numClipTexts < kMaxClipTexts) {
                char* buf = (char*)malloc(len + 1);
                if (buf) {
                    size_t oi = 0;
                    for (size_t i = 0; i < len; ++i) {
                        if (p[i] == '\\' && i + 1 < len) {
                            char nx = p[i + 1];
                            if (nx == 'n') { buf[oi++] = '\n'; ++i; continue; }
                            if (nx == 'r') { buf[oi++] = '\r'; ++i; continue; }
                            if (nx == 't') { buf[oi++] = '\t'; ++i; continue; }
                            if (nx == '\\') { buf[oi++] = '\\'; ++i; continue; }
                        }
                        buf[oi++] = p[i];
                    }
                    buf[oi] = '\0';
                    int idx = g_numClipTexts++;
                    g_clipTexts[idx] = buf;
                    AddEvent(adj, EV_CLIPBOARD, idx, 0);
                }
            }
        } else if (strcmp(verb, "load_mark") == 0) {
            // Script frame at which Retail's cell-changing load began (H-23). Not an input:
            // UpdateLoadPause snaps the held clock to it when this run's load starts.
            if (g_numLoadMarks < kMaxLoadMarks) {
                g_loadMarkJump[g_numLoadMarks] = (strncmp(p, "jump", 4) == 0);
                g_loadMarks[g_numLoadMarks++] = adj;
            }
        } else if (strcmp(verb, "clock_offset") == 0) {
            // H-109: from script frame `adj` on, Retail's frame index is ahead of the script frame by
            // this many frames (frames the script mapping excluded). Only the Retail clock reads it.
            if (g_rcNumOffsets < kMaxClockOffsets) {
                g_rcOffRel[g_rcNumOffsets] = adj;
                g_rcOffVal[g_rcNumOffsets++] = _strtoi64(p, nullptr, 10);
            }
        }
    }
    return 1;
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
    static char line[16384];
    const LONG64 base = g_bootAnchor ? 0 : -g_retailWorldOffset;
    while (fgets(line, sizeof(line), f))
        ParseScriptLine(line, base, false);
    fclose(f);
    for (int i = 1; i < g_rcNumOffsets; ++i) {
        LONG64 r = g_rcOffRel[i], v = g_rcOffVal[i];
        int j = i - 1;
        while (j >= 0 && g_rcOffRel[j] > r) {
            g_rcOffRel[j + 1] = g_rcOffRel[j];
            g_rcOffVal[j + 1] = g_rcOffVal[j];
            --j;
        }
        g_rcOffRel[j + 1] = r;
        g_rcOffVal[j + 1] = v;
    }
    for (int i = 1; i < g_numLoadMarks; ++i) {
        LONG64 x = g_loadMarks[i];
        bool xj = g_loadMarkJump[i];
        int j = i - 1;
        while (j >= 0 && g_loadMarks[j] > x) {
            g_loadMarks[j + 1] = g_loadMarks[j];
            g_loadMarkJump[j + 1] = g_loadMarkJump[j];
            --j;
        }
        g_loadMarks[j + 1] = x;
        g_loadMarkJump[j + 1] = xj;
    }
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
static LONG64 JitterCumUs(LONG64 n) {
    if (g_jitterCount <= 0 || n <= 0)
        return 0;
    LONG64 cycles = n / g_jitterCount;
    int rem = (int)(n % g_jitterCount);
    return cycles * g_jitterCycleUs + g_jitterPrefixUs[rem];
}

static LONG64 VirtualUsForFrame(LONG64 frame) {
    if (frame <= 0)
        return 0;
    if (g_jitterCount > 0) {
        if (g_worldAnchored && frame > g_worldAnchorFrame)
            return g_jitterAnchorUs + JitterCumUs(frame - g_worldAnchorFrame);
        return JitterCumUs(frame);
    }
    LONGLONG fps = g_virtualFps > 0 ? g_virtualFps : 60;
    return (frame / fps) * 1000000LL + ((frame % fps) * 1000000LL) / fps;
}

static LONGLONG VirtualQpcForFrame(LONG64 frame) {
    if (g_jitterCount > 0) {
        LONG64 us = VirtualUsForFrame(frame);
        return g_baseQpc + (us / 1000000LL) * g_realQpf + ((us % 1000000LL) * g_realQpf) / 1000000LL;
    }
    // Exact N Hz without 64-bit overflow: (frame / fps) * freq + ((frame % fps) * freq) / fps
    LONGLONG fps  = g_virtualFps > 0 ? g_virtualFps : 60;
    LONGLONG secs = frame / fps;
    LONGLONG rem  = frame % fps;
    return g_baseQpc + secs * g_realQpf + (rem * g_realQpf) / fps;
}

static ULONGLONG VirtualTickForFrame(LONG64 frame) {
    if (g_jitterCount > 0)
        return g_baseTick + (ULONGLONG)(VirtualUsForFrame(frame) / 1000LL);
    LONGLONG fps = g_virtualFps > 0 ? g_virtualFps : 60;
    return g_baseTick + (ULONGLONG)((frame * 1000LL) / fps);
}

// H-109: virtual milliseconds of the Retail game clock at `frame` (the current or the previous frame;
// the main thread advances it once per present, before g_frame).
static LONG64 RetailClockVms(LONG64 frame) {
    if (frame == g_rcVmsFrame)
        return g_rcVms;
    if (frame == g_rcVmsFrame - 1)
        return g_rcVmsPrev;
    LONGLONG fps = g_virtualFps > 0 ? g_virtualFps : 60;
    return (frame * 1000LL) / fps;   // not reached in practice
}

// Game-facing clock (QPC / GetTickCount): the Retail ms clock when enabled, else exact 1/fps steps.
static LONGLONG GameQpcForFrame(LONG64 frame) {
    if (!g_retailClock)
        return VirtualQpcForFrame(frame);
    LONG64 vms = RetailClockVms(frame);
    return g_baseQpc + (vms / 1000) * g_realQpf + ((vms % 1000) * g_realQpf) / 1000;
}

static ULONGLONG GameTickForFrame(LONG64 frame) {
    if (!g_retailClock)
        return VirtualTickForFrame(frame);
    return g_baseTick + (ULONGLONG)RetailClockVms(frame);
}

// ---- H-121 pre-world sync (VIBQA_PREWORLD_SYNC="<vib_load_g>,<retail_menu_last_g>,<clamps>,<post_off>") ----
// Prototype, needs the Retail clock. Retail reaches the world through its main / load menus: game frames
// 3..<retail_menu_last_g> step 16/17 ms (stand-in present == game frame), then the load takes <clamps>
// game frames longer than 166 ms (BSTimer clamps them to 0.166), and from then on game frame G reads
// tick RetailMs(G + post_off). The runner sets fHarnessLoadDelay so this run's harness load runs in game
// frame <vib_load_g>. Game frames are told apart by HarnessTick's one QPC read per frame: a present with
// no HarnessTick read since the previous present is inside a long (loading) frame. After the first long
// frame the game clock is held on such presents and steps the Retail per-frame delta of game frame G on
// the others, until the world anchor (where the H-109 mapping takes over).
static bool   g_pwSync = false;
static LONG64 g_pwLoadG = 0, g_pwMenuLast = 0, g_pwClamps = 0, g_pwPostOff = 0;
static int    g_pwState = 0;            // 0: before the pre-world load, 1: after its first long present
static LONG64 g_pwNextG = 0;            // game frame whose delta the next frame-ending present sets
static LONG64 g_pwLastCalls = -1;
static LONG64 g_pwRun = 0;              // consecutive frame-ending presents (arming guard for boot)
static LONG64 g_pwHeld = 0;

static LONG64 PreworldRetailDelta(LONG64 G) {
    if (G <= g_pwMenuLast)
        return RetailMs(G - 1) - RetailMs(G - 2);
    if (G <= g_pwMenuLast + g_pwClamps)
        return 200;   // > 166 ms: clamped to 0.166 by BSTimer::UpdateHiRes
    return RetailMs(G + g_pwPostOff) - RetailMs(G + g_pwPostOff - 1);
}

// Called on the main thread at each present, just before g_frame advances to `next`.
static void AdvanceRetailClock(LONG64 next) {
    if (!g_retailClock)
        return;
    LONG64 L = next;
    LONG64 d;
    if (g_worldAnchored && g_fileTimeWorldFrame >= 0) {
        LONG64 rel = next - g_worldAnchorFrame - g_pausedFrames;
        L = g_fileTimeWorldFrame + rel + RetailClockOffset(rel) + g_rcPhase;  // H-109: phase +1 validated (13 scenarios x 2)
        if (g_pwSync && g_pwState != 2) {
            ShimLog("preworld_sync: anchored at f=%lld state=%d next_g=%lld held_presents=%lld",
                    (long long)g_frame, g_pwState, (long long)g_pwNextG, (long long)g_pwHeld);
            g_pwState = 2;
        }
        d = RetailMs(L) - RetailMs(L - 1);
    } else if (g_pwSync) {
        bool frameEnd = g_harnessQpcCalls != g_pwLastCalls;
        g_pwLastCalls = g_harnessQpcCalls;
        if (g_pwState == 0) {
            if (!frameEnd && g_pwRun >= 60) {
                g_pwState = 1;
                g_pwNextG = g_pwLoadG + 2;
                d = 0;
                ++g_pwHeld;
                ShimLog("preworld_sync: long frame at f=%lld (harness calls=%lld) -> game frame %lld; next delta for G=%lld",
                        (long long)g_frame, (long long)g_harnessQpcCalls, (long long)g_pwLoadG, (long long)g_pwNextG);
            } else {
                g_pwRun = frameEnd ? g_pwRun + 1 : 0;
                d = RetailMs(L) - RetailMs(L - 1);
            }
        } else if (frameEnd) {
            d = PreworldRetailDelta(g_pwNextG);
            ShimLog("preworld_sync: f=%lld G=%lld d=%lld", (long long)g_frame, (long long)g_pwNextG, (long long)d);
            ++g_pwNextG;
        } else {
            d = 0;
            ++g_pwHeld;
        }
    } else {
        d = RetailMs(L) - RetailMs(L - 1);
    }
    g_rcVmsPrev = g_rcVms;
    g_rcVms += d;
    g_rcVmsFrame = next;
    g_rcLastL = L;
}

// ---- H-69: deterministic baton scheduling of the game's worker threads (VIBQA_THREAD_MODE=sched) ----
// Port of the Retail stand-in scheduler (tools/retail_standins/binkw32.cpp, OBLIVION_THREAD_MODE=sched).
// At most ONE scheduled game thread runs at a time. The main thread owns the baton; a scheduled worker
// runs only while the main thread hands it over: once per present (before g_frame advances) and whenever
// the main thread would block (Sleep, an unsatisfied wait, a lock held by a scheduled thread). A worker
// gives the baton back when it would block (Sleep, an unsatisfied wait, a contended lock) or ends.
// Which threads are scheduled: only those whose start routine is one of the RVAs passed as
// VIBQA_PDB_RVAS "thread_proc_*" (allowlist: BSTaskThreadProc = IOManager x2 + BackgroundCloneThread,
// BSThread's cThreadProc, VoiceDecoder::Run). Renderer / Vulkan / shader / prewarm threads (std::thread via
// the static CRT's _beginthreadex trampoline), OpenAL / SDL threads (created by their own DLLs) are never
// parked, so the scheduler cannot wedge the RHI.
// Deadlock guards: a lock held by a parked thread is never waited on for real by the main thread (it hands
// the baton over until the lock is free); a CRITICAL_SECTION held by a non-scheduled thread is entered for
// real (no hand-off, the outcome does not depend on timing). If a worker keeps the baton for
// kSchedStallMs, or the main thread makes no hooked call for kSchedMainStallMs while workers are parked, the
// scheduler drops to free-running threads for the rest of the run and logs "thread_sched: free_run".
typedef HANDLE (WINAPI *PFN_CreateThread)(LPSECURITY_ATTRIBUTES, SIZE_T, LPTHREAD_START_ROUTINE, LPVOID, DWORD, LPDWORD);
typedef DWORD  (WINAPI *PFN_ResumeThread)(HANDLE);
typedef VOID   (WINAPI *PFN_Sleep)(DWORD);
typedef DWORD  (WINAPI *PFN_SleepEx)(DWORD, BOOL);
typedef BOOL   (WINAPI *PFN_SwitchToThread)(void);
typedef DWORD  (WINAPI *PFN_WaitForSingleObject)(HANDLE, DWORD);
typedef DWORD  (WINAPI *PFN_WaitForSingleObjectEx)(HANDLE, DWORD, BOOL);
typedef DWORD  (WINAPI *PFN_WaitForMultipleObjects)(DWORD, const HANDLE*, BOOL, DWORD);
typedef VOID   (WINAPI *PFN_EnterCriticalSection)(LPCRITICAL_SECTION);
typedef VOID   (WINAPI *PFN_AcquireSRWLock)(PSRWLOCK);
typedef BOOL   (WINAPI *PFN_SleepConditionVariableSRW)(PCONDITION_VARIABLE, PSRWLOCK, DWORD, ULONG);

static PFN_CreateThread              g_realCreateThread = nullptr;
static PFN_ResumeThread              g_realResumeThread = nullptr;
static PFN_Sleep                     g_realSleep = nullptr;
static PFN_SleepEx                   g_realSleepEx = nullptr;
static PFN_SwitchToThread            g_realSwitchToThread = nullptr;
static PFN_WaitForSingleObject       g_realWfso = nullptr;
static PFN_WaitForSingleObjectEx     g_realWfsoEx = nullptr;
static PFN_WaitForMultipleObjects    g_realWfmo = nullptr;
static PFN_EnterCriticalSection      g_realEnterCs = nullptr;
static PFN_AcquireSRWLock            g_realAcquireSrwExcl = nullptr;
static PFN_AcquireSRWLock            g_realAcquireSrwShared = nullptr;
static PFN_SleepConditionVariableSRW g_realSleepCvSrw = nullptr;

struct SchedWorker {
    volatile DWORD tid;
    HANDLE handle;
    HANDLE gate;      // auto-reset: set by the main thread to hand this worker the baton
    HANDLE idle;      // auto-reset: set by the worker when it gives the baton back (or ends)
    HANDLE parked;    // auto-reset: set once the worker reached its first park
    volatile LONG alive;
    volatile LONG parkedOnce;
    LPTHREAD_START_ROUTINE fn;
    LPVOID prm;
    int procIndex;
};

static const int    kMaxSchedWorkers = 16;
static const int    kMaxSchedProcs = 8;
static const DWORD  kSchedStallMs = 10000;            // a worker keeping the baton this long
static const DWORD  kSchedMainStallMs = 30000;        // no main-thread progress this long (cold pipeline builds can block for seconds)
static bool         g_schedRequested = false;
static bool         g_sched = false;                 // hooks installed and at least one thread proc known
static volatile LONG g_schedFree = 0;                // 1 = degraded to free-running threads (permanent)
static int          g_schedRounds = 1;
static DWORD        g_schedProbeMs = 2;
static SchedWorker  g_sw[kMaxSchedWorkers];
static volatile LONG g_nsw = 0;
static uint64_t     g_schedProcRvas[kMaxSchedProcs];
static char         g_schedProcNames[kMaxSchedProcs][48];
static int          g_numSchedProcs = 0;
static __declspec(thread) SchedWorker* t_sw = nullptr;
static volatile LONG64 g_mainBeat = 0;               // bumped by the main thread at every hooked call
static volatile LONG64 g_schedHandoffs = 0;          // worker turns handed out
static volatile LONG64 g_schedPresentRounds = 0;
static volatile LONG64 g_schedWaitRounds = 0;        // rounds run because the main thread would block
static volatile LONG64 g_schedYields = 0;            // worker park points
static volatile LONG64 g_schedRealEnters = 0;        // CS owned by a non-scheduled thread, entered for real
static bool         g_presentOffMain = false;
static LONG64       g_wLastQpcFrame = -1;
static uint32_t     g_wSameFrameQpcCalls = 0;
static LONG64       g_wLastTickFrame = -1;
static uint32_t     g_wSameFrameTickCalls = 0;

static inline bool SchedActive() { return g_sched && !g_schedFree; }
static inline bool IsMainThread() { return GetCurrentThreadId() == g_mainTid; }

static bool IsSchedProc(LPTHREAD_START_ROUTINE fn, int* outIndex) {
    uintptr_t base = (uintptr_t)GetModuleHandleA(nullptr);
    uintptr_t a = (uintptr_t)fn;
    if (!base || a < base)
        return false;
    uint64_t rva = (uint64_t)(a - base);
    for (int i = 0; i < g_numSchedProcs; ++i) {
        if (g_schedProcRvas[i] == rva) {
            if (outIndex)
                *outIndex = i;
            return true;
        }
    }
    return false;
}

static bool IsSchedParticipant(DWORD tid) {
    if (tid == g_mainTid)
        return true;
    LONG n = g_nsw;
    for (LONG i = 0; i < n; ++i)
        if (g_sw[i].tid == tid && g_sw[i].alive)
            return true;
    return false;
}

static bool AnyParkedWorker() {
    LONG n = g_nsw;
    for (LONG i = 0; i < n; ++i)
        if (g_sw[i].alive && g_sw[i].parkedOnce)
            return true;
    return false;
}

static void SchedEnterFreeRun(const char* why) {
    if (InterlockedExchange(&g_schedFree, 1) != 0)
        return;
    ShimLog("thread_sched: free_run reason=%s f=%lld handoffs=%lld", why, (long long)g_frame,
            (long long)g_schedHandoffs);
    LONG n = g_nsw;
    for (LONG i = 0; i < n; ++i)
        if (g_sw[i].gate)
            SetEvent(g_sw[i].gate);
}

// Main thread: let every started worker run until it parks again or ends.
static void SchedRunWorkersOnce() {
    LONG n = g_nsw;
    for (LONG i = 0; i < n; ++i) {
        if (g_schedFree)
            return;
        SchedWorker* w = &g_sw[i];
        if (!w->alive || !w->parkedOnce)
            continue;
        ResetEvent(w->idle);
        SetEvent(w->gate);
        DWORD r = g_realWfso(w->idle, kSchedStallMs);
        InterlockedIncrement64(&g_schedHandoffs);
        ++g_mainBeat;
        if (r == WAIT_TIMEOUT) {
            char why[96];
            _snprintf_s(why, sizeof(why), _TRUNCATE, "worker_%ld_tid_%lu_kept_baton", (long)i, (unsigned long)w->tid);
            SchedEnterFreeRun(why);
            return;
        }
    }
}

static void SchedMainHandoff() {
    ++g_mainBeat;
    if (!SchedActive() || !IsMainThread())
        return;
    InterlockedIncrement64(&g_schedWaitRounds);
    SchedRunWorkersOnce();
}

// Worker: give the baton back and wait until it is handed over again.
static void SchedYield(SchedWorker* w) {
    InterlockedIncrement64(&g_schedYields);
    SetEvent(w->idle);
    g_realWfso(w->gate, INFINITE);
}

static DWORD WINAPI SchedTramp(LPVOID p) {
    SchedWorker* w = (SchedWorker*)p;
    t_sw = w;
    w->tid = GetCurrentThreadId();
    w->alive = 1;
    SetEvent(w->parked);
    g_realWfso(w->gate, INFINITE);
    DWORD r = w->fn(w->prm);
    w->alive = 0;
    SetEvent(w->idle);
    return r;
}

static void SchedAwaitFirstPark(SchedWorker* w) {
    if (g_realWfso(w->parked, kSchedStallMs) == WAIT_TIMEOUT) {
        SchedEnterFreeRun("worker_never_parked");
        return;
    }
    w->parkedOnce = 1;
}

static HANDLE WINAPI HkCreateThread(LPSECURITY_ATTRIBUTES sa, SIZE_T ss, LPTHREAD_START_ROUTINE fn, LPVOID prm,
                                    DWORD fl, LPDWORD tid) {
    int procIndex = -1;
    if (!SchedActive() || !IsSchedProc(fn, &procIndex) || g_nsw >= kMaxSchedWorkers)
        return g_realCreateThread(sa, ss, fn, prm, fl, tid);
    LONG slot = g_nsw;   // creation is rare; the exe creates its worker threads from one thread at a time
    SchedWorker* w = &g_sw[slot];
    memset(w, 0, sizeof(*w));
    w->fn = fn;
    w->prm = prm;
    w->procIndex = procIndex;
    w->gate = CreateEventA(nullptr, FALSE, FALSE, nullptr);
    w->idle = CreateEventA(nullptr, FALSE, FALSE, nullptr);
    w->parked = CreateEventA(nullptr, FALSE, FALSE, nullptr);
    HANDLE h = g_realCreateThread(sa, ss, SchedTramp, w, fl | CREATE_SUSPENDED, tid);
    if (!h) {
        CloseHandle(w->gate);
        CloseHandle(w->idle);
        CloseHandle(w->parked);
        memset(w, 0, sizeof(*w));
        return h;
    }
    w->handle = h;
    InterlockedIncrement(&g_nsw);
    ShimLog("thread_sched: worker %ld proc=%s suspended=%d f=%lld", (long)slot,
            g_schedProcNames[procIndex], (int)((fl & CREATE_SUSPENDED) != 0), (long long)g_frame);
    if (!(fl & CREATE_SUSPENDED)) {
        g_realResumeThread(h);
        SchedAwaitFirstPark(w);
    }
    return h;
}

static DWORD WINAPI HkResumeThread(HANDLE h) {
    if (g_sched) {
        LONG n = g_nsw;
        for (LONG i = 0; i < n; ++i) {
            SchedWorker* w = &g_sw[i];
            if (w->handle == h && !w->parkedOnce) {
                DWORD r = g_realResumeThread(h);
                if (!g_schedFree)
                    SchedAwaitFirstPark(w);
                return r;
            }
        }
    }
    return g_realResumeThread(h);
}

static VOID WINAPI HkSleep(DWORD ms) {
    SchedWorker* w = t_sw;
    if (w && SchedActive()) {
        SchedYield(w);
        return;
    }
    if (IsMainThread())
        SchedMainHandoff();
    g_realSleep(ms);
}

static DWORD WINAPI HkSleepEx(DWORD ms, BOOL alertable) {
    SchedWorker* w = t_sw;
    if (w && SchedActive()) {
        SchedYield(w);
        return 0;
    }
    if (IsMainThread())
        SchedMainHandoff();
    return g_realSleepEx(ms, alertable);
}

static BOOL WINAPI HkSwitchToThread(void) {
    SchedWorker* w = t_sw;
    if (w && SchedActive()) {
        SchedYield(w);
        return TRUE;
    }
    if (IsMainThread())
        SchedMainHandoff();
    return g_realSwitchToThread();
}

// Shared wait logic. `poll(ms)` performs the real wait with the given timeout.
// Worker: never blocks for real while holding the baton; an unsatisfied wait parks it (a finite wait
// times out after 3 parks, like the Retail stand-in). Main: a short real probe first (so an object a
// non-scheduled thread signals completes without a hand-off), then a hand-off round, until satisfied.
template <class Poll>
static DWORD SchedWait(DWORD ms, Poll poll) {
    SchedWorker* w = t_sw;
    if (w && SchedActive()) {
        for (int spins = 0;; ++spins) {
            DWORD r = poll(0);
            if (r != WAIT_TIMEOUT)
                return r;
            if (ms == 0 || !SchedActive())
                return ms == 0 ? r : poll(ms);
            if (ms != INFINITE && spins >= 3)
                return WAIT_TIMEOUT;
            SchedYield(w);
        }
    }
    if (!IsMainThread())
        return poll(ms);
    ++g_mainBeat;
    if (!SchedActive() || !AnyParkedWorker())
        return poll(ms);
    DWORD r = poll(0);
    if (r != WAIT_TIMEOUT || ms == 0)
        return r;
    ULONGLONG start = GetTickCount64();
    for (;;) {
        if (g_schedProbeMs) {
            DWORD probe = g_schedProbeMs;
            if (ms != INFINITE) {
                ULONGLONG el = GetTickCount64() - start;
                if (el >= ms)
                    return WAIT_TIMEOUT;
                if (ms - el < probe)
                    probe = (DWORD)(ms - el);
            }
            r = poll(probe);
            if (r != WAIT_TIMEOUT)
                return r;
        }
        SchedMainHandoff();
        if (!SchedActive())
            return poll(ms == INFINITE ? INFINITE : 0);
        r = poll(0);
        if (r != WAIT_TIMEOUT)
            return r;
        if (ms != INFINITE && GetTickCount64() - start >= ms)
            return WAIT_TIMEOUT;
    }
}

static DWORD WINAPI HkWaitForSingleObject(HANDLE h, DWORD ms) {
    return SchedWait(ms, [h](DWORD t) { return g_realWfso(h, t); });
}

static DWORD WINAPI HkWaitForSingleObjectEx(HANDLE h, DWORD ms, BOOL alertable) {
    return SchedWait(ms, [h, alertable](DWORD t) { return g_realWfsoEx(h, t, alertable); });
}

static DWORD WINAPI HkWaitForMultipleObjects(DWORD n, const HANDLE* hs, BOOL all, DWORD ms) {
    return SchedWait(ms, [n, hs, all](DWORD t) { return g_realWfmo(n, hs, all, t); });
}

// A CRITICAL_SECTION held by a scheduled thread (main or a parked worker) is waited out by handing the
// baton around; one held by a non-scheduled thread (renderer, audio, ...) is entered for real.
static VOID WINAPI HkEnterCriticalSection(LPCRITICAL_SECTION cs) {
    if (TryEnterCriticalSection(cs)) {
        if (IsMainThread())
            ++g_mainBeat;
        return;
    }
    SchedWorker* w = t_sw;
    bool isMain = !w && IsMainThread();
    if (!SchedActive() || (!w && !isMain)) {
        g_realEnterCs(cs);
        return;
    }
    for (int spins = 0; SchedActive(); ++spins) {
        DWORD owner = (DWORD)(uintptr_t)cs->OwningThread;
        if (owner != 0 && !IsSchedParticipant(owner)) {
            InterlockedIncrement64(&g_schedRealEnters);
            break;
        }
        if (owner != 0) {
            if (w)
                SchedYield(w);
            else if (spins < 4000)
                SchedMainHandoff();
            else
                break;
        } else if (spins > 4000) {
            break;
        }
        if (TryEnterCriticalSection(cs))
            return;
    }
    g_realEnterCs(cs);
}

static BOOL SchedTryAcquireSrw(PSRWLOCK l, bool shared) {
    return shared ? TryAcquireSRWLockShared(l) : TryAcquireSRWLockExclusive(l);
}

// SRW locks carry no owner: a short real spin first (a non-scheduled holder releases on its own), then
// hand-offs until the lock is free.
static void SchedAcquireSrw(PSRWLOCK l, bool shared) {
    if (SchedTryAcquireSrw(l, shared)) {
        if (IsMainThread())
            ++g_mainBeat;
        return;
    }
    SchedWorker* w = t_sw;
    bool isMain = !w && IsMainThread();
    PFN_AcquireSRWLock real = shared ? g_realAcquireSrwShared : g_realAcquireSrwExcl;
    if (!SchedActive() || (!w && !isMain) || (isMain && !AnyParkedWorker())) {
        real(l);
        return;
    }
    for (int spins = 0; SchedActive() && spins < 4000; ++spins) {
        ULONGLONG start = GetTickCount64();
        do {
            if (SchedTryAcquireSrw(l, shared))
                return;
            g_realSwitchToThread();
        } while (GetTickCount64() - start < (ULONGLONG)(g_schedProbeMs ? g_schedProbeMs : 1));
        if (w)
            SchedYield(w);
        else
            SchedMainHandoff();
        if (SchedTryAcquireSrw(l, shared))
            return;
    }
    real(l);
}

static VOID WINAPI HkAcquireSRWLockExclusive(PSRWLOCK l) { SchedAcquireSrw(l, false); }
static VOID WINAPI HkAcquireSRWLockShared(PSRWLOCK l) { SchedAcquireSrw(l, true); }

// Condition variable waits return early as a spurious wakeup (allowed by the API; std::condition_variable
// callers re-check their predicate) after the baton went around once with the lock released.
static BOOL WINAPI HkSleepConditionVariableSRW(PCONDITION_VARIABLE cv, PSRWLOCK l, DWORD ms, ULONG flags) {
    SchedWorker* w = t_sw;
    bool isMain = !w && IsMainThread();
    if (!SchedActive() || (!w && !isMain) || (isMain && !AnyParkedWorker()))
        return g_realSleepCvSrw(cv, l, ms, flags);
    bool shared = (flags & CONDITION_VARIABLE_LOCKMODE_SHARED) != 0;
    if (g_realSleepCvSrw(cv, l, 0, flags))
        return TRUE;
    if (GetLastError() != ERROR_TIMEOUT || ms == 0)
        return FALSE;
    if (isMain && g_schedProbeMs) {
        DWORD probe = (ms != INFINITE && ms < g_schedProbeMs) ? ms : g_schedProbeMs;
        if (g_realSleepCvSrw(cv, l, probe, flags))
            return TRUE;
        if (GetLastError() != ERROR_TIMEOUT)
            return FALSE;
    }
    if (shared)
        ReleaseSRWLockShared(l);
    else
        ReleaseSRWLockExclusive(l);
    if (w)
        SchedYield(w);
    else
        SchedMainHandoff();
    SchedAcquireSrw(l, shared);
    return TRUE;
}

// Called by the main thread at each present, before g_frame advances (as the Retail d3d9 stand-in calls
// StandinRunWorkers before its frame counter advances): workers see the same virtual time as this frame.
static void SchedOnPresent() {
    if (!g_sched)
        return;
    if (!IsMainThread()) {
        if (!g_presentOffMain) {
            g_presentOffMain = true;
            ShimLog("thread_sched: present on tid=%lu (not main %lu); hand-offs move to SDL_PumpEvents",
                    (unsigned long)GetCurrentThreadId(), (unsigned long)g_mainTid);
        }
        return;
    }
    ++g_mainBeat;
    if (!SchedActive())
        return;
    for (int r = 0; r < g_schedRounds; ++r) {
        InterlockedIncrement64(&g_schedPresentRounds);
        SchedRunWorkersOnce();
    }
}

static DWORD WINAPI SchedWatchdog(LPVOID) {
    LONG64 lastBeat = -1;
    ULONGLONG lastChange = GetTickCount64();
    while (!g_schedFree) {
        Sleep(500);
        LONG64 b = g_mainBeat;
        ULONGLONG now = GetTickCount64();
        if (b != lastBeat) {
            lastBeat = b;
            lastChange = now;
            continue;
        }
        // No hooked main-thread call and no finished hand-off for kSchedMainStallMs while workers are parked:
        // the main thread is blocked somewhere the scheduler cannot see (e.g. inside a real wait on
        // something a parked worker holds). Release the workers rather than hang the run.
        if (now - lastChange >= kSchedMainStallMs && AnyParkedWorker())
            SchedEnterFreeRun("main_thread_stalled");
    }
    return 0;
}

// Virtual clock for scheduled workers: same frame time as the main thread, with the same intra-frame
// safety valve. Only one worker runs at a time, so the shared counters advance deterministically.
static LONGLONG SchedWorkerQpc() {
    LONG64 f = g_frame;
    if (f != g_wLastQpcFrame) {
        g_wLastQpcFrame = f;
        g_wSameFrameQpcCalls = 0;
    } else {
        ++g_wSameFrameQpcCalls;
    }
    LONGLONG val = GameQpcForFrame(f);
    if (g_wSameFrameQpcCalls > 64)
        val += (LONGLONG)(g_wSameFrameQpcCalls - 64) * (g_realQpf / 10000LL);
    return val;
}

static ULONGLONG SchedWorkerTick() {
    LONG64 f = g_frame;
    if (f != g_wLastTickFrame) {
        g_wLastTickFrame = f;
        g_wSameFrameTickCalls = 0;
    } else {
        ++g_wSameFrameTickCalls;
    }
    ULONGLONG ms = GameTickForFrame(f);
    if (g_wSameFrameTickCalls > 64)
        ms += (ULONGLONG)(g_wSameFrameTickCalls - 64);
    return ms;
}

static inline bool IsSchedWorkerThread() { return g_sched && t_sw != nullptr; }

// ---- H-280: main-thread frame clock for render-thread builds (new-coke/viblivion#113) ----
// The shim's frame (g_frame: virtual clock, input script, state sample, anchor, load pause) ends at each
// vkQueuePresentKHR. With #113 the gameplay frames' Swap and present run on the game's render thread while
// the main thread goes on with the next frame, so those frame ends fell at an arbitrary point of the main
// thread's frame: state was sampled one frame off around menu opens, and FpsUnlock::LimitFrame could wait
// for virtual time that only the render thread advanced (H-280's @fps stall). Menu, loading and autosave
// frames still present on the main thread. Given WinMain's and HarnessTick's ranges, the main loop's
// SDL_PumpEvents that closes a Main::OnIdle (a HarnessTick QPC read since the previous main-loop pump)
// without a main-thread present ends that frame on the main thread instead. The first such pump latches
// "rt mode": from then on off-main presents only show (and capture) images, and every frame ends on the
// main thread at one fixed point. Builds whose every OnIdle presents on the main thread never latch and
// keep the present-driven clock unchanged. VIBQA_MAIN_THREAD_CLOCK=0 turns it off.
static bool      g_mtClock = false;          // ranges known and not turned off
static uint64_t  g_rvaMainLoop = 0, g_mainLoopSize = 0;
static uintptr_t g_mainLoopLo = 0, g_mainLoopHi = 0;
static uintptr_t g_mtHarnessLo = 0, g_mtHarnessHi = 0;
static volatile LONG g_rtMode = 0;           // latched by the main thread
static CRITICAL_SECTION g_frameEndCs;        // one frame end at a time (only contended before the latch)
static bool      g_mtIdleOpen = false;       // main thread: a HarnessTick ran since the last main-loop pump
static LONG64    g_mtMainEnds = 0;           // main thread: main-thread frame ends since the last main-loop pump
static LONG64    g_mtAllEnds = 0;            // frame ends since the last main-loop pump (under g_frameEndCs)
static LONG64    g_mtPumpEnds = 0;           // frames ended at a main-loop pump
static LONG64    g_mtPumps = 0;              // main-loop pumps seen
static volatile LONG64 g_mtRtPresents = 0;   // off-main presents in rt mode (image only)
// Image pairing in rt mode. The game's harness shot (rhi::RequestScreenshot, made in HarnessTick) is written by
// the next Vulkan present that reaches W_Present. With #113 that is often the render thread's present of the
// previous frame, still in flight when the main thread runs the next HarnessTick, so the image was one frame
// early. In rt mode the main thread therefore waits at HarnessTick until every render-thread job it handed off
// has reached vkQueuePresentKHR (W_Present takes the request before it), so a request made in frame N is taken
// by frame N's present. Jobs are counted on the main thread (OnIdles closed without a main-thread present),
// presents on the render thread. VIBQA_RT_SHOT_SYNC=0 turns the wait off; it also turns itself off after
// kRtSyncMaxTimeouts waits that time out (e.g. a job that never presents).
static bool      g_rtSync = true;
static LONG64    g_rtJobs = 0;               // main thread: render-thread jobs handed off since the latch
static LONG64    g_rtSyncWaits = 0, g_rtSyncTimeouts = 0;
static const int kRtSyncMaxTimeouts = 5;
static const ULONGLONG kRtSyncTimeoutMs = 1000;

static bool g_drain = false;   // H-170 worker drain active (VIBQA_DRAIN=1; see InstallDrain)
static void DrainWorkers();
static void TurnGate();

// AI play: the game's own record of what is still on its way to the screen. The render thread is done when
// g_bRtBusy is false, and the RHI worker (iRHIWorkerThreads=1, the default) when the last frame it executed is
// the last one handed over. Counting presents cannot tell: loading screens present more than once per job.
static uint64_t g_rvaRtBusy = 0, g_rvaRhiRenderer = 0, g_rvaVtVkDevice = 0;
static uint32_t g_offRenDevice = 0, g_offVkApiFrame = 0, g_offVkExecFrame = 0;

static int RhiCaughtUp() {   // 1 every frame is on screen, 0 not yet, -1 cannot tell (old PDB, no device yet)
    if (!g_rvaRtBusy || !g_rvaRhiRenderer || !g_rvaVtVkDevice || !g_offRenDevice || !g_offVkApiFrame || !g_offVkExecFrame)
        return -1;
    static const uintptr_t base = (uintptr_t)GetModuleHandleA(nullptr);
    __try {
        uintptr_t ren = *(uintptr_t volatile*)(base + (uintptr_t)g_rvaRhiRenderer);
        uintptr_t dev = ren ? *(uintptr_t volatile*)(ren + g_offRenDevice) : 0;
        if (!dev || *(uintptr_t volatile*)dev != base + (uintptr_t)g_rvaVtVkDevice)
            return -1;
        if (*(unsigned char volatile*)(base + (uintptr_t)g_rvaRtBusy))
            return 0;   // read first: an idle render thread hands over no more frames
        uint64_t executed = *(uint64_t volatile*)(dev + g_offVkExecFrame);
        return *(uint64_t volatile*)(dev + g_offVkApiFrame) == executed + 1 ? 1 : 0;
    } __except (EXCEPTION_EXECUTE_HANDLER) {
        return -1;
    }
}

// ---- AI play, real time (VIBQA_TURN_FLOW=1) ----
// The game keeps running while the harness's code works out its next step, at the pace of the real clock. It is
// held only for the model (an act file without `hold 0`), and a hold does not count as time. The clock
// starts at the first release in the world and goes on from the simulated one without a jump.
static bool   g_flow = false;        // asked for
static bool   g_flowClock = false;   // running
static LONG64 g_flowSkew = 0;        // real clock minus game clock
// `pace N` in an act file: until the next act the game clock runs N times as fast as the real one. For chores
// nobody has to watch, such as casting the same spell a hundred times (AI-389). Only the main thread reads it.
static LONG64 g_flowPace = 1;
static LONG64 g_flowPaceReal = 0, g_flowPaceGame = 0;   // where this pace began, on either clock
static const long kFlowPaceMax = 8;

static LONGLONG FlowQpc() {
    LARGE_INTEGER n;
    g_realQPC(&n);
    if (g_flowPace != 1)
        return g_flowPaceGame + (n.QuadPart - g_flowPaceReal) * g_flowPace;
    return n.QuadPart - g_flowSkew;
}

// The game clock goes on from where it stands, without a jump.
static void FlowSetPace(LONG64 pace) {
    if (!g_flowClock || pace == g_flowPace)
        return;
    LARGE_INTEGER n;
    g_realQPC(&n);
    const LONG64 game = g_flowPace != 1 ? g_flowPaceGame + (n.QuadPart - g_flowPaceReal) * g_flowPace
                                        : n.QuadPart - g_flowSkew;
    g_flowPaceReal = n.QuadPart;
    g_flowPaceGame = game;
    g_flowSkew = n.QuadPart - game;
    g_flowPace = pace;
}

// The game's own frame limiter sleeps for what is left of a frame on its clock.
static DWORD FlowSleepMs(DWORD ms) {
    return g_flowClock && g_flowPace != 1 && ms != INFINITE && IsMainThread() ? (DWORD)(ms / g_flowPace) : ms;
}

// H-518, AI play before the real clock starts: a sleep of the main thread takes time on its clock too. Within a
// frame that clock stands still. When FpsUnlock::LimitFrame's schedule got one frame ahead at the switch to rt
// mode, it slept 15 ms per look at the clock and needed over 64 looks: two seconds for every frame, and it
// never falls back. The load then took longer than the 180 s the harness waits for it.
static void SleptOnFrameClock(DWORD ms) {
    if (!g_turn || g_flowClock || ms == INFINITE || !IsMainThread())
        return;
    if (g_sleptFrame != g_frame) {
        g_sleptFrame = g_frame;
        g_sleptMs = 0;
    }
    g_sleptMs += ms;
}

static LONG64 SleptMs(LONG64 frame) { return g_sleptFrame == frame ? g_sleptMs : 0; }

static bool TurnSyncDue();   // this frame's image or hold needs every earlier frame shown and the workers idle

// H-280 (main thread, rt mode, at HarnessTick): wait until the render thread has presented every job handed off.
static void RtShotSync() {
    if (g_turn) {
        int done = RhiCaughtUp();
        if (done >= 0) {
            if (done)
                return;
            ++g_rtSyncWaits;
            ULONGLONG t0 = GetTickCount64();
            for (int spin = 0; RhiCaughtUp() == 0; ++spin) {
                if (GetTickCount64() - t0 >= kRtSyncTimeoutMs) {
                    ++g_rtSyncTimeouts;
                    ShimLog("rhi_sync: timeout f=%lld timeouts=%lld", (long long)g_frame, (long long)g_rtSyncTimeouts);
                    return;
                }
                if (spin < 64)
                    YieldProcessor();
                else if (spin < 256)
                    SwitchToThread();
                else
                    Sleep(1);
            }
            return;
        }
    }
    if (g_mtRtPresents >= g_rtJobs)
        return;
    ++g_rtSyncWaits;
    ULONGLONG t0 = GetTickCount64();
    for (int spin = 0; g_mtRtPresents < g_rtJobs; ++spin) {
        if (GetTickCount64() - t0 >= kRtSyncTimeoutMs) {
            ++g_rtSyncTimeouts;
            ShimLog("main_thread_clock: shot sync timeout f=%lld jobs=%lld presents=%lld timeouts=%lld%s",
                    (long long)g_frame, (long long)g_rtJobs, (long long)g_mtRtPresents,
                    (long long)g_rtSyncTimeouts, g_rtSyncTimeouts >= kRtSyncMaxTimeouts ? " (sync off)" : "");
            g_rtJobs = g_mtRtPresents;   // resync the counts
            if (g_rtSyncTimeouts >= kRtSyncMaxTimeouts)
                g_rtSync = false;
            return;
        }
        if (spin < 64)
            YieldProcessor();
        else if (spin < 256)
            SwitchToThread();
        else
            Sleep(1);
    }
}
// Startup movies need wall time between presents. Still run the input gate above.
static bool g_rtStream = false;
static bool g_rtNewGame = false;
static bool g_rtEnteredWorld = false;
static int  g_rtLastMenu = 0;
static LONG64 g_rtLastTickFrame = -1;
static const LONG64 MOVIE_FRAMES = 10;       // about a third of a second
static volatile LONG64 g_tickPresent = -1;   // how many frames had been shown at the last HarnessTick
static volatile LONG64 g_skipPresent = -1;   // and when a movie was last asked to end
static void RtStreamUpdateBeat();
static void RtStreamOnHarnessTick();

static BOOL WINAPI HkQPC(LARGE_INTEGER* lpPerfCount) {
    if (g_enabled && IsSchedWorkerThread()) {
        if (lpPerfCount)
            lpPerfCount->QuadPart = SchedWorkerQpc();
        return TRUE;
    }
    if (!g_enabled || GetCurrentThreadId() != g_mainTid) {
        return g_realQPC(lpPerfCount);
    }
    ++g_mainBeat;
    if (g_rtStream)
        RtStreamUpdateBeat();
    LONG64 f = g_frame;
    if (g_rtStream && g_harnessTickLo) {
        static LONG64 s_rtFrame = -1;
        uintptr_t ret = (uintptr_t)_ReturnAddress();
        if (ret >= g_harnessTickLo && ret < g_harnessTickHi && s_rtFrame != f) {
            s_rtFrame = f;
            RtStreamOnHarnessTick();
        }
    }
    if (g_drain && g_harnessTickLo) {
        // H-170: drain once per frame at FpsUnlock::HarnessTick (Main.cpp: just before Controls::Poll and
        // IOManager::UpdateQueue), where the main thread holds no RHI lock.
        static LONG64 s_drainFrame = -1;
        uintptr_t ret = (uintptr_t)_ReturnAddress();
        if (ret >= g_harnessTickLo && ret < g_harnessTickHi && s_drainFrame != f) {
            s_drainFrame = f;
            // AI play waits only where it takes a picture or holds. In between, the game's threads overlap as
            // they do for a player, so their races can show (G-197). VIBQA_TURN_DRAIN_EVERY=1: every frame.
            const bool due = !g_turn || TurnSyncDue();
            if (due)
                DrainWorkers();
            // Default settings (RenderThread on): the render thread presents the frame main handed off. Wait
            // until it has, so the turn's screenshot is written and the render thread is idle before the gate
            // samples the state and holds; image and state are then the same frame, as on the main thread.
            if (g_turn && due && (RhiCaughtUp() >= 0 || (g_rtMode && g_rtSync)))
                RtShotSync();
            if (g_turn)
                TurnGate();   // AI play: may hold this frame until the next action arrives
        }
    }
    if (g_mtClock) {
        uintptr_t ret = (uintptr_t)_ReturnAddress();
        if (ret >= g_mtHarnessLo && ret < g_mtHarnessHi && !g_mtIdleOpen) {
            g_mtIdleOpen = true;   // H-280: a Main::OnIdle has started
            if (g_rtMode && g_rtSync && (!g_turn || RhiCaughtUp() < 0))
                RtShotSync();
        }
    }
    // Startup movies need wall time between presents. Still run the input gate above.
    if ((g_turnNewGame && !g_turnEnteredWorld) || (g_rtStream && g_rtNewGame && !g_rtEnteredWorld))
        return g_realQPC(lpPerfCount);
    if (g_flowClock) {
        if (lpPerfCount)
            lpPerfCount->QuadPart = FlowQpc();
        return TRUE;
    }
    if (f != g_lastQpcFrame) {
        g_lastQpcFrame = f;
        g_sameFrameQpcCalls = 0;
    } else {
        ++g_sameFrameQpcCalls;
    }
    LONG64 clockFrame = f;
    bool harness = false;
    if ((g_loadPause || g_retailClock) && g_harnessTickLo) {
        uintptr_t ret = (uintptr_t)_ReturnAddress();
        if (ret >= g_harnessTickLo && ret < g_harnessTickHi) {
            if (g_loadPause)
                clockFrame = f - g_pausedFrames;
            harness = true;
            ++g_harnessQpcCalls;
        }
    }
    // HarnessTick stays on the exact 1/fps clock; the game reads the Retail ms clock if enabled (H-109).
    LONGLONG val = harness ? VirtualQpcForFrame(clockFrame) : GameQpcForFrame(clockFrame);
    // Spin-wait safety valve: only advance intra-frame time if a loop polls QPC > 64 times in one frame.
    if (g_sameFrameQpcCalls > 64) {
        val += (LONGLONG)(g_sameFrameQpcCalls - 64) * (g_realQpf / 10000LL);
    }
    val += SleptMs(f) * (g_realQpf / 1000LL);
    if (lpPerfCount)
        lpPerfCount->QuadPart = val;
    return TRUE;
}

static BOOL WINAPI HkQPF(LARGE_INTEGER* lpFrequency) {
    if (!g_enabled || GetCurrentThreadId() != g_mainTid) {
        return g_realQPF ? g_realQPF(lpFrequency) : QueryPerformanceFrequency(lpFrequency);
    }
    if (lpFrequency)
        lpFrequency->QuadPart = g_realQpf;
    return TRUE;
}

static DWORD WINAPI HkGetTickCount(void) {
    if (g_enabled && IsSchedWorkerThread())
        return (DWORD)SchedWorkerTick();
    if (!g_enabled || GetCurrentThreadId() != g_mainTid) {
        return g_realGetTickCount();
    }
    if (g_flowClock)
        return (DWORD)(g_baseTick + (ULONGLONG)((FlowQpc() - g_baseQpc) / (g_realQpf / 1000)));
    LONG64 f = g_frame;
    if (f != g_lastTickFrame) {
        g_lastTickFrame = f;
        g_sameFrameTickCalls = 0;
    } else {
        ++g_sameFrameTickCalls;
    }
    ULONGLONG ms = GameTickForFrame(f);
    if (g_sameFrameTickCalls > 64) {
        ms += (ULONGLONG)(g_sameFrameTickCalls - 64);
    }
    return (DWORD)(ms + (ULONGLONG)SleptMs(f));
}

static ULONGLONG WINAPI HkGetTickCount64(void) {
    if (g_enabled && IsSchedWorkerThread())
        return SchedWorkerTick();
    if (!g_enabled || GetCurrentThreadId() != g_mainTid) {
        return g_realGetTickCount64();
    }
    if (g_flowClock)
        return g_baseTick + (ULONGLONG)((FlowQpc() - g_baseQpc) / (g_realQpf / 1000));
    LONG64 f = g_frame;
    ULONGLONG ms = GameTickForFrame(f);
    return ms + (ULONGLONG)SleptMs(f);
}

// Fixed wall-clock matching Retail standin binkw32.cpp (OBLIVION_FIXED_CLOCK=1):
// FILETIME = 127900000000000000ULL + (100s + (eff) * 1/fps) * 10_000_000.
// When VIBQA_FILETIME_WORLD_FRAME (>= 0) is set and world anchor is latched,
// pin eff = g_fileTimeWorldFrame + (frame - g_worldAnchorFrame) so in-world _time64
// matches Retail regardless of actual boot->world frame count.
// Gives srand((UInt32)time(0)) in GlobalFunc.cpp a deterministic epoch matching Retail.
static ULONGLONG VirtualFileTimeForFrame(LONG64 frame) {
    if (g_jitterCount > 0) {
        if (g_fileTimeWorldFrame >= 0 && g_worldAnchored && g_worldAnchorFrame >= 0) {
            ULONGLONG baseWorldUs = 100000000ULL + ((ULONGLONG)g_fileTimeWorldFrame * 1000000ULL) / 60ULL;
            ULONGLONG deltaUs = (frame > g_worldAnchorFrame) ? (ULONGLONG)JitterCumUs(frame - g_worldAnchorFrame) : 0ULL;
            return 127900000000000000ULL + (baseWorldUs + deltaUs) * 10ULL;
        }
        ULONGLONG offFrames = (ULONGLONG)(g_fileTimeFrameOffset > 0 ? g_fileTimeFrameOffset : 0);
        ULONGLONG preUs = 100000000ULL + (offFrames * 1000000ULL) / 60ULL
                        + (ULONGLONG)JitterCumUs(frame > 0 ? frame : 0);
        return 127900000000000000ULL + preUs * 10ULL;
    }
    LONG64 eff = 0;
    if (g_fileTimeWorldFrame >= 0 && g_worldAnchored && g_worldAnchorFrame >= 0) {
        eff = g_fileTimeWorldFrame + (frame - g_worldAnchorFrame);
    } else {
        eff = frame + g_fileTimeFrameOffset;
    }
    if (eff < 0)
        eff = 0;
    ULONGLONG fps = (ULONGLONG)(g_virtualFps > 0 ? g_virtualFps : 60);
    ULONGLONG us = 100000000ULL + ((ULONGLONG)eff * 1000000ULL) / fps;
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
    // The intro waits for consumed audio before presenting its next frame.
    // Feed the null device in real time here. Per-present audio would stall it.
    if (g_turnNewGame && !g_turnEnteredWorld && EnsureRealOpenAL() && g_realAlGetProcAddress) {
        auto real = (PFN_alBufferCallbackSOFT)g_realAlGetProcAddress("alBufferCallbackSOFT");
        if (real) {
            ShimLog("TURN boot audio callback buffer=%u freq=%d", buffer, freq);
            real(buffer, format, freq, callback, userptr);
            return;
        }
    }
    EnterCriticalSection(&g_alCs);
    VirtualAlBuffer* b = FindAlBuffer(buffer, true);
    if (b) {
        b->freq = freq > 0 ? (uint32_t)freq : 44100u;
        b->blockAlign = AlFormatBlockAlign(format);
        b->format = format;
        b->callback = callback;
        b->userptr = userptr;
    }
    LeaveCriticalSection(&g_alCs);
    if (g_audioLog) {
        // viblivion's port::SoundBuffer (AudioOpenAL.cpp) is the userptr: uiBuffer at +44, uiBytes at +56 (x64).
        // Only read the size when the buffer id there matches, so a different layout logs bytes=-1.
        long long bytes = -1;
        if (userptr && *(const uint32_t*)((const uint8_t*)userptr + 44) == buffer)
            bytes = *(const uint32_t*)((const uint8_t*)userptr + 56);
        AUDLOG("bufcb buf=%u fmt=0x%X freq=%d user=%p bytes=%lld", buffer, (unsigned)format, (int)freq, userptr, bytes);
    }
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
            AUDLOG("attach src=%u buf=%u user=%p virt=%d", source, (ALuint)value, b->userptr, s ? 1 : 0);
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
            AUDLOG("play src=%u virt buf=%u prev=%d", source, s->buffer, s->state);
            s->state = SHIM_AL_PLAYING;
            s->sampleRem = 0;
            LeaveCriticalSection(&g_alCs);
            return;
        }
        LeaveCriticalSection(&g_alCs);
    }
    AUDLOG("play src=%u real", source);
    EnsureRealOpenAL();
    if (g_realAlSourcePlay) g_realAlSourcePlay(source);
}

static void HkAlSourceStop(ALuint source) {
    if (g_enabled) {
        EnterCriticalSection(&g_alCs);
        VirtualAlSource* s = FindAlSource(source, false);
        if (s && s->buffer) {
            AUDLOG("stop src=%u virt buf=%u prev=%d", source, s->buffer, s->state);
            s->state = SHIM_AL_STOPPED;
            s->sampleRem = 0;
            LeaveCriticalSection(&g_alCs);
            return;
        }
        LeaveCriticalSection(&g_alCs);
    }
    AUDLOG("stop src=%u real", source);
    EnsureRealOpenAL();
    if (g_realAlSourceStop) g_realAlSourceStop(source);
}

static void HkAlSourcePause(ALuint source) {
    if (g_enabled) {
        EnterCriticalSection(&g_alCs);
        VirtualAlSource* s = FindAlSource(source, false);
        if (s && s->buffer) {
            AUDLOG("pause src=%u virt buf=%u prev=%d", source, s->buffer, s->state);
            if (s->state == SHIM_AL_PLAYING)
                s->state = SHIM_AL_PAUSED;
            LeaveCriticalSection(&g_alCs);
            return;
        }
        LeaveCriticalSection(&g_alCs);
    }
    AUDLOG("pause src=%u real", source);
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
            AUDLOG("delsrc src=%u virt=%d", sources[i], s ? 1 : 0);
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

#include "live_sound.inl"

static void StepVirtualAudio() {
    uint64_t fps = (uint64_t)(g_virtualFps > 0 ? g_virtualFps : 60);
    uint8_t scratch[4096];
    EnterCriticalSection(&g_alCs);
    livesnd::Begin(fps);
    for (int i = 0; i < kMaxVirtualAlSlots; ++i) {
        VirtualAlSource* s = &g_alSrcs[i];
        if (!s->inUse || s->state != SHIM_AL_PLAYING || !s->buffer) {
            livesnd::Ended(*s);
            continue;
        }
        VirtualAlBuffer* b = FindAlBuffer(s->buffer, false);
        if (!b || !b->callback) {
            AUDLOG("end src=%u buf=%u reason=nobuf", s->source, s->buffer);
            s->state = SHIM_AL_STOPPED;
            continue;
        }
        uint64_t samples = 0;
        if (g_jitterCount > 0) {
            uint64_t stepUs = (uint64_t)(VirtualUsForFrame(g_frame + 1) - VirtualUsForFrame(g_frame));
            uint64_t num = (uint64_t)b->freq * stepUs + s->sampleRem;
            samples = num / 1000000ULL;
            s->sampleRem = num % 1000000ULL;
        } else {
            uint64_t num = (uint64_t)b->freq + s->sampleRem;
            samples = num / fps;
            s->sampleRem = num % fps;
        }
        uint32_t bytesLeft = (uint32_t)(samples * b->blockAlign);
        while (bytesLeft > 0) {
            uint32_t chunk = bytesLeft > sizeof(scratch) ? (uint32_t)sizeof(scratch) : bytesLeft;
            chunk -= chunk % b->blockAlign;
            if (chunk == 0) break;
            ALsizei got = b->callback(b->userptr, scratch, (ALsizei)chunk);
            livesnd::Put(scratch, got);
            if (got < (ALsizei)chunk) {
                AUDLOG("end src=%u buf=%u reason=short got=%d want=%u", s->source, s->buffer, (int)got, chunk);
                s->state = SHIM_AL_STOPPED;
                break;
            }
            bytesLeft -= chunk;
        }
        livesnd::Mix(*s, *b, samples);
    }
    livesnd::End();
    LeaveCriticalSection(&g_alCs);
}

// ---- World anchor detection (watches Harness.log for "in world") ----
static void CheckWorldAnchor() {
    if (!g_enabled || g_worldAnchored)
        return;
    if (g_bootAnchor) {
        g_jitterAnchorUs = JitterCumUs(g_frame);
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
                g_jitterAnchorUs = JitterCumUs(g_frame);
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

struct FindHwndCtx {
    HWND preferred;
    HWND fallback;
};

static BOOL CALLBACK EnumMainThreadWndProc(HWND hwnd, LPARAM lParam) {
    FindHwndCtx* ctx = (FindHwndCtx*)lParam;
    if (!g_headless && !IsWindowVisible(hwnd))
        return TRUE;
    char cls[64] = {};
    GetClassNameA(hwnd, cls, (int)sizeof(cls));
    if (_stricmp(cls, "Oblivion") == 0 || (g_headless && _stricmp(cls, "SDL_app") == 0)) {
        ctx->preferred = hwnd;
        return FALSE;
    }
    if (!ctx->fallback && IsWindowVisible(hwnd))
        ctx->fallback = hwnd;
    return TRUE;
}

static HWND FindMainThreadHwnd() {
    if (!g_mainTid)
        return nullptr;
    FindHwndCtx ctx = { nullptr, nullptr };
    EnumThreadWindows(g_mainTid, EnumMainThreadWndProc, (LPARAM)&ctx);
    return ctx.preferred ? ctx.preferred : ctx.fallback;
}

// ---- Opt-in SEH-guarded read-only PDB telemetry & closed-loop face <FormID> ----
struct PdbTelemetryConfig {
    uint64_t rvaPlayer;
    uint64_t rvaInterfaceMgr;
    uint64_t rvaSky;
    uint64_t rvaGetFormByNumericID;
    uint64_t rvaGetActorFloatValue;
    uint64_t rvaPCBaseHealthMult;
    uint64_t rvaPCBaseMagickaMult;
    // Verified x64 Oblivion.pdb struct offsets (overridable via VIBQA_PDB_RVAS)
    uint32_t offFormType;      // TESForm::cFormType (+0x08)
    uint32_t offFormId;        // TESForm::iFormID (+0x10)
    uint32_t offRefBase;       // TESObjectREFR::data.pObjectReference (+0x30)
    uint32_t offPitch;         // TESObjectREFR::data.Angle.x (+0x38)
    uint32_t offRoll;          // TESObjectREFR::data.Angle.y (+0x3C)
    uint32_t offYaw;           // TESObjectREFR::data.Angle.z (+0x40)
    uint32_t offPos;           // TESObjectREFR::data.Location (+0x44)
    uint32_t offCell;          // TESObjectREFR::pParentCell (+0x60)
    uint32_t offCellId;        // TESObjectCELL::iFormID (+0x10)
    uint32_t offCellFlags;     // TESObjectCELL::cCellFlags (+0x40)
    uint32_t offImMode;        // InterfaceManager::cMenuMode (+0x10)
    uint32_t offSkyWeather;    // Sky::pCurrentWeather (+0x20)
    uint32_t offSkyHour;       // Sky::fCurrentGameHour (+0x10C)
    uint32_t offPcMagicMod;    // PlayerCharacter::MagicActorValueModifiers (+0x2D4)
    uint32_t offPcScriptMod;   // PlayerCharacter::ScriptActorValueModifiers (+0x3F4)
    uint32_t offPcHealthMod;   // PlayerCharacter::fHealthModifier (+0x514)
    uint32_t offPcMagickaMod;  // PlayerCharacter::fMagickaModifier (+0x518)
    uint32_t offPcFatigueMod;  // PlayerCharacter::fFatigueModifier (+0x51C)
    uint32_t offPcGameMod;     // PlayerCharacter::GameActorValueModifiers (+0x520)
    uint32_t offNpcSpellPts;   // TESActorBaseData::actorData.usSpellPoints (+0x4C)
    uint32_t offNpcFatigue;    // TESActorBaseData::actorData.usFatigue (+0x4E)
    uint32_t offNpcHealth;     // TESHealthForm::iHealth (+0xE8)
    uint32_t offNpcAttr;       // TESAttributes::cAttribute (+0xF8)
    // AI play turn gate only (no compiled-in default: 0 = not supplied; the session resolves them from the PDB)
    uint32_t offImFade;        // InterfaceManager::bLockMenuModeForFade
    uint32_t offImActivateRef; // InterfaceManager::pActivateRef
    uint32_t offImReticle;     // InterfaceManager::pTargetReticle (optional)
    uint32_t offImEnterStack;  // InterfaceManager::iEnterStack[10]
    // AI play senses v2 (`nearby`, compass); 0 = not supplied and the reads are skipped.
    uint64_t rvaTes;           // TES* tes
    uint32_t offTesGrid;       // TES::pGridCellA (GridCellArray*)
    uint32_t offGridDim;       // GridCellArray -> GridArray::iDimension
    uint32_t offGridCells;     // GridCellArray::pGridCellA (GridCell[dim*dim])
    uint32_t sizeGridCell;     // sizeof(GridCell)
    uint32_t offCellRefs;      // TESObjectCELL::listReferences (BSSimpleList<TESObjectREFR*> by value)
    uint32_t offFormFlags;     // TESForm::iFormFlags
    uint32_t offActorLife;     // Actor::eLifeState
    uint32_t offPcCombatList;  // PlayerCharacter::pPlayerCombatList (BSSimpleList<TESObjectREFR*>*)
    uint32_t offPcQuestTargets;// PlayerCharacter::listQuestTargets (BSSimpleList<TESQuestTarget*> by value)
    uint32_t offPcActiveQuest; // PlayerCharacter::pActiveQuest
    uint32_t offQtTargetRef;   // TESQuestTarget::m_pTargetRef
    uint32_t offQtLoadDoor;    // TESQuestTarget::m_pClosestLoadDoor
    // AI play senses v3 (menus, body state, watch list); 0 = not supplied and the reads are skipped.
    uint64_t rvaMenuList;      // Menu::xMenuList (NiTArray<Tile*>, by value)
    uint64_t rvaItemCount;     // Script::GetItemCountConditionFunction(ref, form, 0, double&)
    uint64_t rvaAvCond;        // Script::GetActorValueConditionFunction(ref, (void*)av, 0, double&)
    uint64_t rvaBaseAvCond;    // Script::GetBaseActorValueConditionFunction(ref, (void*)av, 0, double&)
    uint64_t rvaOpenStateCond; // Script::GetOpenStateConditionFunction(ref, 0, 0, double&) -> 1=open..4=closing
    uint64_t rvaQuestStageDone;// TESQuest::IsStageDone(this, UInt8)
    uint32_t offArrBase;       // NiTArray::m_pBase
    uint32_t offArrMax;        // NiTArray::m_usMaxSize (UInt16)
    uint32_t offImCursorReal;  // InterfaceManager::sRealCursorPos (NiPoint3: x px, depth, z px from top)
    uint32_t offTileName;      // Tile::xName (BSStringT: m_data first)
    uint32_t offTileTraits;    // Tile::xTraits (NiTList<Value*>)
    uint32_t offTileChildren;  // Tile::xChildren (NiTList<Tile*>)
    uint32_t offListHead;      // NiTListBase::m_pkHead
    uint32_t offItemNext;      // NiTListItem::m_pkNext
    uint32_t offItemElem;      // NiTListItem::m_element
    uint32_t offTvIndex;       // Tile::Value::iIndex (UInt16)
    uint32_t offTvValue;       // Tile::Value::fValue
    uint32_t offTvString;      // Tile::Value::xString (m_data first)
    uint32_t offActorInWater;  // Actor::bInWater
    uint32_t offActorUnderWater;// Actor::bHasEnteredUnderWater
    uint32_t offActorProcess;  // MobileObject::pCurrentProcess
    uint32_t offProcMoveMode;  // HighProcess::sMoveMode (UInt16, 0x400 sneaking, 0x800 swimming)
    uint32_t offProcBreath;    // HighProcess::fBreathTimer
    uint32_t offProcWeaponDrawn;// MiddleHighProcess::bWeaponDrawn
    uint32_t offQuestStage;    // TESQuest::cCurrentStage (UInt8)
    uint32_t offProcSitSleep;  // MiddleHighProcess::cSitSleepState (UInt8), AI-294
    uint32_t offProcAnimAction;// HighProcess::sAnimAction (SInt16 ANIMATION_ACTION), AI-352
    uint32_t offProcCurPackage;// BaseProcess::pCurrentPackage, AI-352
    uint32_t offCcTargetLos;   // CombatController::bTargetLineOfSight, AI-352
    uint32_t offCcStrategy;    // CombatController::eCurrentStrategy, AI-352
    uint64_t rvaVtCombatCtrl;  // CombatController::`vftable', AI-352
    uint32_t offCcTargetList;  // CombatController::pTargetList, AI-364: whom it is after
    uint32_t offCcCanReach;    // CombatController::bCanReachTarget, AI-364: the game's own path test
    uint32_t offCcManeuver;    // CombatController::eManeuverState, AI-364
    uint32_t offRef3d;         // TESObjectREFR::m_spData3D, AI-370: what is drawn for a reference
    uint32_t offAvBound;       // NiAVObject::m_kWorldBound (centre, then radius), AI-370
    uint64_t rvaVtMidHighProc; // MiddleHighProcess::`vftable'
    uint64_t rvaVtHighProc;    // HighProcess::`vftable'
    uint64_t rvaSneakLevel;    // HUDReticle::iDetectionLevel (optional)
};

struct PdbSamplePod {
    int mode;
    uint32_t cellId;
    uint32_t cflags;
    float pos[3];
    float rot[2];
    bool hasPlayer;
    bool hasCell;
    bool hasHp;
    bool hasMp;
    bool hasFatigue;
    bool hasWeather;
    bool hasGameHour;
    float hp;
    float mp;
    float fatigue;
    uint32_t weatherId;
    float gameHour;
};

static PdbTelemetryConfig g_pdb = {
    0, 0, 0, 0, 0, 0, 0,
    0x08u, 0x10u, 0x30u, 0x38u, 0x3Cu, 0x40u, 0x44u, 0x60u,
    0x10u, 0x40u, 0x10u, 0x20u, 0x10Cu,
    0x2D4u, 0x3F4u, 0x514u, 0x518u, 0x51Cu, 0x520u,
    0x4Cu, 0x4Eu, 0xE8u, 0xF8u
};
// A missing offset is distinct from zero, which is valid for Wedge::eReaction.
static struct PersuasionLayout {
    uint32_t tileMenu = UINT32_MAX;
    uint32_t menuRoot = UINT32_MAX;
    uint32_t menuClass = UINT32_MAX;
    uint32_t menuSize = UINT32_MAX;
    uint32_t state = UINT32_MAX;
    uint32_t disposition = UINT32_MAX;
    uint32_t dispositionTile = UINT32_MAX;
    uint32_t wedges = UINT32_MAX;
    uint32_t wedgesEnd = UINT32_MAX;
    uint32_t wedgeSize = UINT32_MAX;
    uint32_t reaction = UINT32_MAX;
    uint32_t action = UINT32_MAX;
    uint32_t sizePct = UINT32_MAX;
    uint32_t picked = UINT32_MAX;
    uint32_t dimmer = UINT32_MAX;
} g_persuasion;
// Possessions layouts are optional. Some real member offsets are zero.
static struct PossessionsLayout {
    uint32_t container = UINT32_MAX;
    uint32_t spells = UINT32_MAX;
    uint32_t extraHead = UINT32_MAX;
    uint32_t selected = UINT32_MAX;
    uint32_t magic = UINT32_MAX;
    uint32_t baseCount = UINT32_MAX;
    uint32_t baseForm = UINT32_MAX;
    uint32_t changes = UINT32_MAX;
    uint32_t changeList = UINT32_MAX;
    uint32_t weight = UINT32_MAX;
    uint32_t delta = UINT32_MAX;
    uint32_t changeForm = UINT32_MAX;
    uint32_t stackList = UINT32_MAX;
    uint32_t extraType = UINT32_MAX;
    uint32_t extraNext = UINT32_MAX;
    uint32_t listNext = UINT32_MAX;
    uint32_t listItem = UINT32_MAX;
    uint32_t wornFlags = UINT32_MAX;
    uint32_t followers = UINT32_MAX;
    uint32_t controlsOff = UINT32_MAX;
    uint64_t defaultSpell = 0;
    uint64_t capacityFn = 0;
    uint64_t baseAvFn = 0;
} g_possessions;
static struct ActiveEffectsLayout {
    uint32_t list = UINT32_MAX;
    uint32_t next = UINT32_MAX;
    uint32_t item = UINT32_MAX;
    uint32_t elapsed = UINT32_MAX;
    uint32_t spell = UINT32_MAX;
    uint32_t effect = UINT32_MAX;
    uint32_t started = UINT32_MAX;
    uint32_t finished = UINT32_MAX;
    uint32_t done = UINT32_MAX;
    uint32_t magnitude = UINT32_MAX;
    uint32_t duration = UINT32_MAX;
    uint32_t type = UINT32_MAX;
    uint32_t source = UINT32_MAX;
    uint32_t code = UINT32_MAX;
    uint64_t formIdFn = 0;
} g_activeEffects;
static struct GroundTruthLayout {
    uint32_t edlHead = UINT32_MAX;
    uint32_t exCount = UINT32_MAX;
    uint32_t exHealth = UINT32_MAX;
    uint32_t exCharge = UINT32_MAX;
    uint32_t exSoul = UINT32_MAX;
    uint32_t exPoison = UINT32_MAX;
    uint32_t exLock = UINT32_MAX;
    uint32_t lockBaseLevel = UINT32_MAX;
    uint32_t lockKey = UINT32_MAX;
    uint32_t lockFlags = UINT32_MAX;
    uint32_t exTeleport = UINT32_MAX;
    uint32_t tpLinkedDoor = UINT32_MAX;
    uint32_t tpPos = UINT32_MAX;
    uint32_t procCharCtrl = UINT32_MAX;
    uint32_t ccCtxState = UINT32_MAX;
    uint32_t ccSurfState = UINT32_MAX;
    uint32_t ccSurfNorm = UINT32_MAX;
    uint32_t ccFallTime = UINT32_MAX;
    uint32_t dhQuests = UINT32_MAX;
    uint32_t questFlags = UINT32_MAX;
    uint32_t questStages = UINT32_MAX;
    uint32_t qstageIdx = UINT32_MAX;
    uint32_t qstageDone = UINT32_MAX;
    uint64_t dataHandler = 0;
    uint64_t lockGetLevelFn = 0;
    uint64_t lockIsLockedFn = 0;
} g_gt;
static bool             g_pdbHasRvas = false;
static HANDLE           g_stateFile = INVALID_HANDLE_VALUE;
static CRITICAL_SECTION g_stateCs;
static LONG64           g_lastStateSampleFrame = -1;
static LONG64           g_stateEvery = 1;
static bool             g_sawVkPresent = false;

static bool IsValidUserPtr(uintptr_t p) {
    return p >= 0x10000ULL && p <= 0x00007FFFFFFFFFFFULL;
}

static bool IsFiniteFloat(float v) {
    uint32_t bits = 0;
    memcpy(&bits, &v, sizeof(bits));
    return (bits & 0x7F800000u) != 0x7F800000u;
}

static bool ApplyPdbRvaKey(const char* key, uint64_t val) {
    if (!key || !*key)
        return false;
    if (_stricmp(key, "pPlayer") == 0 || _stricmp(key, "player") == 0 ||
        _stricmp(key, "rva_player") == 0 || _stricmp(key, "PlayerCharacter::pPlayer") == 0) {
        g_pdb.rvaPlayer = val;
        return true;
    }
    if (_stricmp(key, "InterfaceManager::pInstance") == 0 || _stricmp(key, "InterfaceManager") == 0 ||
        _stricmp(key, "im") == 0 || _stricmp(key, "pIM") == 0 || _stricmp(key, "rva_im") == 0 ||
        _stricmp(key, "interface_manager") == 0) {
        g_pdb.rvaInterfaceMgr = val;
        return true;
    }
    if (_stricmp(key, "Sky::pInstance") == 0 || _stricmp(key, "Sky") == 0 ||
        _stricmp(key, "sky") == 0 || _stricmp(key, "rva_sky") == 0 || _stricmp(key, "pSky") == 0) {
        g_pdb.rvaSky = val;
        return true;
    }
    if (_stricmp(key, "TESForm::GetFormByNumericID") == 0 || _stricmp(key, "GetFormByNumericID") == 0 ||
        _stricmp(key, "get_form") == 0 || _stricmp(key, "rva_get_form") == 0 ||
        _stricmp(key, "LookupFormByID") == 0) {
        g_pdb.rvaGetFormByNumericID = val;
        return true;
    }
    if (_stricmp(key, "PlayerCharacter::GetActorFloatValue") == 0 ||
        _stricmp(key, "Actor::GetActorFloatValue") == 0 ||
        _stricmp(key, "GetActorFloatValue") == 0 || _stricmp(key, "rva_get_av_float") == 0) {
        g_pdb.rvaGetActorFloatValue = val;
        return true;
    }
    if (_stricmp(key, "fPCBaseHealthMult") == 0 || _stricmp(key, "rva_pc_base_health_mult") == 0 ||
        _stricmp(key, "rva_hp_mult") == 0) {
        g_pdb.rvaPCBaseHealthMult = val;
        return true;
    }
    if (_stricmp(key, "fPCBaseMagickaMult") == 0 || _stricmp(key, "rva_pc_base_magicka_mult") == 0 ||
        _stricmp(key, "rva_mp_mult") == 0) {
        g_pdb.rvaPCBaseMagickaMult = val;
        return true;
    }
    if (_stricmp(key, "harness_tick") == 0 || _stricmp(key, "FpsUnlock::HarnessTick") == 0) {
        g_rvaHarnessTick = val;
        return true;
    }
    if (_stricmp(key, "harness_tick_size") == 0) {
        g_harnessTickSize = val;
        return true;
    }
    if (_stricmp(key, "main_loop") == 0 || _stricmp(key, "WinMain") == 0) {
        g_rvaMainLoop = val;
        return true;
    }
    if (_stricmp(key, "main_loop_size") == 0) {
        g_mainLoopSize = val;
        return true;
    }
    if (_stricmp(key, "harness_shots") == 0 || _stricmp(key, "sHarnessShots") == 0) {
        g_rvaHarnessShots = val;
        return true;
    }
    if (_strnicmp(key, "thread_proc_", 12) == 0) {
        // H-69: start routines of the worker threads VIBQA_THREAD_MODE=sched schedules.
        if (g_numSchedProcs >= kMaxSchedProcs || val == 0)
            return false;
        g_schedProcRvas[g_numSchedProcs] = val;
        strncpy_s(g_schedProcNames[g_numSchedProcs], sizeof(g_schedProcNames[0]), key + 12, _TRUNCATE);
        ++g_numSchedProcs;
        return true;
    }
    if (_stricmp(key, "off_form_type") == 0) { g_pdb.offFormType = (uint32_t)val; return true; }
    if (_stricmp(key, "off_form_id") == 0) { g_pdb.offFormId = (uint32_t)val; return true; }
    if (_stricmp(key, "off_ref_base") == 0) { g_pdb.offRefBase = (uint32_t)val; return true; }
    if (_stricmp(key, "off_angle") == 0) {
        g_pdb.offPitch = (uint32_t)val;
        g_pdb.offRoll = (uint32_t)val + 4u;
        g_pdb.offYaw = (uint32_t)val + 8u;
        return true;
    }
    if (_stricmp(key, "off_pitch") == 0 || _stricmp(key, "off_angle_x") == 0) {
        g_pdb.offPitch = (uint32_t)val;
        return true;
    }
    if (_stricmp(key, "off_roll") == 0 || _stricmp(key, "off_angle_y") == 0) {
        g_pdb.offRoll = (uint32_t)val;
        return true;
    }
    if (_stricmp(key, "off_yaw") == 0 || _stricmp(key, "off_angle_z") == 0 || _stricmp(key, "off_rot") == 0) {
        g_pdb.offYaw = (uint32_t)val;
        return true;
    }
    if (_stricmp(key, "off_pos") == 0 || _stricmp(key, "off_location") == 0) {
        g_pdb.offPos = (uint32_t)val;
        return true;
    }
    if (_stricmp(key, "off_cell") == 0 || _stricmp(key, "off_parent_cell") == 0) {
        g_pdb.offCell = (uint32_t)val;
        return true;
    }
    if (_stricmp(key, "off_cell_id") == 0) { g_pdb.offCellId = (uint32_t)val; return true; }
    if (_stricmp(key, "off_cell_flags") == 0) { g_pdb.offCellFlags = (uint32_t)val; return true; }
    if (_stricmp(key, "off_im_mode") == 0 || _stricmp(key, "off_mode") == 0 || _stricmp(key, "off_menu_mode") == 0) {
        g_pdb.offImMode = (uint32_t)val;
        return true;
    }
    if (_stricmp(key, "off_sky_weather") == 0 || _stricmp(key, "off_weather") == 0) {
        g_pdb.offSkyWeather = (uint32_t)val;
        return true;
    }
    if (_stricmp(key, "off_sky_hour") == 0 || _stricmp(key, "off_game_hour") == 0) {
        g_pdb.offSkyHour = (uint32_t)val;
        return true;
    }
    if (_stricmp(key, "off_pc_magic_mod") == 0) { g_pdb.offPcMagicMod = (uint32_t)val; return true; }
    if (_stricmp(key, "off_pc_script_mod") == 0) { g_pdb.offPcScriptMod = (uint32_t)val; return true; }
    if (_stricmp(key, "off_pc_health_mod") == 0) { g_pdb.offPcHealthMod = (uint32_t)val; return true; }
    if (_stricmp(key, "off_pc_magicka_mod") == 0) { g_pdb.offPcMagickaMod = (uint32_t)val; return true; }
    if (_stricmp(key, "off_pc_fatigue_mod") == 0) { g_pdb.offPcFatigueMod = (uint32_t)val; return true; }
    if (_stricmp(key, "off_pc_game_mod") == 0) { g_pdb.offPcGameMod = (uint32_t)val; return true; }
    if (_stricmp(key, "off_npc_spell_pts") == 0) { g_pdb.offNpcSpellPts = (uint32_t)val; return true; }
    if (_stricmp(key, "off_npc_fatigue") == 0) { g_pdb.offNpcFatigue = (uint32_t)val; return true; }
    if (_stricmp(key, "off_npc_health") == 0) { g_pdb.offNpcHealth = (uint32_t)val; return true; }
    if (_stricmp(key, "off_npc_attr") == 0) { g_pdb.offNpcAttr = (uint32_t)val; return true; }
    if (_stricmp(key, "off_im_fade") == 0) { g_pdb.offImFade = (uint32_t)val; return true; }
    if (_stricmp(key, "off_im_activate_ref") == 0) { g_pdb.offImActivateRef = (uint32_t)val; return true; }
    if (_stricmp(key, "off_im_reticle") == 0) { g_pdb.offImReticle = (uint32_t)val; return true; }
    if (_stricmp(key, "off_im_enter_stack") == 0) { g_pdb.offImEnterStack = (uint32_t)val; return true; }
    if (_stricmp(key, "tes") == 0) { g_pdb.rvaTes = val; return true; }
    if (_stricmp(key, "off_tes_grid") == 0) { g_pdb.offTesGrid = (uint32_t)val; return true; }
    if (_stricmp(key, "off_grid_dim") == 0) { g_pdb.offGridDim = (uint32_t)val; return true; }
    if (_stricmp(key, "off_grid_cells") == 0) { g_pdb.offGridCells = (uint32_t)val; return true; }
    if (_stricmp(key, "size_grid_cell") == 0) { g_pdb.sizeGridCell = (uint32_t)val; return true; }
    if (_stricmp(key, "off_cell_refs") == 0) { g_pdb.offCellRefs = (uint32_t)val; return true; }
    if (_stricmp(key, "off_form_flags") == 0) { g_pdb.offFormFlags = (uint32_t)val; return true; }
    if (_stricmp(key, "off_actor_life") == 0) { g_pdb.offActorLife = (uint32_t)val; return true; }
    if (_stricmp(key, "off_pc_combat_list") == 0) { g_pdb.offPcCombatList = (uint32_t)val; return true; }
    if (_stricmp(key, "off_pc_quest_targets") == 0) { g_pdb.offPcQuestTargets = (uint32_t)val; return true; }
    if (_stricmp(key, "off_pc_active_quest") == 0) { g_pdb.offPcActiveQuest = (uint32_t)val; return true; }
    if (_stricmp(key, "off_qt_target_ref") == 0) { g_pdb.offQtTargetRef = (uint32_t)val; return true; }
    if (_stricmp(key, "off_qt_load_door") == 0) { g_pdb.offQtLoadDoor = (uint32_t)val; return true; }
    if (_stricmp(key, "menu_list") == 0) { g_pdb.rvaMenuList = val; return true; }
    if (_stricmp(key, "item_count_fn") == 0) { g_pdb.rvaItemCount = val; return true; }
    if (_stricmp(key, "av_cond_fn") == 0) { g_pdb.rvaAvCond = val; return true; }
    if (_stricmp(key, "base_av_cond_fn") == 0) { g_pdb.rvaBaseAvCond = val; return true; }
    if (_stricmp(key, "open_state_cond_fn") == 0) { g_pdb.rvaOpenStateCond = val; return true; }
    if (_stricmp(key, "quest_stage_done_fn") == 0) { g_pdb.rvaQuestStageDone = val; return true; }
    if (_stricmp(key, "off_arr_base") == 0) { g_pdb.offArrBase = (uint32_t)val; return true; }
    if (_stricmp(key, "off_arr_max") == 0) { g_pdb.offArrMax = (uint32_t)val; return true; }
    if (_stricmp(key, "off_im_cursor_real") == 0) { g_pdb.offImCursorReal = (uint32_t)val; return true; }
    if (_stricmp(key, "off_tile_name") == 0) { g_pdb.offTileName = (uint32_t)val; return true; }
    if (_stricmp(key, "off_tile_traits") == 0) { g_pdb.offTileTraits = (uint32_t)val; return true; }
    if (_stricmp(key, "off_tile_children") == 0) { g_pdb.offTileChildren = (uint32_t)val; return true; }
    if (_stricmp(key, "off_list_head") == 0) { g_pdb.offListHead = (uint32_t)val; return true; }
    if (_stricmp(key, "off_item_next") == 0) { g_pdb.offItemNext = (uint32_t)val; return true; }
    if (_stricmp(key, "off_item_elem") == 0) { g_pdb.offItemElem = (uint32_t)val; return true; }
    if (_stricmp(key, "off_tv_index") == 0) { g_pdb.offTvIndex = (uint32_t)val; return true; }
    if (_stricmp(key, "off_tv_value") == 0) { g_pdb.offTvValue = (uint32_t)val; return true; }
    if (_stricmp(key, "off_tv_string") == 0) { g_pdb.offTvString = (uint32_t)val; return true; }
    if (_stricmp(key, "off_actor_in_water") == 0) { g_pdb.offActorInWater = (uint32_t)val; return true; }
    if (_stricmp(key, "off_actor_under_water") == 0) { g_pdb.offActorUnderWater = (uint32_t)val; return true; }
    if (_stricmp(key, "off_actor_process") == 0) { g_pdb.offActorProcess = (uint32_t)val; return true; }
    if (_stricmp(key, "off_proc_move_mode") == 0) { g_pdb.offProcMoveMode = (uint32_t)val; return true; }
    if (_stricmp(key, "off_proc_breath") == 0) { g_pdb.offProcBreath = (uint32_t)val; return true; }
    if (_stricmp(key, "off_proc_weapon_drawn") == 0) { g_pdb.offProcWeaponDrawn = (uint32_t)val; return true; }
    if (_stricmp(key, "off_quest_stage") == 0) { g_pdb.offQuestStage = (uint32_t)val; return true; }
    if (_stricmp(key, "off_proc_sit_sleep") == 0) { g_pdb.offProcSitSleep = (uint32_t)val; return true; }
    if (_stricmp(key, "off_proc_anim_action") == 0) { g_pdb.offProcAnimAction = (uint32_t)val; return true; }
    if (_stricmp(key, "off_proc_cur_package") == 0) { g_pdb.offProcCurPackage = (uint32_t)val; return true; }
    if (_stricmp(key, "off_cc_target_los") == 0) { g_pdb.offCcTargetLos = (uint32_t)val; return true; }
    if (_stricmp(key, "off_cc_strategy") == 0) { g_pdb.offCcStrategy = (uint32_t)val; return true; }
    if (_stricmp(key, "vt_combat_ctrl") == 0) { g_pdb.rvaVtCombatCtrl = val; return true; }
    if (_stricmp(key, "off_cc_target_list") == 0) { g_pdb.offCcTargetList = (uint32_t)val; return true; }
    if (_stricmp(key, "off_cc_can_reach") == 0) { g_pdb.offCcCanReach = (uint32_t)val; return true; }
    if (_stricmp(key, "off_cc_maneuver") == 0) { g_pdb.offCcManeuver = (uint32_t)val; return true; }
    if (_stricmp(key, "rt_busy") == 0) { g_rvaRtBusy = val; return true; }
    if (_stricmp(key, "rhi_renderer") == 0) { g_rvaRhiRenderer = val; return true; }
    if (_stricmp(key, "vt_vk_device") == 0) { g_rvaVtVkDevice = val; return true; }
    if (_stricmp(key, "off_ren_device") == 0) { g_offRenDevice = (uint32_t)val; return true; }
    if (_stricmp(key, "off_vk_api_frame") == 0) { g_offVkApiFrame = (uint32_t)val; return true; }
    if (_stricmp(key, "off_vk_exec_frame") == 0) { g_offVkExecFrame = (uint32_t)val; return true; }
    if (_stricmp(key, "off_ref_3d") == 0) { g_pdb.offRef3d = (uint32_t)val; return true; }
    if (_stricmp(key, "off_av_bound") == 0) { g_pdb.offAvBound = (uint32_t)val; return true; }
    if (_stricmp(key, "vt_mid_high_proc") == 0) { g_pdb.rvaVtMidHighProc = val; return true; }
    if (_stricmp(key, "vt_high_proc") == 0) { g_pdb.rvaVtHighProc = val; return true; }
    if (_stricmp(key, "sneak_level") == 0) { g_pdb.rvaSneakLevel = val; return true; }
    if (_stricmp(key, "pers_tile_menu") == 0) { g_persuasion.tileMenu = (uint32_t)val; return true; }
    if (_stricmp(key, "pers_menu_root") == 0) { g_persuasion.menuRoot = (uint32_t)val; return true; }
    if (_stricmp(key, "pers_menu_class") == 0) { g_persuasion.menuClass = (uint32_t)val; return true; }
    if (_stricmp(key, "pers_menu_size") == 0) { g_persuasion.menuSize = (uint32_t)val; return true; }
    if (_stricmp(key, "pers_state") == 0) { g_persuasion.state = (uint32_t)val; return true; }
    if (_stricmp(key, "pers_disposition") == 0) { g_persuasion.disposition = (uint32_t)val; return true; }
    if (_stricmp(key, "pers_disposition_tile") == 0) { g_persuasion.dispositionTile = (uint32_t)val; return true; }
    if (_stricmp(key, "pers_wedges") == 0) { g_persuasion.wedges = (uint32_t)val; return true; }
    if (_stricmp(key, "pers_wedges_end") == 0) { g_persuasion.wedgesEnd = (uint32_t)val; return true; }
    if (_stricmp(key, "pers_wedge_size") == 0) { g_persuasion.wedgeSize = (uint32_t)val; return true; }
    if (_stricmp(key, "pers_reaction") == 0) { g_persuasion.reaction = (uint32_t)val; return true; }
    if (_stricmp(key, "pers_action") == 0) { g_persuasion.action = (uint32_t)val; return true; }
    if (_stricmp(key, "pers_size_pct") == 0) { g_persuasion.sizePct = (uint32_t)val; return true; }
    if (_stricmp(key, "pers_picked") == 0) { g_persuasion.picked = (uint32_t)val; return true; }
    if (_stricmp(key, "pers_dimmer") == 0) { g_persuasion.dimmer = (uint32_t)val; return true; }
    if (_stricmp(key, "pos_container") == 0) { g_possessions.container = (uint32_t)val; return true; }
    if (_stricmp(key, "pos_spells") == 0) { g_possessions.spells = (uint32_t)val; return true; }
    if (_stricmp(key, "pos_extra_head") == 0) { g_possessions.extraHead = (uint32_t)val; return true; }
    if (_stricmp(key, "pos_selected") == 0) { g_possessions.selected = (uint32_t)val; return true; }
    if (_stricmp(key, "pos_magic") == 0) { g_possessions.magic = (uint32_t)val; return true; }
    if (_stricmp(key, "pos_base_count") == 0) { g_possessions.baseCount = (uint32_t)val; return true; }
    if (_stricmp(key, "pos_base_form") == 0) { g_possessions.baseForm = (uint32_t)val; return true; }
    if (_stricmp(key, "pos_changes") == 0) { g_possessions.changes = (uint32_t)val; return true; }
    if (_stricmp(key, "pos_change_list") == 0) { g_possessions.changeList = (uint32_t)val; return true; }
    if (_stricmp(key, "pos_weight") == 0) { g_possessions.weight = (uint32_t)val; return true; }
    if (_stricmp(key, "pos_delta") == 0) { g_possessions.delta = (uint32_t)val; return true; }
    if (_stricmp(key, "pos_change_form") == 0) { g_possessions.changeForm = (uint32_t)val; return true; }
    if (_stricmp(key, "pos_stack_list") == 0) { g_possessions.stackList = (uint32_t)val; return true; }
    if (_stricmp(key, "pos_extra_type") == 0) { g_possessions.extraType = (uint32_t)val; return true; }
    if (_stricmp(key, "pos_extra_next") == 0) { g_possessions.extraNext = (uint32_t)val; return true; }
    if (_stricmp(key, "pos_list_next") == 0) { g_possessions.listNext = (uint32_t)val; return true; }
    if (_stricmp(key, "pos_list_item") == 0) { g_possessions.listItem = (uint32_t)val; return true; }
    if (_stricmp(key, "pos_worn_flags") == 0) { g_possessions.wornFlags = (uint32_t)val; return true; }
    if (_stricmp(key, "pos_followers") == 0) { g_possessions.followers = (uint32_t)val; return true; }
    if (_stricmp(key, "pos_controls_off") == 0) { g_possessions.controlsOff = (uint32_t)val; return true; }
    if (_stricmp(key, "pos_default_spell") == 0) { g_possessions.defaultSpell = val; return true; }
    if (_stricmp(key, "pos_capacity_fn") == 0) { g_possessions.capacityFn = val; return true; }
    if (_stricmp(key, "pos_base_av_fn") == 0) { g_possessions.baseAvFn = val; return true; }
    if (_stricmp(key, "ae_list") == 0) { g_activeEffects.list = (uint32_t)val; return true; }
    if (_stricmp(key, "ae_next") == 0) { g_activeEffects.next = (uint32_t)val; return true; }
    if (_stricmp(key, "ae_item") == 0) { g_activeEffects.item = (uint32_t)val; return true; }
    if (_stricmp(key, "ae_elapsed") == 0) { g_activeEffects.elapsed = (uint32_t)val; return true; }
    if (_stricmp(key, "ae_spell") == 0) { g_activeEffects.spell = (uint32_t)val; return true; }
    if (_stricmp(key, "ae_effect") == 0) { g_activeEffects.effect = (uint32_t)val; return true; }
    if (_stricmp(key, "ae_started") == 0) { g_activeEffects.started = (uint32_t)val; return true; }
    if (_stricmp(key, "ae_finished") == 0) { g_activeEffects.finished = (uint32_t)val; return true; }
    if (_stricmp(key, "ae_done") == 0) { g_activeEffects.done = (uint32_t)val; return true; }
    if (_stricmp(key, "ae_magnitude") == 0) { g_activeEffects.magnitude = (uint32_t)val; return true; }
    if (_stricmp(key, "ae_duration") == 0) { g_activeEffects.duration = (uint32_t)val; return true; }
    if (_stricmp(key, "ae_type") == 0) { g_activeEffects.type = (uint32_t)val; return true; }
    if (_stricmp(key, "ae_source") == 0) { g_activeEffects.source = (uint32_t)val; return true; }
    if (_stricmp(key, "ae_code") == 0) { g_activeEffects.code = (uint32_t)val; return true; }
    if (_stricmp(key, "ae_form_id_fn") == 0) { g_activeEffects.formIdFn = val; return true; }
    if (_stricmp(key, "gt_edl_phead") == 0) { g_gt.edlHead = (uint32_t)val; return true; }
    if (_stricmp(key, "gt_ex_count") == 0) { g_gt.exCount = (uint32_t)val; return true; }
    if (_stricmp(key, "gt_ex_health") == 0) { g_gt.exHealth = (uint32_t)val; return true; }
    if (_stricmp(key, "gt_ex_charge") == 0) { g_gt.exCharge = (uint32_t)val; return true; }
    if (_stricmp(key, "gt_ex_soul") == 0) { g_gt.exSoul = (uint32_t)val; return true; }
    if (_stricmp(key, "gt_ex_poison") == 0) { g_gt.exPoison = (uint32_t)val; return true; }
    if (_stricmp(key, "gt_ex_lock") == 0) { g_gt.exLock = (uint32_t)val; return true; }
    if (_stricmp(key, "gt_lock_base_level") == 0) { g_gt.lockBaseLevel = (uint32_t)val; return true; }
    if (_stricmp(key, "gt_lock_key") == 0) { g_gt.lockKey = (uint32_t)val; return true; }
    if (_stricmp(key, "gt_lock_flags") == 0) { g_gt.lockFlags = (uint32_t)val; return true; }
    if (_stricmp(key, "gt_ex_teleport") == 0) { g_gt.exTeleport = (uint32_t)val; return true; }
    if (_stricmp(key, "gt_tp_linked_door") == 0) { g_gt.tpLinkedDoor = (uint32_t)val; return true; }
    if (_stricmp(key, "gt_tp_pos") == 0) { g_gt.tpPos = (uint32_t)val; return true; }
    if (_stricmp(key, "gt_proc_char_ctrl") == 0) { g_gt.procCharCtrl = (uint32_t)val; return true; }
    if (_stricmp(key, "gt_cc_ctx_state") == 0) { g_gt.ccCtxState = (uint32_t)val; return true; }
    if (_stricmp(key, "gt_cc_surf_state") == 0) { g_gt.ccSurfState = (uint32_t)val; return true; }
    if (_stricmp(key, "gt_cc_surf_norm") == 0) { g_gt.ccSurfNorm = (uint32_t)val; return true; }
    if (_stricmp(key, "gt_cc_fall_time") == 0) { g_gt.ccFallTime = (uint32_t)val; return true; }
    if (_stricmp(key, "gt_dh_quests") == 0) { g_gt.dhQuests = (uint32_t)val; return true; }
    if (_stricmp(key, "gt_quest_flags") == 0) { g_gt.questFlags = (uint32_t)val; return true; }
    if (_stricmp(key, "gt_quest_stages") == 0) { g_gt.questStages = (uint32_t)val; return true; }
    if (_stricmp(key, "gt_qstage_idx") == 0) { g_gt.qstageIdx = (uint32_t)val; return true; }
    if (_stricmp(key, "gt_qstage_done") == 0) { g_gt.qstageDone = (uint32_t)val; return true; }
    if (_stricmp(key, "gt_data_handler") == 0) { g_gt.dataHandler = val; return true; }
    if (_stricmp(key, "gt_lock_get_level_fn") == 0) { g_gt.lockGetLevelFn = val; return true; }
    if (_stricmp(key, "gt_lock_is_locked_fn") == 0) { g_gt.lockIsLockedFn = val; return true; }
    return false;
}

static int ParsePdbRvas(const char* raw) {
    if (!raw)
        return 0;
    const char* p = raw;
    while (*p == ' ' || *p == '\t' || *p == '\r' || *p == '\n')
        ++p;
    if (!*p)
        return 0;

    int applied = 0;
    if (*p == '{') {
        ++p;
        while (*p) {
            while (*p == ' ' || *p == '\t' || *p == '\r' || *p == '\n' || *p == ',')
                ++p;
            if (*p == '}' || !*p)
                break;
            if (*p != '"') {
                ++p;
                continue;
            }
            ++p;
            char key[96] = {};
            int kn = 0;
            while (*p && *p != '"') {
                if (*p == '\\' && p[1])
                    ++p;
                if (kn < (int)sizeof(key) - 1)
                    key[kn++] = *p;
                ++p;
            }
            if (*p == '"')
                ++p;
            while (*p && *p != ':' && *p != '}')
                ++p;
            if (*p != ':')
                break;
            ++p;
            while (*p == ' ' || *p == '\t' || *p == '\r' || *p == '\n')
                ++p;
            bool quoted = false;
            if (*p == '"') {
                quoted = true;
                ++p;
            }
            char vbuf[64] = {};
            int vn = 0;
            while (*p && (quoted ? (*p != '"') : (*p != ',' && *p != '}' && *p != ' ' && *p != '\t' && *p != '\r' && *p != '\n'))) {
                if (vn < (int)sizeof(vbuf) - 1)
                    vbuf[vn++] = *p;
                ++p;
            }
            if (quoted && *p == '"')
                ++p;
            if (vn > 0 && strcmp(vbuf, "null") != 0) {
                char* endPtr = nullptr;
                int base = (quoted || (vbuf[0] == '0' && (vbuf[1] == 'x' || vbuf[1] == 'X'))) ? 16 : 10;
                uint64_t val = _strtoui64(vbuf, &endPtr, base);
                if (endPtr != vbuf && ApplyPdbRvaKey(key, val))
                    ++applied;
            }
        }
        return applied;
    }

    while (*p) {
        while (*p == ' ' || *p == '\t' || *p == ';' || *p == ',' || *p == '\r' || *p == '\n')
            ++p;
        if (!*p)
            break;
        char key[96] = {};
        int kn = 0;
        while (*p && *p != '=' && *p != ';' && *p != ',' && *p != '\r' && *p != '\n') {
            if (kn < (int)sizeof(key) - 1)
                key[kn++] = *p;
            ++p;
        }
        while (kn > 0 && (key[kn - 1] == ' ' || key[kn - 1] == '\t'))
            key[--kn] = '\0';
        if (*p != '=') {
            while (*p && *p != ';' && *p != ',')
                ++p;
            continue;
        }
        ++p;
        while (*p == ' ' || *p == '\t')
            ++p;
        char vbuf[64] = {};
        int vn = 0;
        while (*p && *p != ';' && *p != ',' && *p != ' ' && *p != '\t' && *p != '\r' && *p != '\n') {
            if (*p != '"' && *p != '\'' && vn < (int)sizeof(vbuf) - 1)
                vbuf[vn++] = *p;
            ++p;
        }
        if (vn > 0) {
            char* endPtr = nullptr;
            uint64_t val = _strtoui64(vbuf, &endPtr, 16);
            if (endPtr != vbuf && ApplyPdbRvaKey(key, val))
                ++applied;
        }
    }
    return applied;
}

static bool SamplePdbStatePod(uintptr_t exeBase, const PdbTelemetryConfig* cfg, PdbSamplePod* out) {
    memset(out, 0, sizeof(*out));
    if (!IsValidUserPtr(exeBase) || !cfg)
        return false;

    __try {
        if (cfg->rvaInterfaceMgr != 0) {
            uintptr_t im = *(volatile uintptr_t*)(exeBase + (uintptr_t)cfg->rvaInterfaceMgr);
            if (IsValidUserPtr(im)) {
                out->mode = (int)*(volatile uint8_t*)(im + cfg->offImMode);
            }
        }

        uintptr_t pl = 0;
        if (cfg->rvaPlayer != 0) {
            pl = *(volatile uintptr_t*)(exeBase + (uintptr_t)cfg->rvaPlayer);
        }
        if (IsValidUserPtr(pl)) {
            float px = *(volatile float*)(pl + cfg->offPos + 0);
            float py = *(volatile float*)(pl + cfg->offPos + 4);
            float pz = *(volatile float*)(pl + cfg->offPos + 8);
            float pitch = *(volatile float*)(pl + cfg->offPitch);
            float yaw = *(volatile float*)(pl + cfg->offYaw);
            if (IsFiniteFloat(px) && IsFiniteFloat(py) && IsFiniteFloat(pz) &&
                IsFiniteFloat(pitch) && IsFiniteFloat(yaw)) {
                out->hasPlayer = true;
                out->pos[0] = px;
                out->pos[1] = py;
                out->pos[2] = pz;
                out->rot[0] = pitch;
                out->rot[1] = yaw;
            }

            uintptr_t cell = *(volatile uintptr_t*)(pl + cfg->offCell);
            if (IsValidUserPtr(cell)) {
                out->hasCell = true;
                out->cellId = *(volatile uint32_t*)(cell + cfg->offCellId);
                out->cflags = (uint32_t)*(volatile uint8_t*)(cell + cfg->offCellFlags);
            }

            uintptr_t npc = *(volatile uintptr_t*)(pl + cfg->offRefBase);
            if (IsValidUserPtr(npc)) {
                uint8_t attrs[8] = {};
                for (int i = 0; i < 8; ++i)
                    attrs[i] = *(volatile uint8_t*)(npc + cfg->offNpcAttr + (uint32_t)i);

                float magicStr = *(volatile float*)(pl + cfg->offPcMagicMod + 0u * 4u);
                float scriptStr = *(volatile float*)(pl + cfg->offPcScriptMod + 0u * 4u);
                float gameStr = *(volatile float*)(pl + cfg->offPcGameMod + 0u * 4u);
                float magicInt = *(volatile float*)(pl + cfg->offPcMagicMod + 1u * 4u);
                float scriptInt = *(volatile float*)(pl + cfg->offPcScriptMod + 1u * 4u);
                float gameInt = *(volatile float*)(pl + cfg->offPcGameMod + 1u * 4u);
                float magicWil = *(volatile float*)(pl + cfg->offPcMagicMod + 2u * 4u);
                float scriptWil = *(volatile float*)(pl + cfg->offPcScriptMod + 2u * 4u);
                float gameWil = *(volatile float*)(pl + cfg->offPcGameMod + 2u * 4u);
                float magicAgi = *(volatile float*)(pl + cfg->offPcMagicMod + 3u * 4u);
                float scriptAgi = *(volatile float*)(pl + cfg->offPcScriptMod + 3u * 4u);
                float gameAgi = *(volatile float*)(pl + cfg->offPcGameMod + 3u * 4u);
                float magicEnd = *(volatile float*)(pl + cfg->offPcMagicMod + 5u * 4u);
                float scriptEnd = *(volatile float*)(pl + cfg->offPcScriptMod + 5u * 4u);
                float gameEnd = *(volatile float*)(pl + cfg->offPcGameMod + 5u * 4u);

                int32_t avStr = (int32_t)floorf((float)attrs[0] + magicStr + scriptStr + gameStr);
                int32_t avInt = (int32_t)floorf((float)attrs[1] + magicInt + scriptInt + gameInt);
                int32_t avWil = (int32_t)floorf((float)attrs[2] + magicWil + scriptWil + gameWil);
                int32_t avAgi = (int32_t)floorf((float)attrs[3] + magicAgi + scriptAgi + gameAgi);
                int32_t avEnd = (int32_t)floorf((float)attrs[5] + magicEnd + scriptEnd + gameEnd);

                uint16_t usSpellPts = *(volatile uint16_t*)(npc + cfg->offNpcSpellPts);
                uint16_t usFatigue = *(volatile uint16_t*)(npc + cfg->offNpcFatigue);
                int32_t iHealth = *(volatile int32_t*)(npc + cfg->offNpcHealth);

                float fFatMod = *(volatile float*)(pl + cfg->offPcFatigueMod);
                float magFat = *(volatile float*)(pl + cfg->offPcMagicMod + 10u * 4u);
                float scrFat = *(volatile float*)(pl + cfg->offPcScriptMod + 10u * 4u);
                float fat = (float)usFatigue + (float)(avStr + avWil + avAgi + avEnd) + magFat + scrFat + fFatMod;
                if (IsFiniteFloat(fat)) {
                    out->hasFatigue = true;
                    out->fatigue = fat;
                }

                if (cfg->rvaPCBaseHealthMult != 0) {
                    float hpMult = *(volatile float*)(exeBase + (uintptr_t)cfg->rvaPCBaseHealthMult);
                    if (IsFiniteFloat(hpMult)) {
                        float fHpMod = *(volatile float*)(pl + cfg->offPcHealthMod);
                        float magHp = *(volatile float*)(pl + cfg->offPcMagicMod + 8u * 4u);
                        float scrHp = *(volatile float*)(pl + cfg->offPcScriptMod + 8u * 4u);
                        float hp = (float)iHealth + (float)(int32_t)((float)avEnd * hpMult) + magHp + scrHp + fHpMod;
                        if (IsFiniteFloat(hp)) {
                            out->hasHp = true;
                            out->hp = hp;
                        }
                    }
                }

                if (cfg->rvaPCBaseMagickaMult != 0) {
                    float mpMult = *(volatile float*)(exeBase + (uintptr_t)cfg->rvaPCBaseMagickaMult);
                    if (IsFiniteFloat(mpMult)) {
                        float fMpMod = *(volatile float*)(pl + cfg->offPcMagickaMod);
                        float magMp = *(volatile float*)(pl + cfg->offPcMagicMod + 9u * 4u);
                        float scrMp = *(volatile float*)(pl + cfg->offPcScriptMod + 9u * 4u);
                        float mmMag = *(volatile float*)(pl + cfg->offPcMagicMod + 40u * 4u);
                        float mmScr = *(volatile float*)(pl + cfg->offPcScriptMod + 40u * 4u);
                        float mmGam = *(volatile float*)(pl + cfg->offPcGameMod + 40u * 4u);
                        float magMultAv = mmMag + mmScr + mmGam;
                        float fMagScale = (magMultAv != 0.0f) ? (magMultAv / 10.0f) : 1.0f;
                        float baseMp = (float)usSpellPts + (float)(int32_t)((double)avInt * (double)mpMult + (double)avInt);
                        float mp = baseMp * fMagScale + magMp + scrMp + fMpMod;
                        if (IsFiniteFloat(mp)) {
                            out->hasMp = true;
                            out->mp = mp;
                        }
                    }
                }
            }

            if (cfg->rvaGetActorFloatValue != 0 && (!out->hasHp || !out->hasMp || !out->hasFatigue)) {
                typedef float (*PFN_GetActorFloatValue)(void*, int);
                PFN_GetActorFloatValue getAv = (PFN_GetActorFloatValue)(exeBase + (uintptr_t)cfg->rvaGetActorFloatValue);
                if (!out->hasHp) {
                    float hp = getAv((void*)pl, 8);
                    if (IsFiniteFloat(hp)) { out->hasHp = true; out->hp = hp; }
                }
                if (!out->hasMp) {
                    float mp = getAv((void*)pl, 9);
                    if (IsFiniteFloat(mp)) { out->hasMp = true; out->mp = mp; }
                }
                if (!out->hasFatigue) {
                    float fat = getAv((void*)pl, 10);
                    if (IsFiniteFloat(fat)) { out->hasFatigue = true; out->fatigue = fat; }
                }
            }
        }

        if (cfg->rvaSky != 0) {
            uintptr_t sky = *(volatile uintptr_t*)(exeBase + (uintptr_t)cfg->rvaSky);
            if (IsValidUserPtr(sky)) {
                uintptr_t wthr = *(volatile uintptr_t*)(sky + cfg->offSkyWeather);
                if (IsValidUserPtr(wthr)) {
                    uint32_t wid = *(volatile uint32_t*)(wthr + cfg->offFormId);
                    if (wid != 0) {
                        out->hasWeather = true;
                        out->weatherId = wid;
                    }
                }
                float hr = *(volatile float*)(sky + cfg->offSkyHour);
                if (IsFiniteFloat(hr)) {
                    out->hasGameHour = true;
                    out->gameHour = hr;
                }
            }
        }
        return true;
    } __except (EXCEPTION_EXECUTE_HANDLER) {
        return false;
    }
}

static void EmitStateTelemetry() {
    if (!g_enabled || !g_worldAnchored || !g_pdbHasRvas || g_stateFile == INVALID_HANDLE_VALUE)
        return;
    if (g_pdb.rvaPlayer == 0 && g_pdb.rvaInterfaceMgr == 0 && g_pdb.rvaSky == 0)
        return;
    LONG64 curFrame = g_frame;
    if (curFrame == g_lastStateSampleFrame)
        return;
    LONG64 relFrame = curFrame - g_worldAnchorFrame;
    if (relFrame < 0)
        return;
    if (g_stateEvery > 1 && (relFrame % g_stateEvery) != 0)
        return;

    uintptr_t exeBase = (uintptr_t)GetModuleHandleA(nullptr);
    PdbSamplePod s;
    if (!SamplePdbStatePod(exeBase, &g_pdb, &s))
        return;
    g_lastStateSampleFrame = curFrame;

    char line[1024];
    int n = _snprintf_s(
        line, sizeof(line), _TRUNCATE,
        "{\"frame\":%lld,\"world_frame\":%lld,\"script_frame\":%lld,\"mode\":%d,\"cell_id\":\"0x%08X\",\"cflags\":%u,"
        "\"pos\":[%.6f,%.6f,%.6f],\"rot\":[%.6f,%.6f]",
        (long long)curFrame, (long long)relFrame, (long long)(relFrame - g_pausedFrames), s.mode,
        (unsigned)(s.hasCell ? s.cellId : 0u), (unsigned)(s.hasCell ? s.cflags : 0u),
        (double)(s.hasPlayer ? s.pos[0] : 0.0f),
        (double)(s.hasPlayer ? s.pos[1] : 0.0f),
        (double)(s.hasPlayer ? s.pos[2] : 0.0f),
        (double)(s.hasPlayer ? s.rot[0] : 0.0f),
        (double)(s.hasPlayer ? s.rot[1] : 0.0f));
    if (n <= 0)
        return;
    if (s.hasHp && n < (int)sizeof(line) - 32) {
        int m = _snprintf_s(line + n, sizeof(line) - (size_t)n, _TRUNCATE, ",\"hp\":%.3f", (double)s.hp);
        if (m > 0) n += m;
    }
    if (s.hasMp && n < (int)sizeof(line) - 32) {
        int m = _snprintf_s(line + n, sizeof(line) - (size_t)n, _TRUNCATE, ",\"mp\":%.3f", (double)s.mp);
        if (m > 0) n += m;
    }
    if (s.hasFatigue && n < (int)sizeof(line) - 32) {
        int m = _snprintf_s(line + n, sizeof(line) - (size_t)n, _TRUNCATE, ",\"fatigue\":%.3f", (double)s.fatigue);
        if (m > 0) n += m;
    }
    if (s.hasWeather && n < (int)sizeof(line) - 32) {
        int m = _snprintf_s(line + n, sizeof(line) - (size_t)n, _TRUNCATE, ",\"weather_id\":\"0x%08X\"", (unsigned)s.weatherId);
        if (m > 0) n += m;
    }
    if (s.hasGameHour && n < (int)sizeof(line) - 32) {
        int m = _snprintf_s(line + n, sizeof(line) - (size_t)n, _TRUNCATE, ",\"game_hour\":%.6f", (double)s.gameHour);
        if (m > 0) n += m;
    }
    if (g_jitterCount > 0 && n < (int)sizeof(line) - 32) {
        LONG64 dtUs = (curFrame > 0) ? (VirtualUsForFrame(curFrame) - VirtualUsForFrame(curFrame - 1)) : 0;
        int m = _snprintf_s(line + n, sizeof(line) - (size_t)n, _TRUNCATE, ",\"dt_us\":%lld", (long long)dtUs);
        if (m > 0) n += m;
    }
    if (n >= (int)sizeof(line) - 3)
        return;
    line[n++] = '}';
    line[n++] = '\n';
    line[n] = '\0';

    EnterCriticalSection(&g_stateCs);
    DWORD written = 0;
    WriteFile(g_stateFile, line, (DWORD)n, &written, nullptr);
    LeaveCriticalSection(&g_stateCs);
}

static int DoFacePod(uintptr_t exeBase, const PdbTelemetryConfig* cfg, uint32_t formId,
                     float* outYaw, float* outDist, float* outDz, uintptr_t* outForm) {
    typedef void* (*PFN_GetFormByNumericID)(uint32_t);
    __try {
        uintptr_t pl = *(volatile uintptr_t*)(exeBase + (uintptr_t)cfg->rvaPlayer);
        if (!IsValidUserPtr(pl))
            return 0;
        PFN_GetFormByNumericID getForm = (PFN_GetFormByNumericID)(exeBase + (uintptr_t)cfg->rvaGetFormByNumericID);
        uintptr_t form = (uintptr_t)getForm(formId);
        if (outForm)
            *outForm = form;
        if (!IsValidUserPtr(form))
            return 0;
        float fx = *(volatile float*)(form + cfg->offPos + 0);
        float fy = *(volatile float*)(form + cfg->offPos + 4);
        float fz = *(volatile float*)(form + cfg->offPos + 8);
        float px = *(volatile float*)(pl + cfg->offPos + 0);
        float py = *(volatile float*)(pl + cfg->offPos + 4);
        float pz = *(volatile float*)(pl + cfg->offPos + 8);
        if (!IsFiniteFloat(fx) || !IsFiniteFloat(fy) || !IsFiniteFloat(fz) ||
            !IsFiniteFloat(px) || !IsFiniteFloat(py) || !IsFiniteFloat(pz))
            return -2;
        float dx = fx - px;
        float dy = fy - py;
        float dz = fz - pz;
        float yaw = atan2f(dx, dy);
        float dist = sqrtf(dx * dx + dy * dy);
        if (!IsFiniteFloat(yaw))
            return -2;
        *(volatile float*)(pl + cfg->offYaw) = yaw;
        if (outYaw) *outYaw = yaw;
        if (outDist) *outDist = dist;
        if (outDz) *outDz = dz;
        return 1;
    } __except (EXCEPTION_EXECUTE_HANDLER) {
        return -1;
    }
}

static void DoFace(uint32_t formId, LONG64 relFrame) {
    if (!g_pdbHasRvas || g_pdb.rvaPlayer == 0 || g_pdb.rvaGetFormByNumericID == 0) {
        ShimLog("FACE f=%lld rel=%lld id=%08X ok=0 skipped=no_rvas",
                (long long)g_frame, (long long)relFrame, (unsigned)formId);
        return;
    }
    uintptr_t exeBase = (uintptr_t)GetModuleHandleA(nullptr);
    if (!IsValidUserPtr(exeBase))
        return;
    float yaw = 0.0f, dist = 0.0f, dz = 0.0f;
    uintptr_t form = 0;
    int ok = DoFacePod(exeBase, &g_pdb, formId, &yaw, &dist, &dz, &form);
    ShimLog("FACE f=%lld rel=%lld id=%08X form=0x%llX ok=%d yaw=%.6f dist=%.3f dz=%.3f",
            (long long)g_frame, (long long)relFrame, (unsigned)formId,
            (unsigned long long)form, ok, (double)yaw, (double)dist, (double)dz);
}

static void InitStateTelemetry() {
    static char rvaBuf[16384] = {};
    DWORD rvaLen = GetEnvironmentVariableA("VIBQA_PDB_RVAS", rvaBuf, sizeof(rvaBuf));
    if (rvaLen > 0 && rvaLen < sizeof(rvaBuf)) {
        int n = ParsePdbRvas(rvaBuf);
        g_pdbHasRvas = (n > 0);
        ShimLog("pdb_rvas: parsed=%d player=0x%llX im=0x%llX sky=0x%llX get_form=0x%llX av_float=0x%llX hp_mult=0x%llX mp_mult=0x%llX",
                n, (unsigned long long)g_pdb.rvaPlayer, (unsigned long long)g_pdb.rvaInterfaceMgr,
                (unsigned long long)g_pdb.rvaSky, (unsigned long long)g_pdb.rvaGetFormByNumericID,
                (unsigned long long)g_pdb.rvaGetActorFloatValue,
                (unsigned long long)g_pdb.rvaPCBaseHealthMult, (unsigned long long)g_pdb.rvaPCBaseMagickaMult);
    }

    char everyBuf[32] = {};
    if (GetEnvironmentVariableA("VIBQA_STATE_EVERY", everyBuf, sizeof(everyBuf)) > 0 && everyBuf[0]) {
        LONG64 ev = _strtoi64(everyBuf, nullptr, 10);
        if (ev >= 1)
            g_stateEvery = ev;
    }

    char statePath[MAX_PATH] = {};
    DWORD spLen = GetEnvironmentVariableA("VIBQA_STATE_LOG", statePath, sizeof(statePath));
    if (spLen > 0 && spLen < sizeof(statePath) && statePath[0] && g_pdbHasRvas) {
        g_stateFile = CreateFileA(statePath, GENERIC_WRITE, FILE_SHARE_READ | FILE_SHARE_WRITE,
                                  nullptr, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, nullptr);
        ShimLog("state_log: path='%s' open=%d every=%lld",
                statePath, g_stateFile != INVALID_HANDLE_VALUE ? 1 : 0, (long long)g_stateEvery);
    } else if (spLen > 0 && statePath[0]) {
        ShimLog("state_log: skipped path='%s' (VIBQA_PDB_RVAS unset)", statePath);
    }
}

// ---- H-87: full sHarnessShots past the 255-char INI cap ----
static void InitHarnessShots() {
    DWORD need = GetEnvironmentVariableA("VIBQA_HARNESS_SHOTS", nullptr, 0);
    if (need <= 1)
        return;
    char* buf = (char*)malloc(need);
    if (!buf)
        return;
    DWORD got = GetEnvironmentVariableA("VIBQA_HARNESS_SHOTS", buf, need);
    if (got == 0 || got >= need) {
        free(buf);
        return;
    }
    g_harnessShotsFull = buf;
    ShimLog("harness_shots: full list %lu chars, rva=0x%llX%s", (unsigned long)got,
            (unsigned long long)g_rvaHarnessShots, g_rvaHarnessShots ? "" : " (no RVA: INI value stays)");
}

// Called once per present on the main thread (HarnessTick runs on the same thread). Re-points the
// setting whenever its value is not the full list (the INI read sets it once at startup).
static void ApplyHarnessShots() {
    if (!g_harnessShotsFull || !g_rvaHarnessShots || g_harnessShotsOff)
        return;
    uintptr_t exeBase = (uintptr_t)GetModuleHandleA(nullptr);
    if (!IsValidUserPtr(exeBase))
        return;
    const char** slot = (const char**)(exeBase + (uintptr_t)g_rvaHarnessShots);   // Setting::uValue.str
    __try {
        const char* cur = slot[0];
        if (cur == g_harnessShotsFull)
            return;
        // Setting::pKey follows uValue; "sHarnessShots:General" ('S' once the INI value was read).
        const char* key = slot[1];
        if (!IsValidUserPtr((uintptr_t)key) || _stricmp(key, "sHarnessShots:General") != 0) {
            g_harnessShotsOff = true;
            ShimLog("harness_shots: f=%lld rva=0x%llX is not the sHarnessShots setting; left unchanged",
                    (long long)g_frame, (unsigned long long)g_rvaHarnessShots);
            return;
        }
        size_t curLen = IsValidUserPtr((uintptr_t)cur) ? strlen(cur) : 0;
        slot[0] = g_harnessShotsFull;
        ShimLog("harness_shots: f=%lld replaced the %zu-char INI value with the %zu-char full list",
                (long long)g_frame, curLen, strlen(g_harnessShotsFull));
    } __except (EXCEPTION_EXECUTE_HANDLER) {
        g_harnessShotsOff = true;
        ShimLog("harness_shots: f=%lld access fault at rva=0x%llX; left unchanged",
                (long long)g_frame, (unsigned long long)g_rvaHarnessShots);
    }
}

// Only pad scripts attach a device. Let the game discover it by hotplug
// and poll it through both SDL APIs, including the game's own dead zones.
static bool SetPadAxis(int axis, int value) {
    using Attach = int (*)(int, int, int, int);
    using Open = void* (*)(int);
    using SetAxis = int (*)(void*, int, int16_t);
    using Hint = int (*)(const char*, const char*);
    static auto attach = (Attach)GetProcAddress(g_hRealSdl, "SDL_JoystickAttachVirtual");
    static auto open = (Open)GetProcAddress(g_hRealSdl, "SDL_JoystickOpen");
    static auto setAxis = (SetAxis)GetProcAddress(g_hRealSdl, "SDL_JoystickSetVirtualAxis");
    static auto hint = (Hint)GetProcAddress(g_hRealSdl, "SDL_SetHint");
    static bool attempted = false;
    static void* pad = nullptr;
    if (!attempted) {
        attempted = true;
        if (!attach || !open || !setAxis || !hint)
            return false;
        hint("SDL_JOYSTICK_ALLOW_BACKGROUND_EVENTS", "1");
        // SDL_JOYSTICK_TYPE_GAMECONTROLLER, six axes and 21 buttons.
        int slot = attach(1, 6, 21, 0);
        ShimLog("pad: virtual device index=%d", slot);
        if (slot != 0)
            return false;  // Gameplay reads device zero. Never drive a physical pad.
        void* device = open(slot);
        if (device && !setAxis(device, 4, -32768) && !setAxis(device, 5, -32768))
            pad = device;
    }
    return pad && setAxis(pad, axis, (int16_t)value) == 0;
}

static void AdvanceInputScript() {
    if (!g_enabled)
        return;
    CheckWorldAnchor();
    if (!g_worldAnchored)
        return;

    LONG64 relFrame = ScriptRelFrame();
    Uint32 ts = (Uint32)VirtualTickForFrame(g_frame);

    bool padChanged = false;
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
                if (g_turn) {
                    if (down) ++g_turnDel.keyDown;
                    else ++g_turnDel.keyUp;
                }
                ShimLog("IN f=%lld rel=%lld kbd dik=0x%02X sc=%u %s",
                        (long long)g_frame, (long long)relFrame, dik, (unsigned)sc, down ? "down" : "up");
            }
        } else if (ev.type == EV_PAD_AXIS) {
            bool ok = SetPadAxis(ev.a, ev.b);
            padChanged |= ok;
            ShimLog("IN f=%lld rel=%lld pad axis=%d value=%d ok=%d",
                    (long long)g_frame, (long long)relFrame, ev.a, ev.b, (int)ok);
        } else if (ev.type == EV_MOUSE_MOVE) {
            g_mouseDx += ev.a;
            g_mouseDy += ev.b;
            if (g_turn) {
                g_turnDel.mouseDx += ev.a;
                g_turnDel.mouseDy += ev.b;
            }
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
                if (g_turn) {
                    if (down) ++g_turnDel.btnDown;
                    else ++g_turnDel.btnUp;
                }
                ShimLog("IN f=%lld rel=%lld btn=%d sdl=%u %s",
                        (long long)g_frame, (long long)relFrame, ev.a, (unsigned)sdlBtn, down ? "down" : "up");
            }
        } else if (ev.type == EV_MOUSE_WHEEL) {
            SDL_Event_Abi sev;
            memset(&sev, 0, sizeof(sev));
            sev.wheel.type = SDL_MOUSEWHEEL_EVENT;
            sev.wheel.timestamp = ts;
            sev.wheel.windowID = 1;
            sev.wheel.y = ev.a;
            sev.wheel.preciseY = (float)ev.a;
            PushSynthEvent(sev);
            ShimLog("IN f=%lld rel=%lld wheel y=%d", (long long)g_frame, (long long)relFrame, ev.a);
        } else if (ev.type == EV_ALT_F4) {
            HWND hwnd = FindMainThreadHwnd();
            ShimLog("IN f=%lld rel=%lld alt_f4 hwnd=0x%p",
                    (long long)g_frame, (long long)relFrame, (void*)hwnd);
            if (hwnd) {
                g_allowRealAltF4Pump = true;
                PostMessageA(hwnd, WM_SYSKEYDOWN, VK_MENU, (LPARAM)((0x38u << 16) | (1u << 29) | 1u));
                PostMessageA(hwnd, WM_SYSKEYDOWN, VK_F4,   (LPARAM)((0x3Eu << 16) | (1u << 29) | 1u));
                if (g_realSdlPumpEvents)
                    g_realSdlPumpEvents();
            }
        } else if (ev.type == EV_FACE) {
            DoFace((uint32_t)ev.a, relFrame);
        } else if (ev.type == EV_CLIPBOARD) {
            if (ev.a >= 0 && ev.a < g_numClipTexts) {
                g_synthClipboard = g_clipTexts[ev.a];
                ShimLog("IN f=%lld rel=%lld clipboard len=%zu",
                        (long long)g_frame, (long long)relFrame,
                        g_synthClipboard ? strlen(g_synthClipboard) : 0);
            }
        }
    }
    if (padChanged) {
        // A virtual write is pending until SDL updates. Publish the complete
        // axis set together before the game polls on this same frame.
        static auto update = (void (*)())GetProcAddress(g_hRealSdl, "SDL_JoystickUpdate");
        if (update) update();
        else ShimLog("pad: SDL_JoystickUpdate unavailable");
    }
}

// ---- H-23 / H-31 load-paused script clock ----
static bool SampleModeCell(uintptr_t exeBase, int* mode, uint32_t* cellId, float pos[3], bool* hasPos) {
    *mode = 0;
    *cellId = 0;
    *hasPos = false;
    __try {
        uintptr_t im = *(volatile uintptr_t*)(exeBase + (uintptr_t)g_pdb.rvaInterfaceMgr);
        if (!IsValidUserPtr(im))
            return false;
        *mode = (int)*(volatile uint8_t*)(im + g_pdb.offImMode);
        uintptr_t pl = *(volatile uintptr_t*)(exeBase + (uintptr_t)g_pdb.rvaPlayer);
        if (IsValidUserPtr(pl)) {
            uintptr_t cell = *(volatile uintptr_t*)(pl + g_pdb.offCell);
            if (IsValidUserPtr(cell))
                *cellId = *(volatile uint32_t*)(cell + g_pdb.offCellId);
            for (int i = 0; i < 3; ++i)
                pos[i] = *(volatile float*)(pl + g_pdb.offPos + 4u * (uint32_t)i);
            *hasPos = IsFiniteFloat(pos[0]) && IsFiniteFloat(pos[1]) && IsFiniteFloat(pos[2]);
        }
        return true;
    } __except (EXCEPTION_EXECUTE_HANDLER) {
        return false;
    }
}

// Called once per presented frame, before g_frame advances. A frame counted as paused
// does not advance ScriptRelFrame() for the frames after it (see the g_loadPause comment).
static void UpdateLoadPause() {
    if (!g_loadPause || !g_worldAnchored || !g_pdbHasRvas ||
        g_pdb.rvaInterfaceMgr == 0 || g_pdb.rvaPlayer == 0)
        return;
    int mode = 0;
    uint32_t cell = 0;
    float pos[3] = {};
    bool hasPos = false;
    if (!SampleModeCell((uintptr_t)GetModuleHandleA(nullptr), &mode, &cell, pos, &hasPos))
        return;
    LONG64 f = g_frame;
    bool changed = cell != 0 && g_lpPrevCell != 0 && cell != g_lpPrevCell;
    // H-108: same-cell load = position jump between two menu-mode frames of one run, same cell.
    bool jumped = false;
    if (mode != 1 && g_lpPrevMode != 1 && g_lpInRun && !changed && cell != 0 && cell == g_lpPrevCell &&
        hasPos && g_lpHavePrevPos) {
        float dx = pos[0] - g_lpPrevPos[0], dy = pos[1] - g_lpPrevPos[1], dz = pos[2] - g_lpPrevPos[2];
        jumped = (dx * dx + dy * dy + dz * dz) >= kSameCellLoadJump * kSameCellLoadJump;
    }
    if (mode != 1) {
        if (!g_lpInRun) {
            g_lpInRun = true;
            g_lpSawChange = changed || (f - g_lpMode1ChangeFrame) <= 3;
            if (g_lpSawChange)
                g_lpChangeFrame = f;
        } else if (changed) {
            g_lpSawChange = true;
            g_lpChangeFrame = f;
        } else if (jumped && !g_lpSawChange && !g_lpSkipRun && g_lpPauseStartFrame < 0) {
            // Only a load when Retail had one here: the next unused mark is a jump mark nearby.
            LONG64 rel = ScriptRelFrame();
            int c = g_loadMarkCursor;
            while (c < g_numLoadMarks && g_loadMarks[c] < rel - kLoadMarkWindow)
                ++c;
            bool jumpMark = c < g_numLoadMarks && g_loadMarkJump[c] && g_loadMarks[c] <= rel + kLoadMarkWindow;
            ShimLog("load_pause: same-cell jump f=%lld rel=%lld cell=0x%08X mode=%d jump_mark=%d",
                    (long long)f, (long long)rel, (unsigned)cell, mode, (int)jumpMark);
            if (jumpMark) {
                g_lpSawChange = true;
                g_lpChangeFrame = f;
                ++g_lpJumpLoads;
            }
        }
    } else {
        if (changed)
            g_lpMode1ChangeFrame = f;
        g_lpInRun = false;
        g_lpSawChange = false;
        g_lpSkipRun = false;
    }
    if (cell != 0)
        g_lpPrevCell = cell;
    g_lpPrevMode = mode;
    g_lpHavePrevPos = hasPos;
    if (hasPos) {
        g_lpPrevPos[0] = pos[0];
        g_lpPrevPos[1] = pos[1];
        g_lpPrevPos[2] = pos[2];
    }

    bool paused = g_lpInRun && g_lpSawChange && !g_lpSkipRun && (f - g_lpChangeFrame) < g_loadPauseCap;
    if (paused && g_lpPauseStartFrame < 0) {
        LONG64 rel = ScriptRelFrame();
        while (g_loadMarkCursor < g_numLoadMarks && g_loadMarks[g_loadMarkCursor] < rel - kLoadMarkWindow)
            ++g_loadMarkCursor;   // marks this run never reached a load near
        if (g_loadMarkCursor < g_numLoadMarks && g_loadMarks[g_loadMarkCursor] <= rel + kLoadMarkWindow) {
            LONG64 mark = g_loadMarks[g_loadMarkCursor++];
            // Hold the clock at `mark` instead of `rel` for the rest of this load.
            InterlockedExchangeAdd64(&g_pausedFrames, rel - mark);
            ++g_loadMarkSnaps;
            g_lpPauseStartFrame = f;
            ShimLog("load_pause: start f=%lld rel=%lld mark=%lld cell=0x%08X mode=%d",
                    (long long)f, (long long)rel, (long long)mark, (unsigned)cell, mode);
        } else {
            // Retail had no load here (the generator's Retail mapping kept these frames 1:1), so
            // pausing would put every later input behind that mapping. Run like an unpaused shim.
            g_lpSkipRun = true;
            ++g_lpSkippedLoads;
            paused = false;
            ShimLog("load_pause: skip f=%lld rel=%lld (no Retail load_mark within %lld) cell=0x%08X mode=%d",
                    (long long)f, (long long)rel, (long long)kLoadMarkWindow, (unsigned)cell, mode);
        }
    }
    if (paused) {
        InterlockedIncrement64(&g_pausedFrames);
    } else if (g_lpPauseStartFrame >= 0) {
        // H-98: hold the clock on this first gameplay frame as well. A load mark is a Retail
        // state.log row, and a row shows the input of the frame before it (H-74), so this run
        // sees its load one frame before the mark (rel == mark-1 on every snapped load measured)
        // and the snap puts the held clock one frame ahead. In Retail's mapping
        // (build_shim_frame_lookup) the inputs of the first two gameplay frames after the load
        // both map to the mark; without this extra frame each load took one gameplay frame off
        // the next stretch (inputs, shots, harness commands), and the gaps added up. Events at
        // the mark still fire during the load.
        InterlockedIncrement64(&g_pausedFrames);
        ++g_lpPauseSpans;
        ShimLog("load_pause: end f=%lld len=%lld total_paused=%lld mode=%d capped=%d end_hold=1",
                (long long)f, (long long)(f - g_lpPauseStartFrame), (long long)g_pausedFrames, mode,
                (int)(g_lpInRun && g_lpSawChange));
        g_lpPauseStartFrame = -1;
    }
}

// ---- Vulkan Present hook ----
// H-43: time spent inside the real present vs the whole frame, logged every 1000 presents,
// plus time blocked in vkWaitForFences / vkAcquireNextImageKHR (any thread) over the same window.
typedef int32_t (__stdcall *PFN_vkWaitForFences)(void* device, uint32_t count, const void* pFences, uint32_t waitAll, uint64_t timeout);
typedef int32_t (__stdcall *PFN_vkAcquireNextImageKHR)(void* device, uint64_t swapchain, uint64_t timeout, uint64_t sem, uint64_t fence, uint32_t* pIndex);
static PFN_vkWaitForFences       g_realVkWaitForFences = nullptr;
static PFN_vkAcquireNextImageKHR g_realVkAcquireNextImageKHR = nullptr;
static volatile LONG64 g_fenceWaitSum = 0, g_acquireWaitSum = 0;

static int32_t __stdcall HkVkWaitForFences(void* device, uint32_t count, const void* pFences, uint32_t waitAll, uint64_t timeout) {
    LARGE_INTEGER a, b;
    QueryPerformanceCounter(&a);
    int32_t r = g_realVkWaitForFences(device, count, pFences, waitAll, timeout);
    QueryPerformanceCounter(&b);
    InterlockedAdd64(&g_fenceWaitSum, b.QuadPart - a.QuadPart);
    return r;
}

static int32_t __stdcall HkVkAcquireNextImageKHR(void* device, uint64_t swapchain, uint64_t timeout, uint64_t sem, uint64_t fence, uint32_t* pIndex) {
    LARGE_INTEGER a, b;
    QueryPerformanceCounter(&a);
    int32_t r = g_realVkAcquireNextImageKHR(device, swapchain, timeout, sem, fence, pIndex);
    QueryPerformanceCounter(&b);
    InterlockedAdd64(&g_acquireWaitSum, b.QuadPart - a.QuadPart);
    return r;
}

static LONG64 g_presentQpcFreq = 0, g_presentLastEnd = 0, g_presentInSum = 0, g_presentInMax = 0, g_presentPeriodSum = 0;
static int    g_presentWindowCount = 0;

// ---- Opt-in Vulkan swapchain present-frame capture (VIBQA_VK_SHOT_FRAMES / VIBQA_VK_SHOT_DIR) ----
namespace livevid { static void Release(); }   // live_video.inl
namespace vkcap {
struct VkExtent2D { uint32_t width; uint32_t height; };
struct VkOffset3D { int32_t x; int32_t y; int32_t z; };
struct VkExtent3D { uint32_t width; uint32_t height; uint32_t depth; };
struct VkDeviceQueueCreateInfo {
    uint32_t sType;
    const void* pNext;
    uint32_t flags;
    uint32_t queueFamilyIndex;
    uint32_t queueCount;
    const float* pQueuePriorities;
};
struct VkDeviceCreateInfo {
    uint32_t sType;
    const void* pNext;
    uint32_t flags;
    uint32_t queueCreateInfoCount;
    const VkDeviceQueueCreateInfo* pQueueCreateInfos;
};
struct VkSwapchainCreateInfoKHR {
    uint32_t sType;
    const void* pNext;
    uint32_t flags;
    uint64_t surface;
    uint32_t minImageCount;
    uint32_t imageFormat;
    uint32_t imageColorSpace;
    VkExtent2D imageExtent;
    uint32_t imageArrayLayers;
    uint32_t imageUsage;
    uint32_t imageSharingMode;
    uint32_t queueFamilyIndexCount;
    const uint32_t* pQueueFamilyIndices;
    uint32_t preTransform;
    uint32_t compositeAlpha;
    uint32_t presentMode;
    uint32_t clipped;
    uint64_t oldSwapchain;
};
struct VkPresentInfoKHR {
    uint32_t sType;
    const void* pNext;
    uint32_t waitSemaphoreCount;
    const uint64_t* pWaitSemaphores;
    uint32_t swapchainCount;
    const uint64_t* pSwapchains;
    const uint32_t* pImageIndices;
    int32_t* pResults;
};
struct VkCommandPoolCreateInfo {
    uint32_t sType;
    const void* pNext;
    uint32_t flags;
    uint32_t queueFamilyIndex;
};
struct VkCommandBufferAllocateInfo {
    uint32_t sType;
    const void* pNext;
    uint64_t commandPool;
    uint32_t level;
    uint32_t commandBufferCount;
};
struct VkCommandBufferBeginInfo {
    uint32_t sType;
    const void* pNext;
    uint32_t flags;
    const void* pInheritanceInfo;
};
struct VkBufferCreateInfo {
    uint32_t sType;
    const void* pNext;
    uint32_t flags;
    uint64_t size;
    uint32_t usage;
    uint32_t sharingMode;
    uint32_t queueFamilyIndexCount;
    const uint32_t* pQueueFamilyIndices;
};
struct VkMemoryRequirements {
    uint64_t size;
    uint64_t alignment;
    uint32_t memoryTypeBits;
};
struct VkMemoryType { uint32_t propertyFlags; uint32_t heapIndex; };
struct VkMemoryHeap { uint64_t size; uint32_t flags; };
struct VkPhysicalDeviceMemoryProperties {
    uint32_t memoryTypeCount;
    VkMemoryType memoryTypes[32];
    uint32_t memoryHeapCount;
    VkMemoryHeap memoryHeaps[16];
};
struct VkMemoryAllocateInfo {
    uint32_t sType;
    const void* pNext;
    uint64_t allocationSize;
    uint32_t memoryTypeIndex;
};
struct VkImageSubresourceRange {
    uint32_t aspectMask;
    uint32_t baseMipLevel;
    uint32_t levelCount;
    uint32_t baseArrayLayer;
    uint32_t layerCount;
};
struct VkImageMemoryBarrier {
    uint32_t sType;
    const void* pNext;
    uint32_t srcAccessMask;
    uint32_t dstAccessMask;
    uint32_t oldLayout;
    uint32_t newLayout;
    uint32_t srcQueueFamilyIndex;
    uint32_t dstQueueFamilyIndex;
    uint64_t image;
    VkImageSubresourceRange subresourceRange;
};
struct VkImageSubresourceLayers {
    uint32_t aspectMask;
    uint32_t mipLevel;
    uint32_t baseArrayLayer;
    uint32_t layerCount;
};
struct VkBufferImageCopy {
    uint64_t bufferOffset;
    uint32_t bufferRowLength;
    uint32_t bufferImageHeight;
    VkImageSubresourceLayers imageSubresource;
    VkOffset3D imageOffset;
    VkExtent3D imageExtent;
};
struct VkSubmitInfo {
    uint32_t sType;
    const void* pNext;
    uint32_t waitSemaphoreCount;
    const uint64_t* pWaitSemaphores;
    const uint32_t* pWaitDstStageMask;
    uint32_t commandBufferCount;
    void* const* pCommandBuffers;
    uint32_t signalSemaphoreCount;
    const uint64_t* pSignalSemaphores;
};

typedef int32_t (__stdcall *PFN_vkCreateDevice)(void* physDev, const VkDeviceCreateInfo* pCI, const void* pAlloc, void** pDev);
typedef int32_t (__stdcall *PFN_vkCreateSwapchainKHR)(void* dev, const VkSwapchainCreateInfoKHR* pCI, const void* pAlloc, uint64_t* pSc);
typedef void    (__stdcall *PFN_vkDestroySwapchainKHR)(void* dev, uint64_t sc, const void* pAlloc);
typedef int32_t (__stdcall *PFN_vkGetSwapchainImagesKHR)(void* dev, uint64_t sc, uint32_t* pCount, uint64_t* pImages);
typedef int32_t (__stdcall *PFN_vkQueueWaitIdle)(void* queue);
typedef int32_t (__stdcall *PFN_vkCreateCommandPool)(void* dev, const VkCommandPoolCreateInfo* pCI, const void* pAlloc, uint64_t* pPool);
typedef void    (__stdcall *PFN_vkDestroyCommandPool)(void* dev, uint64_t pool, const void* pAlloc);
typedef int32_t (__stdcall *PFN_vkAllocateCommandBuffers)(void* dev, const VkCommandBufferAllocateInfo* pAI, void** pCmds);
typedef void    (__stdcall *PFN_vkFreeCommandBuffers)(void* dev, uint64_t pool, uint32_t count, void* const* pCmds);
typedef int32_t (__stdcall *PFN_vkBeginCommandBuffer)(void* cmd, const VkCommandBufferBeginInfo* pBI);
typedef int32_t (__stdcall *PFN_vkEndCommandBuffer)(void* cmd);
typedef void    (__stdcall *PFN_vkCmdPipelineBarrier)(void* cmd, uint32_t srcStage, uint32_t dstStage, uint32_t depFlags,
                                                      uint32_t memCnt, const void* pMem, uint32_t bufCnt, const void* pBuf,
                                                      uint32_t imgCnt, const VkImageMemoryBarrier* pImg);
typedef void    (__stdcall *PFN_vkCmdCopyImageToBuffer)(void* cmd, uint64_t srcImage, uint32_t srcLayout, uint64_t dstBuf,
                                                        uint32_t regionCount, const VkBufferImageCopy* pRegions);
typedef int32_t (__stdcall *PFN_vkQueueSubmit)(void* queue, uint32_t submitCount, const VkSubmitInfo* pSubmits, uint64_t fence);
typedef int32_t (__stdcall *PFN_vkCreateBuffer)(void* dev, const VkBufferCreateInfo* pCI, const void* pAlloc, uint64_t* pBuf);
typedef void    (__stdcall *PFN_vkDestroyBuffer)(void* dev, uint64_t buf, const void* pAlloc);
typedef void    (__stdcall *PFN_vkGetBufferMemoryRequirements)(void* dev, uint64_t buf, VkMemoryRequirements* pReq);
typedef void    (__stdcall *PFN_vkGetPhysicalDeviceMemoryProperties)(void* physDev, VkPhysicalDeviceMemoryProperties* pProps);
typedef int32_t (__stdcall *PFN_vkAllocateMemory)(void* dev, const VkMemoryAllocateInfo* pAI, const void* pAlloc, uint64_t* pMem);
typedef void    (__stdcall *PFN_vkFreeMemory)(void* dev, uint64_t mem, const void* pAlloc);
typedef int32_t (__stdcall *PFN_vkBindBufferMemory)(void* dev, uint64_t buf, uint64_t mem, uint64_t offset);
typedef int32_t (__stdcall *PFN_vkMapMemory)(void* dev, uint64_t mem, uint64_t offset, uint64_t size, uint32_t flags, void** ppData);
typedef void    (__stdcall *PFN_vkUnmapMemory)(void* dev, uint64_t mem);

static constexpr int kMaxShots = 1024;
static LONG64   g_shots[kMaxShots];
static int      g_shotCount = 0;
// AI play turn gate (VIBQA_TURN_DIR): install the swapchain hooks and capture one armed present to a path.
static bool     g_turnHooks = false;
static bool     g_turnShotArmed = false;
static char     g_turnShotPath[MAX_PATH] = {};
static int      g_turnShotOk = -1;   // -1 none yet, 0 failed, 1 written
static volatile LONG64 g_presentSeq = 0;
static char     g_shotDir[MAX_PATH] = {};

static void*    g_instance = nullptr;
static void*    g_physDev = nullptr;
static void*    g_device = nullptr;
static uint32_t g_queueFamily = 0;
static uint64_t g_swapchain = 0;
static uint32_t g_swapW = 0, g_swapH = 0, g_swapFmt = 0;
static uint64_t g_swapImages[16] = {};
static uint32_t g_swapImageCount = 0;

static PFN_vkCreateDevice          g_realCreateDevice = nullptr;
static PFN_vkCreateSwapchainKHR    g_realCreateSwapchain = nullptr;
static PFN_vkDestroySwapchainKHR   g_realDestroySwapchain = nullptr;
static PFN_vkGetSwapchainImagesKHR g_realGetSwapchainImages = nullptr;

static void InitFromEnv() {
    char buf[4096] = {};
    DWORD n = GetEnvironmentVariableA("VIBQA_VK_SHOT_FRAMES", buf, sizeof(buf));
    if (n == 0 || n >= sizeof(buf))
        return;
    GetEnvironmentVariableA("VIBQA_VK_SHOT_DIR", g_shotDir, sizeof(g_shotDir));
    if (!g_shotDir[0])
        lstrcpynA(g_shotDir, ".", sizeof(g_shotDir));
    const char* p = buf;
    while (*p && g_shotCount < kMaxShots) {
        while (*p == ' ' || *p == ',' || *p == '\t') ++p;
        if (!*p) break;
        char* end = nullptr;
        LONG64 v = _strtoi64(p, &end, 10);
        if (end == p) break;
        if (*end == '-') {
            char* end2 = nullptr;
            LONG64 v2 = _strtoi64(end + 1, &end2, 10);
            if (end2 != end + 1 && v > 0 && v2 >= v) {
                for (LONG64 k = v; k <= v2 && g_shotCount < kMaxShots; ++k)
                    g_shots[g_shotCount++] = k;
            }
            p = end2 ? end2 : end + 1;
        } else {
            if (v > 0) g_shots[g_shotCount++] = v;
            p = end;
        }
    }
    if (g_shotCount > 0)
        ShimLog("vkcap: armed %d present-frame shots -> '%s'", g_shotCount, g_shotDir);
}

static bool WantFrame(LONG64 presentNum) {
    for (int i = 0; i < g_shotCount; ++i)
        if (g_shots[i] == presentNum) return true;
    return false;
}

static bool WriteBmp24(const char* path, const uint8_t* src, uint32_t w, uint32_t h, bool isRgba) {
    uint32_t rowStride = (w * 3 + 3u) & ~3u;
    uint32_t imgSize = rowStride * h;
    uint32_t fileSize = 54 + imgSize;
    uint8_t hdr[54] = {};
    hdr[0] = 'B'; hdr[1] = 'M';
    memcpy(hdr + 2, &fileSize, 4);
    uint32_t offBits = 54;
    memcpy(hdr + 10, &offBits, 4);
    uint32_t biSize = 40;
    memcpy(hdr + 14, &biSize, 4);
    int32_t biW = (int32_t)w;
    int32_t biH = -(int32_t)h; // top-down DIB
    memcpy(hdr + 18, &biW, 4);
    memcpy(hdr + 22, &biH, 4);
    uint16_t planes = 1, bpp = 24;
    memcpy(hdr + 26, &planes, 2);
    memcpy(hdr + 28, &bpp, 2);
    memcpy(hdr + 34, &imgSize, 4);

    HANDLE hf = CreateFileA(path, GENERIC_WRITE, 0, nullptr, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (hf == INVALID_HANDLE_VALUE) return false;
    DWORD written = 0;
    WriteFile(hf, hdr, sizeof(hdr), &written, nullptr);
    uint8_t* row = (uint8_t*)malloc(rowStride);
    if (row) {
        memset(row, 0, rowStride);
        for (uint32_t y = 0; y < h; ++y) {
            const uint8_t* s = src + (size_t)y * w * 4;
            for (uint32_t x = 0; x < w; ++x) {
                if (isRgba) {
                    row[x * 3 + 0] = s[x * 4 + 2];
                    row[x * 3 + 1] = s[x * 4 + 1];
                    row[x * 3 + 2] = s[x * 4 + 0];
                } else {
                    row[x * 3 + 0] = s[x * 4 + 0];
                    row[x * 3 + 1] = s[x * 4 + 1];
                    row[x * 3 + 2] = s[x * 4 + 2];
                }
            }
            WriteFile(hf, row, rowStride, &written, nullptr);
        }
        free(row);
    }
    CloseHandle(hf);
    return true;
}

// pathOverride: write there instead of <VIBQA_VK_SHOT_DIR>\vk_shot_<presentNum>.bmp (turn gate capture).
// Returns true when the BMP was written.
static bool CaptureBeforePresent(void* queue, const VkPresentInfoKHR* pi, LONG64 presentNum,
                                 const char* pathOverride = nullptr) {
    bool wrote = false;
    if (!g_device || !g_physDev || !g_instance || !pi || pi->swapchainCount == 0 || !pi->pSwapchains || !pi->pImageIndices)
        return false;
    if (pi->pSwapchains[0] != g_swapchain || g_swapW == 0 || g_swapH == 0)
        return false;
    uint32_t idx = pi->pImageIndices[0];
    if (idx >= g_swapImageCount || !g_swapImages[idx])
        return false;

    auto getDev = [&](const char* name) { return g_realVkGetDeviceProcAddr(g_device, name); };
    auto getInst = [&](const char* name) { return g_realVkGetInstanceProcAddr(g_instance, name); };
    auto pQueueWaitIdle = (PFN_vkQueueWaitIdle)getDev("vkQueueWaitIdle");
    auto pCreatePool    = (PFN_vkCreateCommandPool)getDev("vkCreateCommandPool");
    auto pDestroyPool   = (PFN_vkDestroyCommandPool)getDev("vkDestroyCommandPool");
    auto pAllocCmd      = (PFN_vkAllocateCommandBuffers)getDev("vkAllocateCommandBuffers");
    auto pFreeCmd       = (PFN_vkFreeCommandBuffers)getDev("vkFreeCommandBuffers");
    auto pBeginCmd      = (PFN_vkBeginCommandBuffer)getDev("vkBeginCommandBuffer");
    auto pEndCmd        = (PFN_vkEndCommandBuffer)getDev("vkEndCommandBuffer");
    auto pBarrier       = (PFN_vkCmdPipelineBarrier)getDev("vkCmdPipelineBarrier");
    auto pCopyImgToBuf  = (PFN_vkCmdCopyImageToBuffer)getDev("vkCmdCopyImageToBuffer");
    auto pQueueSubmit   = (PFN_vkQueueSubmit)getDev("vkQueueSubmit");
    auto pCreateBuf     = (PFN_vkCreateBuffer)getDev("vkCreateBuffer");
    auto pDestroyBuf    = (PFN_vkDestroyBuffer)getDev("vkDestroyBuffer");
    auto pGetBufReq     = (PFN_vkGetBufferMemoryRequirements)getDev("vkGetBufferMemoryRequirements");
    auto pGetMemProps   = (PFN_vkGetPhysicalDeviceMemoryProperties)getInst("vkGetPhysicalDeviceMemoryProperties");
    auto pAllocMem      = (PFN_vkAllocateMemory)getDev("vkAllocateMemory");
    auto pFreeMem       = (PFN_vkFreeMemory)getDev("vkFreeMemory");
    auto pBindBufMem    = (PFN_vkBindBufferMemory)getDev("vkBindBufferMemory");
    auto pMapMem        = (PFN_vkMapMemory)getDev("vkMapMemory");
    auto pUnmapMem      = (PFN_vkUnmapMemory)getDev("vkUnmapMemory");
    if (!pQueueWaitIdle || !pCreatePool || !pAllocCmd || !pBeginCmd || !pEndCmd || !pBarrier ||
        !pCopyImgToBuf || !pQueueSubmit || !pCreateBuf || !pGetBufReq || !pGetMemProps ||
        !pAllocMem || !pBindBufMem || !pMapMem || !pUnmapMem) {
        ShimLog("vkcap: missing Vulkan device function pointers");
        return false;
    }

    pQueueWaitIdle(queue);

    uint64_t byteSize = (uint64_t)g_swapW * (uint64_t)g_swapH * 4ULL;
    VkBufferCreateInfo bci = {};
    bci.sType = 12; // VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO
    bci.size = byteSize;
    bci.usage = 0x00000002u; // VK_BUFFER_USAGE_TRANSFER_DST_BIT
    uint64_t buf = 0;
    if (pCreateBuf(g_device, &bci, nullptr, &buf) != 0) return false;

    VkMemoryRequirements req = {};
    pGetBufReq(g_device, buf, &req);
    VkPhysicalDeviceMemoryProperties mp = {};
    pGetMemProps(g_physDev, &mp);
    uint32_t memIdx = ~0u;
    const uint32_t wantFlags = 0x00000006u; // HOST_VISIBLE | HOST_COHERENT
    for (uint32_t i = 0; i < mp.memoryTypeCount; ++i) {
        if ((req.memoryTypeBits & (1u << i)) && ((mp.memoryTypes[i].propertyFlags & wantFlags) == wantFlags)) {
            memIdx = i;
            break;
        }
    }
    uint64_t mem = 0;
    if (memIdx == ~0u) { pDestroyBuf(g_device, buf, nullptr); return false; }
    VkMemoryAllocateInfo mai = {};
    mai.sType = 5; // VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO
    mai.allocationSize = req.size;
    mai.memoryTypeIndex = memIdx;
    if (pAllocMem(g_device, &mai, nullptr, &mem) != 0) { pDestroyBuf(g_device, buf, nullptr); return false; }
    pBindBufMem(g_device, buf, mem, 0);

    VkCommandPoolCreateInfo cpci = {};
    cpci.sType = 39; // VK_STRUCTURE_TYPE_COMMAND_POOL_CREATE_INFO
    cpci.queueFamilyIndex = g_queueFamily;
    uint64_t pool = 0;
    void* cmd = nullptr;
    if (pCreatePool(g_device, &cpci, nullptr, &pool) == 0) {
        VkCommandBufferAllocateInfo cbai = {};
        cbai.sType = 40; // VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO
        cbai.commandPool = pool;
        cbai.level = 0;
        cbai.commandBufferCount = 1;
        if (pAllocCmd(g_device, &cbai, &cmd) == 0 && cmd) {
            VkCommandBufferBeginInfo cbbi = {};
            cbbi.sType = 42; // VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO
            cbbi.flags = 1;  // ONE_TIME_SUBMIT
            pBeginCmd(cmd, &cbbi);

            VkImageMemoryBarrier b1 = {};
            b1.sType = 45; // VK_STRUCTURE_TYPE_IMAGE_MEMORY_BARRIER
            b1.srcAccessMask = 0x00008000u; // MEMORY_READ
            b1.dstAccessMask = 0x00000800u; // TRANSFER_READ
            b1.oldLayout = 1000001002u;     // PRESENT_SRC_KHR
            b1.newLayout = 6u;              // TRANSFER_SRC_OPTIMAL
            b1.srcQueueFamilyIndex = ~0u;
            b1.dstQueueFamilyIndex = ~0u;
            b1.image = g_swapImages[idx];
            b1.subresourceRange = {1u, 0u, 1u, 0u, 1u};
            pBarrier(cmd, 0x00010000u, 0x00001000u, 0, 0, nullptr, 0, nullptr, 1, &b1);

            VkBufferImageCopy region = {};
            region.imageSubresource = {1u, 0u, 0u, 1u};
            region.imageExtent = {g_swapW, g_swapH, 1u};
            pCopyImgToBuf(cmd, g_swapImages[idx], 6u, buf, 1, &region);

            VkImageMemoryBarrier b2 = b1;
            b2.srcAccessMask = 0x00000800u;
            b2.dstAccessMask = 0x00008000u;
            b2.oldLayout = 6u;
            b2.newLayout = 1000001002u;
            pBarrier(cmd, 0x00001000u, 0x00010000u, 0, 0, nullptr, 0, nullptr, 1, &b2);

            pEndCmd(cmd);

            VkSubmitInfo si = {};
            si.sType = 4; // VK_STRUCTURE_TYPE_SUBMIT_INFO
            si.commandBufferCount = 1;
            si.pCommandBuffers = &cmd;
            if (pQueueSubmit(queue, 1, &si, 0) == 0) {
                pQueueWaitIdle(queue);
                void* mapped = nullptr;
                if (pMapMem(g_device, mem, 0, byteSize, 0, &mapped) == 0 && mapped) {
                    bool isRgba = (g_swapFmt == 37 || g_swapFmt == 43); // R8G8B8A8_UNORM / SRGB
                    char outPath[MAX_PATH] = {};
                    if (pathOverride)
                        lstrcpynA(outPath, pathOverride, sizeof(outPath));
                    else
                        snprintf(outPath, sizeof(outPath), "%s\\vk_shot_%lld.bmp", g_shotDir, (long long)presentNum);
                    bool ok = WriteBmp24(outPath, (const uint8_t*)mapped, g_swapW, g_swapH, isRgba);
                    wrote = ok;
                    ShimLog("vkcap: present=%lld img=%u %ux%u fmt=%u -> '%s' (%s)",
                            (long long)presentNum, idx, g_swapW, g_swapH, g_swapFmt, outPath, ok ? "ok" : "FAIL");
                    pUnmapMem(g_device, mem);
                }
            }
            pFreeCmd(g_device, pool, 1, &cmd);
        }
        pDestroyPool(g_device, pool, nullptr);
    }
    pFreeMem(g_device, mem, nullptr);
    pDestroyBuf(g_device, buf, nullptr);
    return wrote;
}

static int32_t __stdcall HkCreateDevice(void* physDev, const VkDeviceCreateInfo* pCI, const void* pAlloc, void** pDev) {
    int32_t r = g_realCreateDevice(physDev, pCI, pAlloc, pDev);
    if (r == 0 && pDev && *pDev) {
        g_physDev = physDev;
        g_device = *pDev;
        if (pCI && pCI->queueCreateInfoCount > 0 && pCI->pQueueCreateInfos)
            g_queueFamily = pCI->pQueueCreateInfos[0].queueFamilyIndex;
        ShimLog("vkcap: captured device=%p phys=%p qfam=%u", g_device, g_physDev, g_queueFamily);
    }
    return r;
}

static int32_t __stdcall HkCreateSwapchainKHR(void* dev, const VkSwapchainCreateInfoKHR* pCI, const void* pAlloc, uint64_t* pSc) {
    VkSwapchainCreateInfoKHR ciCopy;
    const VkSwapchainCreateInfoKHR* useCI = pCI;
    if ((g_shotCount > 0 || g_turnHooks) && pCI) {
        ciCopy = *pCI;
        ciCopy.imageUsage |= 0x00000001u; // VK_IMAGE_USAGE_TRANSFER_SRC_BIT
        useCI = &ciCopy;
    }
    int32_t r = g_realCreateSwapchain(dev, useCI, pAlloc, pSc);
    if (r == 0 && pSc && *pSc && pCI) {
        g_swapchain = *pSc;
        g_swapW = pCI->imageExtent.width;
        g_swapH = pCI->imageExtent.height;
        g_swapFmt = pCI->imageFormat;
        g_swapImageCount = 0;
        ShimLog("vkcap: swapchain=%llu %ux%u fmt=%u usage=0x%x",
                (unsigned long long)g_swapchain, g_swapW, g_swapH, g_swapFmt, useCI->imageUsage);
    }
    return r;
}

static void __stdcall HkDestroySwapchainKHR(void* dev, uint64_t sc, const void* pAlloc) {
    livevid::Release();
    if (sc == g_swapchain) {
        g_swapchain = 0;
        g_swapImageCount = 0;
    }
    g_realDestroySwapchain(dev, sc, pAlloc);
}

static int32_t __stdcall HkGetSwapchainImagesKHR(void* dev, uint64_t sc, uint32_t* pCount, uint64_t* pImages) {
    int32_t r = g_realGetSwapchainImages(dev, sc, pCount, pImages);
    if (r == 0 && sc == g_swapchain && pCount && pImages) {
        uint32_t n = *pCount < 16u ? *pCount : 16u;
        for (uint32_t i = 0; i < n; ++i) g_swapImages[i] = pImages[i];
        g_swapImageCount = n;
        ShimLog("vkcap: recorded %u swapchain images", n);
    }
    return r;
}
} // namespace vkcap

#include "live_video.inl"

// ---- H-170: drain the game's worker threads once per frame (VIBQA_DRAIN=1; off by default) ----
// Workers (start routines: VIBQA_PDB_RVAS keys "thread_proc_*", or VIBQA_DRAIN_PROCS, a hex RVA list) run
// free, but at the first HarnessTick QPC read of each frame the main thread waits (real time) until every
// started worker is idle: blocked in a hooked wait whose handles are not signaled (semaphore / event state
// read with NtQuery*, without consuming), or in Sleep / a condition variable, or entering a critical section
// the main thread owns. So a task queued in frame N always completes before frame N+1 reads its results,
// however long frames take in real time. VIBQA_DRAIN_TIMEOUT_MS caps each wait (default 200 ms).
struct DrainWorker {
    volatile DWORD tid;
    volatile LONG alive;
    volatile LONG inWait;
    volatile LONG64 gen;
    HANDLE waitH[4];
    volatile LONG nWaitH;
    volatile LONG waitAll;
    LPCRITICAL_SECTION volatile waitCs;   // blocked entering this CS (idle only while the main thread owns it)
    PCONDITION_VARIABLE volatile waitCv;  // sleeping on this condition variable
    volatile LONG64 wokenUs;              // when `woken` was set
    volatile LONG woken;                  // a handle / CV it waits on was signaled: runnable, not idle
    LPTHREAD_START_ROUTINE fn;
    LPVOID prm;
    int proc;
};
static DrainWorker g_dw[16];
static volatile LONG g_ndw = 0;
static uint64_t g_drainRvas[8];
static int g_nDrainRvas = 0;
static __declspec(thread) DrainWorker* t_dw = nullptr;
static LONG64 g_drainUsSum = 0, g_drainUsMax = 0, g_drainTimeouts = 0, g_drainPresents = 0, g_drainSpins = 0;
static DWORD g_drainTimeoutMs = 200;
typedef LONG (NTAPI *PFN_NtQueryObjState)(HANDLE, int, PVOID, ULONG, PULONG);
static PFN_NtQueryObjState g_ntQuerySemaphore = nullptr, g_ntQueryEvent = nullptr;

static int DrainHandleSignaled(HANDLE h) {   // 1 signaled, 0 not, -1 unknown type
    ULONG rl = 0;
    struct { LONG cur, max; } si;
    if (g_ntQuerySemaphore && g_ntQuerySemaphore(h, 0, &si, sizeof(si), &rl) >= 0)
        return si.cur > 0 ? 1 : 0;
    struct { int type; LONG state; } ei;
    if (g_ntQueryEvent && g_ntQueryEvent(h, 0, &ei, sizeof(ei), &rl) >= 0)
        return ei.state != 0 ? 1 : 0;
    return -1;
}

static void DrainEnter(DrainWorker* w, DWORD n, const HANDLE* hs, BOOL all) {
    LONG k = (n <= 4 && hs) ? (LONG)n : 0;
    for (LONG i = 0; i < k; ++i)
        w->waitH[i] = hs[i];
    w->nWaitH = k;
    w->waitAll = all ? 1 : 0;
    InterlockedIncrement64(&w->gen);
    InterlockedExchange(&w->inWait, 1);
}

static void DrainLeave(DrainWorker* w) {
    InterlockedExchange(&w->inWait, 0);
    InterlockedExchange(&w->woken, 0);
    InterlockedIncrement64(&w->gen);
}

// The calling thread's worker record: set by DrainTramp, or found by thread id for a worker adopted at
// install (started before this delay-loaded shim). Other threads cache a miss.
static __declspec(thread) int t_dwMiss = 0;
static DrainWorker* DrainSelf() {
    DrainWorker* w = t_dw;
    if (w || t_dwMiss || !g_drain)
        return w;
    DWORD tid = GetCurrentThreadId();
    LONG n = g_ndw;
    for (LONG i = 0; i < n; ++i)
        if (g_dw[i].tid == tid && g_dw[i].fn == nullptr) {
            t_dw = &g_dw[i];
            return t_dw;
        }
    t_dwMiss = 1;
    return nullptr;
}

static LONG64 DrainNowUs() {
    LARGE_INTEGER n;
    QueryPerformanceCounter(&n);
    return n.QuadPart / (g_realQpf / 1000000LL);
}

static void DrainMarkWoken(DrainWorker* w) {
    w->wokenUs = DrainNowUs();
    InterlockedExchange(&w->woken, 1);
}

static const LONG64 kDrainWokenUs = 10000;

static bool DrainWorkerIdle(DrainWorker* w) {
    if (!w->alive)
        return true;
    if (!w->inWait)
        return false;
    // Woken but not yet scheduled: busy. That takes no 10 ms, though: a worker still waiting after that was
    // marked by a signal it had already taken, and has gone back to sleep. It held up 172 of the holds of
    // shara_kv_set1 for the full 200 ms.
    if (w->woken && DrainNowUs() - w->wokenUs < kDrainWokenUs)
        return false;
    LPCRITICAL_SECTION cs = w->waitCs;
    if (cs)
        return (DWORD)(uintptr_t)cs->OwningThread == g_mainTid;
    LONG k = w->nWaitH;
    if (k == 0)
        return true;
    int signaled = 0;
    for (LONG i = 0; i < k; ++i)
        if (DrainHandleSignaled(w->waitH[i]) == 1)
            ++signaled;
    return w->waitAll ? signaled < k : signaled == 0;
}

static bool DrainAllIdle(LONG64* gens) {
    LONG n = g_ndw;
    for (LONG i = 0; i < n; ++i) {
        if (!DrainWorkerIdle(&g_dw[i]))
            return false;
        if (gens)
            gens[i] = g_dw[i].gen;
    }
    return true;
}

static void DrainWorkers() {
    if (!g_drain || GetCurrentThreadId() != g_mainTid || g_ndw == 0)
        return;
    LARGE_INTEGER t0, t;
    QueryPerformanceCounter(&t0);
    LONG64 gens[16], gens2[16];
    bool timedOut = false;
    for (;;) {
        if (DrainAllIdle(gens)) {
            // Stable for ~50 us with no worker entering or leaving a wait.
            LARGE_INTEGER s;
            QueryPerformanceCounter(&s);
            do { YieldProcessor(); QueryPerformanceCounter(&t); } while ((t.QuadPart - s.QuadPart) * 1000000LL / g_realQpf < 50);
            if (DrainAllIdle(gens2) && memcmp(gens, gens2, sizeof(LONG64) * g_ndw) == 0)
                break;
        }
        ++g_drainSpins;
        QueryPerformanceCounter(&t);
        if ((t.QuadPart - t0.QuadPart) * 1000LL / g_realQpf >= (LONGLONG)g_drainTimeoutMs) {
            timedOut = true;
            break;
        }
        SwitchToThread();
    }
    QueryPerformanceCounter(&t);
    LONG64 us = (t.QuadPart - t0.QuadPart) * 1000000LL / g_realQpf;
    g_drainUsSum += us;
    if (us > g_drainUsMax) g_drainUsMax = us;
    if (timedOut) {
        ++g_drainTimeouts;
        char st[160] = {};
        for (LONG i = 0; i < g_ndw && i < 8; ++i) {
            char one[24];
            _snprintf_s(one, sizeof(one), _TRUNCATE, " w%ld:%ld/%ld/%ld", (long)i, (long)g_dw[i].alive,
                        (long)g_dw[i].inWait, (long)g_dw[i].nWaitH);
            strncat_s(st, sizeof(st), one, _TRUNCATE);
        }
        ShimLog("drain: timeout f=%lld after %lld us (alive/inWait/nh)%s", (long long)g_frame, (long long)us, st);
        // Where is each busy worker? Unwind its stack (x64 unwind data) and log module+offset per frame.
        for (LONG i = 0; i < g_ndw; ++i) {
            DrainWorker* w = &g_dw[i];
            if (!w->alive || DrainWorkerIdle(w) || g_drainTimeouts > 40)
                continue;
            HANDLE th = OpenThread(THREAD_SUSPEND_RESUME | THREAD_GET_CONTEXT | THREAD_QUERY_INFORMATION, FALSE, w->tid);
            if (!th)
                continue;
            if (SuspendThread(th) != (DWORD)-1) {
                CONTEXT ctx = {};
                ctx.ContextFlags = CONTEXT_FULL;
                char line[1024] = {};
                if (GetThreadContext(th, &ctx)) {
                    for (int d = 0; d < 16 && ctx.Rip; ++d) {
                        HMODULE mod = nullptr;
                        char name[MAX_PATH] = "?";
                        if (GetModuleHandleExA(GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS | GET_MODULE_HANDLE_EX_FLAG_UNCHANGED_REFCOUNT,
                                               (LPCSTR)ctx.Rip, &mod) && mod) {
                            GetModuleFileNameA(mod, name, sizeof(name));
                        }
                        const char* bn = strrchr(name, '\\');
                        bn = bn ? bn + 1 : name;
                        char one[96];
                        _snprintf_s(one, sizeof(one), _TRUNCATE, " %s+0x%llX", bn,
                                    (unsigned long long)(ctx.Rip - (DWORD64)(uintptr_t)mod));
                        strncat_s(line, sizeof(line), one, _TRUNCATE);
                        DWORD64 imageBase = 0;
                        PRUNTIME_FUNCTION fe = RtlLookupFunctionEntry(ctx.Rip, &imageBase, nullptr);
                        if (!fe) {
                            ctx.Rip = *(DWORD64*)ctx.Rsp;
                            ctx.Rsp += 8;
                        } else {
                            PVOID hd = nullptr;
                            DWORD64 ef = 0;
                            RtlVirtualUnwind(0, imageBase, ctx.Rip, fe, &ctx, &hd, &ef, nullptr);
                        }
                    }
                }
                ResumeThread(th);
                ShimLog("drain: busy w%ld tid=%lu stack:%s", (long)i, (unsigned long)w->tid, line);
            }
            CloseHandle(th);
        }
    }
    if (++g_drainPresents % 1000 == 0) {
        ShimLog("drain: f=%lld presents=%lld avg_us=%.1f max_us=%lld timeouts=%lld spins=%lld workers=%ld",
                (long long)g_frame, (long long)g_drainPresents, (double)g_drainUsSum / 1000.0,
                (long long)g_drainUsMax, (long long)g_drainTimeouts, (long long)g_drainSpins, (long)g_ndw);
        g_drainUsSum = 0;
        g_drainUsMax = 0;
    }
}

// ---- AI play turn gate (VIBQA_TURN_DIR; docs/AI_PLAY_POC_SPEC.md section 5) ----
// Runs only when g_turn is set. TurnGate() is called once per frame from HkQPC at the first HarnessTick
// clock read, right after the H-170 drain, so every worker is idle and the main thread holds no RHI lock.
// HarnessTick runs before Controls::Poll, so the events a turn appends at ScriptRelFrame() + offset are
// delivered by the normal AdvanceInputScript path in the same frame (offset 0) and the frames after.
// Cycle: SETTLE (neutral frames while a menu fade or transition runs, <= 300) -> CAPTURE (this frame's
// present is written to frame_<seq>.bmp) -> HOLD (the next gate: write obs_<seq>.json, wait for
// act_<seq>.txt) -> RUN (budget of gate passes, stop conditions) -> SETTLE ... The held frame is not
// run until an action arrives; the observation and the captured image describe the same frame.
// With `hold 0` (real time) the turn's end writes the observation and the game runs on: FLOW, until the next act.
enum TurnState { TS_SETTLE = 0, TS_CAPTURE = 1, TS_HOLD = 2, TS_RUN = 3, TS_EXIT = 4, TS_FLOW = 5 };
static char     g_turnDir[MAX_PATH] = {};
static HANDLE   g_turnVitalsFile = INVALID_HANDLE_VALUE;
static HANDLE   g_turnOwner = nullptr;
static DWORD    g_turnOwnerPid = 0;
static DWORD    g_turnHoldTimeoutMs = 900000;
static int      g_turnState = TS_SETTLE;
static LONG64   g_turnSeq = 0;            // sequence number of the next observation / action
static int      g_turnBudget = 0;
static int      g_turnFramesRun = 0;
static int      g_turnSettle = 0;
static bool     g_turnSettleTimeout = false;
static bool     g_turnStopOnTarget = false;
static int      g_turnStartMode = 1;
static int      g_turnStartMenu = 0;
static LONG64   g_turnLastTick = -1;
static LONG64   g_introSkipSeq = -1;
static uint32_t g_turnStartCell = 0;
static uint32_t g_turnStartTarget = 0;
static char     g_turnStopReason[48] = "start";
static char     g_turnError[48] = {};
static char     g_turnErrorDetail[240] = {};
static bool     g_turnPresentOffMain = false;
static const int kTurnSettleCap = 300;
static const int kTurnMaxFrames = 600;

struct TurnImPod {
    bool hasIm;
    int mode;
    int fade;
    int top;
    bool targetPtrValid;   // pActivateRef is null or a valid user pointer whose reads succeeded
    bool hasTarget;
    uint32_t ref;
    bool hasBase;
    uint32_t base;
    int formType;
};

struct TurnSample {
    PdbSamplePod s;
    bool podOk;
    TurnImPod im;
    bool imOk;
    bool valid;
};

static bool SampleTurnImPod(uintptr_t exeBase, TurnImPod* o) {
    memset(o, 0, sizeof(*o));
    __try {
        uintptr_t im = *(volatile uintptr_t*)(exeBase + (uintptr_t)g_pdb.rvaInterfaceMgr);
        if (!IsValidUserPtr(im))
            return true;   // hasIm stays false: an invalid sample
        o->hasIm = true;
        o->mode = (int)*(volatile uint8_t*)(im + g_pdb.offImMode);
        o->fade = (int)*(volatile uint8_t*)(im + g_pdb.offImFade);
        int32_t st[10];
        for (int i = 0; i < 10; ++i)
            st[i] = *(volatile int32_t*)(im + g_pdb.offImEnterStack + 4u * (uint32_t)i);
        int a = 0;   // InterfaceManager::GetEnterStackTop
        while (a < 10 && st[a])
            ++a;
        o->top = (a >= 10) ? st[9] : (a == 0 ? 0 : st[a - 1]);
        uintptr_t ref = *(volatile uintptr_t*)(im + g_pdb.offImActivateRef);
        if (ref == 0) {
            o->targetPtrValid = true;
            return true;
        }
        if (!IsValidUserPtr(ref))
            return true;
        o->ref = *(volatile uint32_t*)(ref + g_pdb.offFormId);
        o->hasTarget = true;
        o->targetPtrValid = true;
        uintptr_t base = *(volatile uintptr_t*)(ref + g_pdb.offRefBase);
        if (IsValidUserPtr(base)) {
            o->base = *(volatile uint32_t*)(base + g_pdb.offFormId);
            o->formType = (int)*(volatile uint8_t*)(base + g_pdb.offFormType);
            o->hasBase = true;
        }
        return true;
    } __except (EXCEPTION_EXECUTE_HANDLER) {
        return false;
    }
}

static void SampleTurn(TurnSample* t) {
    memset(t, 0, sizeof(*t));
    uintptr_t exeBase = (uintptr_t)GetModuleHandleA(nullptr);
    t->podOk = SamplePdbStatePod(exeBase, &g_pdb, &t->s);
    t->imOk = SampleTurnImPod(exeBase, &t->im);
    t->valid = t->podOk && t->imOk && t->s.hasPlayer && t->s.hasCell && t->im.hasIm && t->im.targetPtrValid;
}

// The activate target the model may act on: only meaningful in game mode (stale in menus).
static uint32_t TurnTargetId(const TurnSample& t) {
    return (t.im.hasIm && t.im.mode == 1 && t.im.hasTarget) ? t.im.ref : 0u;
}

static void TurnPath(char* out, size_t n, const char* name) {
    _snprintf_s(out, n, _TRUNCATE, "%s\\%s", g_turnDir, name);
}

// Write through a temp file and rename, so the reader never sees a partial file.
static bool TurnWriteFile(const char* name, const char* data, size_t len, bool flush = true) {
    char fin[MAX_PATH], tmp[MAX_PATH];
    TurnPath(fin, sizeof(fin), name);
    _snprintf_s(tmp, sizeof(tmp), _TRUNCATE, "%s.tmp", fin);
    HANDLE h = CreateFileA(tmp, GENERIC_WRITE, 0, nullptr, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE)
        return false;
    DWORD wr = 0;
    BOOL ok = WriteFile(h, data, (DWORD)len, &wr, nullptr) && wr == (DWORD)len;
    CloseHandle(h);
    if (!ok || !MoveFileExA(tmp, fin, MOVEFILE_REPLACE_EXISTING | (flush ? MOVEFILE_WRITE_THROUGH : 0))) {
        DeleteFileA(tmp);
        return false;
    }
    return true;
}

static bool TurnFileExists(const char* name) {
    char p[MAX_PATH];
    TurnPath(p, sizeof(p), name);
    return GetFileAttributesA(p) != INVALID_FILE_ATTRIBUTES;
}

// AI-352: script-button mask (bit 0 left, bit 1 right) the current turn asked to keep held past its end
// (`keep_buttons <mask>` header), so a raised shield does not drop for a frame between two steps.
static int g_turnKeepBtns = 0;

// Real time. What the act file asks for at the turn's end, and what is still down from the turn before.
static bool   g_turnHoldNext = true;      // `hold 0`: run on
static bool   g_turnShotNext = true;      // `shot 0`: no picture
static bool   g_turnNoBmp = false;        // `VIBQA_TURN_NO_BMP=1` / `no_bmp 1`: skip disk frame_*.bmp (use livevid SHM)
static LONG64 g_turnPaceNext = 1;         // `pace N`: how fast the game clock runs until the next act
static int    g_turnCarryNext[8] = {};    // `carry <dik>...`: movement keys that stay down for the next turn
static int    g_turnCarryNextN = 0;
static int    g_turnCarry[8] = {};
static int    g_turnCarryN = 0;
static int    g_turnGap = 0;              // frames run since the last observation, before this turn began
static LONG64 g_flowObsUsSum = 0, g_flowObsUsMax = 0, g_flowObsN = 0, g_flowGapSum = 0;
static int    g_flowGraceFrames = 6;    // frames a carried key stays down without a new act: 0.1 s default
static int    g_turnGraceActive = 6;    // active grace for current TS_FLOW window (optional per-turn `grace N`)
static int    g_turnGraceNext = -1;     // -1 means use g_flowGraceFrames
static int    g_turnCarriedFwdFrames = 0; // frames run in TS_FLOW with carried forward key (0x11) still down
static int    g_flowInlineWaitMs = 6;   // inline wait inside TurnReport for zero-gap act turnaround (0..12 ms)
static ULONGLONG g_turnFlowT0 = 0;      // tick count when current TS_FLOW / inline wait began
static HANDLE g_turnObsEvent = nullptr; // Local\vibqa_turn_<pid>_obs (auto-reset)
static HANDLE g_turnActEvent = nullptr; // Local\vibqa_turn_<pid>_act (auto-reset)
static LONG64 g_flowZeroGapN = 0;       // turns started inline with gap==0

static bool TurnCarriesDik(int dik) {
    uint16_t sc = g_dikToScancode[dik & 0xFF];
    if (!sc || !g_keyState[sc])
        return false;
    for (int i = 0; i < g_turnCarryN; ++i)
        if ((g_turnCarry[i] & 0xFF) == (dik & 0xFF))
            return true;
    return false;
}

// Key-up / button-up for everything still down and no pending mouse motion; returns how many released.
// `keepSdlMask` (SDL button bits) are left down.
static bool TurnCarried(int sc) {
    for (int i = 0; i < g_turnCarryN; ++i)
        if (g_dikToScancode[g_turnCarry[i] & 0xFF] == sc)
            return true;
    return false;
}

static int TurnReleaseAll(Uint32 keepSdlMask = 0) {
    Uint32 ts = (Uint32)VirtualTickForFrame(g_frame);
    int n = 0;
    for (int sc = 0; sc < SDL_NUM_SCANCODES_VAL; ++sc) {
        if (!g_keyState[sc] || TurnCarried(sc))
            continue;
        g_keyState[sc] = 0;
        SDL_Event_Abi sev;
        memset(&sev, 0, sizeof(sev));
        sev.key.type = SDL_KEYUP_EVENT;
        sev.key.timestamp = ts;
        sev.key.windowID = 1;
        sev.key.keysym.scancode = sc;
        PushSynthEvent(sev);
        ShimLog("TURN f=%lld release kbd sc=%d", (long long)g_frame, sc);
        ++n;
    }
    for (Uint8 b = 1; b <= 5; ++b) {
        Uint32 bit = 1u << (b - 1);
        if (!(g_mouseBtnMask & bit) || (keepSdlMask & bit))
            continue;
        g_mouseBtnMask &= ~bit;
        SDL_Event_Abi sev;
        memset(&sev, 0, sizeof(sev));
        sev.button.type = SDL_MOUSEBUTTONUP_EVENT;
        sev.button.timestamp = ts;
        sev.button.windowID = 1;
        sev.button.button = b;
        sev.button.clicks = 1;
        PushSynthEvent(sev);
        ShimLog("TURN f=%lld release btn sdl=%u", (long long)g_frame, (unsigned)b);
        ++n;
    }
    g_mouseDx = 0;
    g_mouseDy = 0;
    return n;
}

// Real time: the walking keys carried between two turns go up. Only they do: a raised shield (`keep_buttons`)
// stays up. It once went down here unseen, and she stood on guard without it (shara_kv_rt1).
static void TurnDropCarry() {
    if (!g_turnCarryN)
        return;
    g_turnCarryN = 0;
    TurnReleaseAll(0x1F);
}

static void TurnExit(const char* reason) {
    if (g_turnState == TS_EXIT)
        return;
    g_turnState = TS_EXIT;
    vkcap::g_turnShotArmed = false;
    g_numEvents = g_evCursor;   // drop every unfired event
    int released = TurnReleaseAll();
    ShimLog("TURN exit reason=%s f=%lld seq=%lld released=%d", reason, (long long)g_frame,
            (long long)g_turnSeq, released);
    char buf[256];
    int n = _snprintf_s(buf, sizeof(buf), _TRUNCATE,
                        "{\"v\":1,\"reason\":\"%s\",\"seq\":%lld,\"frame\":%lld,\"released\":%d}\n",
                        reason, (long long)g_turnSeq, (long long)g_frame, released);
    if (n > 0)
        TurnWriteFile("shim_exit.json", buf, (size_t)n);
    if (!g_exitSent && g_realSdlPushEvent) {
        g_exitSent = true;
        SDL_Event_Abi qe;
        memset(&qe, 0, sizeof(qe));
        qe.type = SDL_QUIT_EVENT;
        g_realSdlPushEvent(&qe);
        ShimLog("TURN exit: pushed SDL_QUIT");
    }
}

static void TurnSetError(const char* reason, const char* detail) {
    if (g_turnError[0])
        return;
    strncpy_s(g_turnError, sizeof(g_turnError), reason, _TRUNCATE);
    strncpy_s(g_turnErrorDetail, sizeof(g_turnErrorDetail), detail ? detail : "", _TRUNCATE);
    ShimLog("TURN gate_error reason=%s detail=%s", g_turnError, g_turnErrorDetail);
    char buf[512];
    int n = _snprintf_s(buf, sizeof(buf), _TRUNCATE, "{\"v\":1,\"error\":\"%s\",\"detail\":\"%s\"}\n",
                        g_turnError, g_turnErrorDetail);
    if (n > 0)
        TurnWriteFile("gate_error.json", buf, (size_t)n);
}

// One game for many sessions (AI-880). A file `park` in the mailbox, whose text is a folder, ends the session but
// not the game: the game stands still, the session's files are closed, and `parked.json` appears in that folder.
// Another session then writes `adopt.txt` there (`dir`, `owner`, `log`, `vitals`, `watch`, `end`) and goes on
// from turn 0 in a mailbox of its own. Nobody owns the game meanwhile, so it quits by itself after a while.
static const ULONGLONG kParkTimeoutMs = 20ull * 60ull * 1000ull;
static bool g_turnVitalsFresh = true;     // a new vitals file starts with the values of now
static void TurnParseWatch(const char* raw);

static void TurnCloseSessionFiles() {
    if (g_turnVitalsFile != INVALID_HANDLE_VALUE) {
        CloseHandle(g_turnVitalsFile);
        g_turnVitalsFile = INVALID_HANDLE_VALUE;
    }
    HANDLE log = g_logFile;
    g_logFile = INVALID_HANDLE_VALUE;
    if (log != INVALID_HANDLE_VALUE)
        CloseHandle(log);
}

static bool TurnReadSmall(const char* path, char* out, size_t n) {
    HANDLE h = CreateFileA(path, GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE, nullptr,
                           OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE)
        return false;
    DWORD rd = 0;
    BOOL ok = ReadFile(h, out, (DWORD)(n - 1), &rd, nullptr);
    CloseHandle(h);
    out[ok ? rd : 0] = '\0';
    return ok && rd > 0;
}

// The new session's folders and process. False: the text is not whole yet, or its owner is gone.
static bool TurnAdopt(char* text) {
    char dir[MAX_PATH] = {}, log[MAX_PATH] = {}, vitals[MAX_PATH] = {}, watch[512] = {};
    DWORD owner = 0;
    int noBmp = -1;
    bool whole = false;
    char* next = nullptr;
    for (char* line = strtok_s(text, "\r\n", &next); line; line = strtok_s(nullptr, "\r\n", &next)) {
        if (strncmp(line, "dir ", 4) == 0)
            strncpy_s(dir, sizeof(dir), line + 4, _TRUNCATE);
        else if (strncmp(line, "log ", 4) == 0)
            strncpy_s(log, sizeof(log), line + 4, _TRUNCATE);
        else if (strncmp(line, "vitals ", 7) == 0)
            strncpy_s(vitals, sizeof(vitals), line + 7, _TRUNCATE);
        else if (strncmp(line, "watch ", 6) == 0)
            strncpy_s(watch, sizeof(watch), line + 6, _TRUNCATE);
        else if (strncmp(line, "owner ", 6) == 0)
            owner = (DWORD)strtoul(line + 6, nullptr, 10);
        else if (strncmp(line, "no_bmp ", 7) == 0)
            noBmp = atoi(line + 7) != 0 ? 1 : 0;
        else if (strcmp(line, "end") == 0)
            whole = true;
    }
    if (!whole || !dir[0] || !owner)
        return false;
    HANDLE who = OpenProcess(SYNCHRONIZE, FALSE, owner);
    if (!who)
        return false;
    if (g_turnOwner)
        CloseHandle(g_turnOwner);
    g_turnOwner = who;
    g_turnOwnerPid = owner;
    strcpy_s(g_turnDir, sizeof(g_turnDir), dir);
    if (log[0])
        g_logFile = CreateFileA(log, FILE_APPEND_DATA, FILE_SHARE_READ, nullptr, OPEN_ALWAYS,
                                FILE_ATTRIBUTE_NORMAL, nullptr);
    if (vitals[0])
        g_turnVitalsFile = CreateFileA(vitals, FILE_APPEND_DATA,
                                       FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE, nullptr,
                                       OPEN_ALWAYS, FILE_ATTRIBUTE_NORMAL, nullptr);
    g_turnVitalsFresh = true;
    TurnParseWatch(watch);
    g_turnSeq = 0;
    g_turnFramesRun = g_turnSettle = g_turnGap = 0;
    g_turnSettleTimeout = false;
    if (noBmp >= 0)
        g_turnNoBmp = noBmp != 0;
    g_turnHoldNext = true;
    g_turnShotNext = !g_turnNoBmp;
    g_turnKeepBtns = g_turnCarryN = g_turnCarryNextN = 0;
    g_turnGraceNext = -1;
    g_turnGraceActive = g_flowGraceFrames;
    g_turnCarriedFwdFrames = 0;
    strcpy_s(g_turnStopReason, sizeof(g_turnStopReason), "start");
    g_turnState = TS_SETTLE;
    return true;
}

// True: the session of this gate pass is over. The next pass belongs to another one, or the game quits.
static bool TurnParked() {
    if (!TurnFileExists("park"))
        return false;
    char path[MAX_PATH], place[MAX_PATH] = {};
    TurnPath(path, sizeof(path), "park");
    if (!TurnReadSmall(path, place, sizeof(place)))
        return false;
    place[strcspn(place, "\r\n")] = '\0';
    vkcap::g_turnShotArmed = false;
    g_numEvents = g_evCursor;
    g_turnCarryN = 0;
    TurnReleaseAll();
    FlowSetPace(1);
    LARGE_INTEGER held, go;
    g_realQPC(&held);
    ShimLog("TURN parked f=%lld seq=%lld place='%s'", (long long)g_frame, (long long)g_turnSeq, place);
    char last[MAX_PATH];   // where the end of this game is told if nobody comes
    strcpy_s(last, sizeof(last), g_turnDir);
    TurnCloseSessionFiles();
    strcpy_s(g_turnDir, sizeof(g_turnDir), place);
    char adopt[MAX_PATH], note[128];
    TurnPath(adopt, sizeof(adopt), "adopt.txt");
    int n = _snprintf_s(note, sizeof(note), _TRUNCATE, "{\"v\":1,\"pid\":%lu,\"frame\":%lld}\n",
                        (unsigned long)GetCurrentProcessId(), (long long)g_frame);
    TurnWriteFile("parked.json", note, (size_t)n);
    ULONGLONG t0 = GetTickCount64(), pumped = t0;
    static char text[4096];
    for (;;) {
        ULONGLONG now = GetTickCount64();
        if (TurnFileExists("stop") || now - t0 > kParkTimeoutMs) {
            TurnExit(TurnFileExists("stop") ? "stop_file" : "park_timeout");
            return true;
        }
        if (TurnReadSmall(adopt, text, sizeof(text)) && TurnAdopt(text)) {
            DeleteFileA(adopt);
            char gone[MAX_PATH];
            _snprintf_s(gone, sizeof(gone), _TRUNCATE, "%s\\parked.json", place);
            DeleteFileA(gone);
            break;
        }
        if (now - pumped >= 50 && g_realSdlPumpEvents) {
            g_realSdlPumpEvents();
            pumped = now;
        }
        Sleep(5);
    }
    g_realQPC(&go);
    if (g_flowClock)
        g_flowSkew += go.QuadPart - held.QuadPart;   // a hold is no time
    ShimLog("TURN adopted f=%lld dir='%s' owner_pid=%lu parked_ms=%llu before='%s'", (long long)g_frame, g_turnDir,
            (unsigned long)g_turnOwnerPid, (unsigned long long)(GetTickCount64() - t0), last);
    return true;
}

// Exit conditions checked at every gate pass and every 2 ms of a hold; returns the reason or nullptr.
static const char* TurnExitCheck() {
    if (TurnFileExists("stop"))
        return "stop_file";
    if (g_turnOwner && WaitForSingleObject(g_turnOwner, 0) == WAIT_OBJECT_0)
        return "owner_died";
    return nullptr;
}

// A pack with 260 things and its list take 60 KB. The live stream passes on at most kObsCap of it.
static char g_turnObsBuf[524288];
static int  g_turnObsLen = 0;
static void TurnObsAdd(const char* fmt, ...) {
    if (g_turnObsLen < 0 || (size_t)g_turnObsLen >= sizeof(g_turnObsBuf) - 8)
        return;
    va_list ap;
    va_start(ap, fmt);
    int m = _vsnprintf_s(g_turnObsBuf + g_turnObsLen, sizeof(g_turnObsBuf) - (size_t)g_turnObsLen, _TRUNCATE, fmt, ap);
    va_end(ap);
    if (m > 0)
        g_turnObsLen += m;
}

// ---- senses v2: `nearby` and compass markers (spec section 14.2) ----
// Read at the hold only, with every worker drained, inside an SEH guard. Lists every reference of the
// player's cell (interior) or of the loaded exterior grid whose base form is not a static, sorted by xy
// distance; the session decides what the model sees. Deleted (0x20) and disabled (0x800) refs are skipped.
static bool ObsExtOn() {
    static int s_ext = -1;
    if (s_ext < 0) {
        char ev[8] = {};
        s_ext = (GetEnvironmentVariableA("VIBQA_OBS_EXT", ev, sizeof(ev)) > 0 && ev[0] == '1') ? 1 : 0;
    }
    return s_ext == 1;
}

static bool ObsGroundTruthOn() {
    return g_turnVision || ObsExtOn();
}

struct NearbyFurnEnt {
    uint32_t ref, base;
    float pos[3];
    float d2;
};
static const int kNearbyFurnCap = 64;
static const int kNearbyFurnOut = 16;
static const float kNearbyFurnRadius = 1500.0f;
static NearbyFurnEnt g_nearbyFurn[kNearbyFurnCap];
static int g_nearbyFurnN = 0;

struct NearbyEnt {
    uint32_t ref, base, refType;
    int ft;
    float pos[3];
    float d2;
    int life;      // Actor::eLifeState, -1 for non-actors
    int hostile;   // in pPlayerCombatList: 1/0, -1 for non-actors or unknown
    uintptr_t actor;   // the Actor (ACHR / ACRE), 0 otherwise: health is read for the listed ones only
    uintptr_t any;     // TESObjectREFR* of every entry, for the drawn shape's bound (AI-370)
    uintptr_t refPtr;  // TESObjectREFR* for doors (ft == 24) when VIBQA_OBS_EXT=1 reads GetOpenState
    int destroyed;     // TESForm::SetDestroyed (form flag 0x2000): cannot be activated, e.g. a desecrated altar
};
static const int kNearbyCap = 1024;
static const int kNearbyOut = 64;
static const float kNearbyRadius = 4000.0f;
static NearbyEnt g_nearby[kNearbyCap];
static int g_nearbyN = 0;
static int g_nearbyCells = 0;
static uintptr_t g_combat[64];
static int g_combatN = 0;

static bool NearbyWanted(int ft) {
    // ACTI..CREA except LIGH, STAT, GRAS, TREE, FURN; plus KEYM, ALCH, SGST, SLGM (TESFormDef.h ENUM_FORM_ID).
    return (ft >= 18 && ft <= 36 && ft != 26 && ft != 28 && ft != 29 && ft != 30 && ft != 32) || ft == 38 ||
           ft == 39 || ft == 40 || ft == 42;
}

static void NearbyAddCell(uintptr_t cell, const float* ppos) {
    if (!IsValidUserPtr(cell))
        return;
    ++g_nearbyCells;
    uintptr_t node = cell + g_pdb.offCellRefs;
    for (int guard = 0; node && guard < 100000; ++guard) {
        uintptr_t ref = *(volatile uintptr_t*)(node);
        uintptr_t next = *(volatile uintptr_t*)(node + sizeof(uintptr_t));
        if (!ref)
            break;
        node = IsValidUserPtr(next) ? next : 0;
        if (!IsValidUserPtr(ref))
            continue;
        uint32_t flags = *(volatile uint32_t*)(ref + g_pdb.offFormFlags);
        if (flags & (0x20u | 0x800u))
            continue;
        uintptr_t base = *(volatile uintptr_t*)(ref + g_pdb.offRefBase);
        if (!IsValidUserPtr(base))
            continue;
        int ft = (int)*(volatile uint8_t*)(base + g_pdb.offFormType);
        if (ft == 32 && ObsGroundTruthOn()) {
            float fx = *(volatile float*)(ref + g_pdb.offPos + 0);
            float fy = *(volatile float*)(ref + g_pdb.offPos + 4);
            float fz = *(volatile float*)(ref + g_pdb.offPos + 8);
            if (IsFiniteFloat(fx) && IsFiniteFloat(fy) && IsFiniteFloat(fz)) {
                float fdx = fx - ppos[0], fdy = fy - ppos[1];
                float fd2 = fdx * fdx + fdy * fdy;
                if (fd2 <= kNearbyFurnRadius * kNearbyFurnRadius) {
                    NearbyFurnEnt fe;
                    fe.ref = *(volatile uint32_t*)(ref + g_pdb.offFormId);
                    fe.base = *(volatile uint32_t*)(base + g_pdb.offFormId);
                    fe.pos[0] = fx; fe.pos[1] = fy; fe.pos[2] = fz;
                    fe.d2 = fd2;
                    if (g_nearbyFurnN < kNearbyFurnCap) {
                        g_nearbyFurn[g_nearbyFurnN++] = fe;
                    } else {
                        int farF = 0;
                        for (int i = 1; i < g_nearbyFurnN; ++i)
                            if (g_nearbyFurn[i].d2 > g_nearbyFurn[farF].d2) farF = i;
                        if (fd2 < g_nearbyFurn[farF].d2) g_nearbyFurn[farF] = fe;
                    }
                }
            }
        }
        if (!NearbyWanted(ft))
            continue;
        float x = *(volatile float*)(ref + g_pdb.offPos + 0);
        float y = *(volatile float*)(ref + g_pdb.offPos + 4);
        float z = *(volatile float*)(ref + g_pdb.offPos + 8);
        if (!IsFiniteFloat(x) || !IsFiniteFloat(y) || !IsFiniteFloat(z))
            continue;
        float dx = x - ppos[0], dy = y - ppos[1];
        float d2 = dx * dx + dy * dy;
        if (!g_turnVision && d2 > kNearbyRadius * kNearbyRadius)
            continue;
        NearbyEnt e;
        e.ref = *(volatile uint32_t*)(ref + g_pdb.offFormId);
        e.base = *(volatile uint32_t*)(base + g_pdb.offFormId);
        e.refType = (uint32_t)*(volatile uint8_t*)(ref + g_pdb.offFormType);
        e.ft = ft;
        e.pos[0] = x; e.pos[1] = y; e.pos[2] = z;
        e.d2 = d2;
        e.life = -1;
        e.hostile = -1;
        e.actor = 0;
        e.any = ref;
        e.refPtr = (ft == 24) ? ref : 0;
        e.destroyed = (flags & 0x2000u) ? 1 : 0;
        if ((e.refType == 50 || e.refType == 51) && g_pdb.offActorLife) {   // ACHR / ACRE
            e.actor = ref;
            e.life = (int)*(volatile int32_t*)(ref + g_pdb.offActorLife);
            if (g_pdb.offPcCombatList) {
                e.hostile = 0;
                for (int i = 0; i < g_combatN; ++i)
                    if (g_combat[i] == ref) e.hostile = 1;
            }
        }
        if (g_nearbyN < kNearbyCap) {
            g_nearby[g_nearbyN++] = e;
        } else {   // full: replace the farthest
            int farI = 0;
            for (int i = 1; i < g_nearbyN; ++i)
                if (g_nearby[i].d2 > g_nearby[farI].d2) farI = i;
            if (d2 < g_nearby[farI].d2) g_nearby[farI] = e;
        }
    }
}

// The centre and radius of what is drawn for a reference (AI-370). Its own position is where it was placed, or for
// a fallen actor a point that its body can lie well away from.
static bool ReadDrawnBound(uintptr_t ref, float out[4]) {
    if (!ref || !g_pdb.offRef3d || !g_pdb.offAvBound)
        return false;
    __try {
        uintptr_t node = *(volatile uintptr_t*)(ref + g_pdb.offRef3d);
        if (!IsValidUserPtr(node))
            return false;
        for (int i = 0; i < 4; ++i) {
            out[i] = *(volatile float*)(node + g_pdb.offAvBound + 4u * (uint32_t)i);
            if (!IsFiniteFloat(out[i]))
                return false;
        }
        return out[3] > 0.0f && out[3] < 20000.0f;
    } __except (EXCEPTION_EXECUTE_HANDLER) {
        return false;
    }
}

// Returns false when the walk faulted (the obs then carries "nearby_ok":0 and no list).
static bool SampleNearby(const float* ppos) {
    g_nearbyN = 0;
    g_nearbyFurnN = 0;
    g_nearbyCells = 0;
    g_combatN = 0;
    __try {
        uintptr_t exeBase = (uintptr_t)GetModuleHandleA(nullptr);
        uintptr_t pl = *(volatile uintptr_t*)(exeBase + (uintptr_t)g_pdb.rvaPlayer);
        if (!IsValidUserPtr(pl))
            return false;
        if (g_pdb.offPcCombatList) {
            uintptr_t node = *(volatile uintptr_t*)(pl + g_pdb.offPcCombatList);
            for (int guard = 0; IsValidUserPtr(node) && guard < 4096 && g_combatN < 64; ++guard) {
                uintptr_t a = *(volatile uintptr_t*)(node);
                if (!a) break;
                g_combat[g_combatN++] = a;
                node = *(volatile uintptr_t*)(node + sizeof(uintptr_t));
            }
        }
        uintptr_t cell = *(volatile uintptr_t*)(pl + g_pdb.offCell);
        if (!IsValidUserPtr(cell))
            return false;
        uint8_t cflags = *(volatile uint8_t*)(cell + g_pdb.offCellFlags);
        if (cflags & 1u) {
            NearbyAddCell(cell, ppos);
        } else if (g_pdb.rvaTes && g_pdb.offTesGrid && g_pdb.offGridCells && g_pdb.sizeGridCell) {
            uintptr_t tes = *(volatile uintptr_t*)(exeBase + (uintptr_t)g_pdb.rvaTes);
            uintptr_t grid = IsValidUserPtr(tes) ? *(volatile uintptr_t*)(tes + g_pdb.offTesGrid) : 0;
            if (IsValidUserPtr(grid)) {
                int dim = (int)*(volatile int32_t*)(grid + g_pdb.offGridDim);
                uintptr_t cells = *(volatile uintptr_t*)(grid + g_pdb.offGridCells);
                if (dim > 0 && dim <= 15 && IsValidUserPtr(cells)) {
                    for (int i = 0; i < dim * dim; ++i)
                        NearbyAddCell(*(volatile uintptr_t*)(cells + (uintptr_t)i * g_pdb.sizeGridCell), ppos);
                }
            }
        } else {
            NearbyAddCell(cell, ppos);
        }
        return true;
    } __except (EXCEPTION_EXECUTE_HANDLER) {
        g_nearbyN = 0;
        return false;
    }
}

static void TurnObsAdd(const char* fmt, ...);

// AI-511: the actors that follow the player (PlayerCharacter::IsPlayerFollower), from his ExtraFollower list.
static int ReadFollowers(uint32_t* out, int cap) {
    static constexpr uint8_t kExtraFollower = 35; // ExtraDataList.h
    const auto& off = g_possessions;
    if (!g_pdb.rvaPlayer || !g_pdb.offFormId || off.followers == UINT32_MAX || off.extraHead == UINT32_MAX ||
        off.extraType == UINT32_MAX || off.extraNext == UINT32_MAX || off.listItem == UINT32_MAX ||
        off.listNext == UINT32_MAX)
        return 0;
    int n = 0;
    __try {
        auto at = [](uintptr_t p, uint32_t o) { return *(volatile uintptr_t*)(p + o); };
        uintptr_t pl = at((uintptr_t)GetModuleHandleA(nullptr), (uint32_t)g_pdb.rvaPlayer);
        uintptr_t extra = IsValidUserPtr(pl) ? at(pl, off.extraHead) : 0;
        for (int i = 0; IsValidUserPtr(extra) && i < 256; ++i, extra = at(extra, off.extraNext)) {
            if (*(volatile uint8_t*)(extra + off.extraType) != kExtraFollower)
                continue;
            uintptr_t node = at(extra, off.followers);
            for (int k = 0; IsValidUserPtr(node) && k < 64 && n < cap; ++k, node = at(node, off.listNext)) {
                uintptr_t actor = at(node, off.listItem);
                if (IsValidUserPtr(actor))
                    out[n++] = *(volatile uint32_t*)(actor + g_pdb.offFormId);
            }
            break;
        }
    } __except (EXCEPTION_EXECUTE_HANDLER) {
        n = 0;
    }
    return n;
}

// AI-512: PlayerCharacter::GetControlsDisabled, set by DisablePlayerControls while a scene plays.
static bool ReadControlsOff() {
    if (!g_pdb.rvaPlayer || g_possessions.controlsOff == UINT32_MAX)
        return false;
    __try {
        uintptr_t pl = *(volatile uintptr_t*)((uintptr_t)GetModuleHandleA(nullptr) + g_pdb.rvaPlayer);
        return IsValidUserPtr(pl) && *(volatile uint8_t*)(pl + g_possessions.controlsOff) == 1;
    } __except (EXCEPTION_EXECUTE_HANDLER) {
        return false;
    }
}

static void TurnAddNearby(const TurnSample& t) {
    if (!g_pdb.offCellRefs || !g_pdb.offFormFlags || !t.s.hasPlayer)
        return;
    bool ok = SampleNearby(t.s.pos);
    TurnObsAdd(",\"nearby_ok\":%d,\"nearby_cells\":%d", ok ? 1 : 0, g_nearbyCells);
    if (!ok)
        return;
    // Partial selection sort: nearest kNearbyOut.
    // Keep the ordinary observation compact. A map query can use the wider live
    // sample without putting every loaded reference into the model prompt.
    int limit = g_turnVision ? 256 : kNearbyOut;
    int n = g_nearbyN < limit ? g_nearbyN : limit;
    for (int i = 0; i < n; ++i) {
        int m = i;
        for (int j = i + 1; j < g_nearbyN; ++j)
            if (g_nearby[j].d2 < g_nearby[m].d2) m = j;
        if (m != i) { NearbyEnt tmp = g_nearby[i]; g_nearby[i] = g_nearby[m]; g_nearby[m] = tmp; }
    }
    TurnObsAdd(",\"nearby_total\":%d,\"nearby\":[", g_nearbyN);
    uint32_t followers[16];
    int nFollowers = ReadFollowers(followers, 16);
    for (int i = 0; i < n; ++i) {
        const NearbyEnt& e = g_nearby[i];
        TurnObsAdd("%s{\"ref\":\"0x%08X\",\"base\":\"0x%08X\",\"ft\":%d,\"pos\":[%.2f,%.2f,%.2f]", i ? "," : "",
                   (unsigned)e.ref, (unsigned)e.base, e.ft, (double)e.pos[0], (double)e.pos[1], (double)e.pos[2]);
        static int g_obsExt = -1;
        if (g_obsExt < 0) {
            char ev[8] = {};
            g_obsExt = (GetEnvironmentVariableA("VIBQA_OBS_EXT", ev, sizeof(ev)) > 0 && ev[0] == '1') ? 1 : 0;
        }
        float drawn[4];
        if (g_obsExt && (e.actor || e.d2 < 600.0f * 600.0f) && ReadDrawnBound(e.any, drawn))
            TurnObsAdd(",\"mid\":[%.1f,%.1f,%.1f],\"rad\":%.1f", (double)drawn[0], (double)drawn[1],
                       (double)drawn[2], (double)drawn[3]);
        if (e.life >= 0)
            TurnObsAdd(",\"life\":%d,\"dead\":%d", e.life, (e.life == 1 || e.life == 2) ? 1 : 0);
        if (e.hostile >= 0)
            TurnObsAdd(",\"hostile\":%d", e.hostile);
        if (e.destroyed)
            TurnObsAdd(",\"destroyed\":1");
        for (int k = 0; e.actor && k < nFollowers; ++k)
            if (followers[k] == e.ref) {
                TurnObsAdd(",\"follows\":1");
                break;
            }
        if (e.actor && g_pdb.rvaAvCond && g_pdb.rvaBaseAvCond) {
            // Health (actor value 8) through the script condition functions, which dispatch the virtual
            // Actor/Creature getters themselves. Main thread, at the hold.
            typedef bool (*PFN_AvCond)(void*, void*, void*, double*);
            double cur = -1.0, base = -1.0;
            __try {
                uintptr_t exeBase = (uintptr_t)GetModuleHandleA(nullptr);
                ((PFN_AvCond)(exeBase + (uintptr_t)g_pdb.rvaAvCond))((void*)e.actor, (void*)(uintptr_t)8, nullptr,
                                                                      &cur);
                ((PFN_AvCond)(exeBase + (uintptr_t)g_pdb.rvaBaseAvCond))((void*)e.actor, (void*)(uintptr_t)8,
                                                                          nullptr, &base);
            } __except (EXCEPTION_EXECUTE_HANDLER) {
                cur = base = -1.0;
            }
            if (cur > -1.0 && base > 0.0)
                TurnObsAdd(",\"hp\":%.1f,\"hp_base\":%.1f", cur, base);
        }
        // Optional assist-tier combat sensors for experimental Situation Model (VIBQA_OBS_EXT=1).
        // Completely off for Classic runs so baseline observation JSON stays byte-identical.
        if (g_obsExt && e.actor && e.hostile == 1 && e.life == 0 && g_pdb.rvaAvCond) {
            typedef bool (*PFN_AvCond)(void*, void*, void*, double*);
            double mp = -1.0, fat = -1.0;
            __try {
                uintptr_t exeBase = (uintptr_t)GetModuleHandleA(nullptr);
                ((PFN_AvCond)(exeBase + (uintptr_t)g_pdb.rvaAvCond))((void*)e.actor, (void*)(uintptr_t)9, nullptr,
                                                                      &mp);
                ((PFN_AvCond)(exeBase + (uintptr_t)g_pdb.rvaAvCond))((void*)e.actor, (void*)(uintptr_t)10, nullptr,
                                                                      &fat);
            } __except (EXCEPTION_EXECUTE_HANDLER) {
                mp = fat = -1.0;
            }
            if (mp > -1.0)
                TurnObsAdd(",\"mp\":%.1f", mp);
            if (fat > -1.0)
                TurnObsAdd(",\"fatigue\":%.1f", fat);
        }
        if (g_obsExt && e.ft == 24 && e.refPtr && g_pdb.rvaOpenStateCond) {
            // Engine GetOpenState for doors: 0=none, 1=open, 2=opening, 3=closed, 4=closing.
            typedef bool (*PFN_OpenState)(void*, void*, void*, double*);
            double os = -1.0;
            __try {
                uintptr_t exeBase = (uintptr_t)GetModuleHandleA(nullptr);
                ((PFN_OpenState)(exeBase + (uintptr_t)g_pdb.rvaOpenStateCond))(
                    (void*)e.refPtr, nullptr, nullptr, &os);
            } __except (EXCEPTION_EXECUTE_HANDLER) {
                os = -1.0;
            }
            int osi = (int)os;
            if (osi >= 0 && osi <= 4)
                TurnObsAdd(",\"open_state\":%d", osi);
        }
        if (ObsGroundTruthOn() && (e.ft == 24 || e.ft == 23) && e.any &&
            g_possessions.extraHead != UINT32_MAX && g_possessions.extraType != UINT32_MAX &&
            g_possessions.extraNext != UINT32_MAX) {
            int locked = -1, lockLevel = -1;
            uint32_t keyId = 0, linkId = 0;
            bool hasDestPos = false;
            bool lockReadOk = false;
            bool sawBadLockPtr = false;
            float destPos[3] = {};
            __try {
                uintptr_t exeBase = (uintptr_t)GetModuleHandleA(nullptr);
                uintptr_t ex = *(volatile uintptr_t*)(e.any + g_possessions.extraHead);
                int guard = 0;
                for (; IsValidUserPtr(ex) && guard < 64; ++guard) {
                    uint8_t et = *(volatile uint8_t*)(ex + g_possessions.extraType);
                    if (et == 49 && g_gt.exLock != UINT32_MAX &&
                        g_gt.lockBaseLevel != UINT32_MAX && g_gt.lockFlags != UINT32_MAX) {
                        uintptr_t lk = *(volatile uintptr_t*)(ex + g_gt.exLock);
                        if (IsValidUserPtr(lk)) {
                            uint8_t cFlags = *(volatile uint8_t*)(lk + g_gt.lockFlags);
                            locked = (cFlags & 1u) ? 1 : 0;
                            if (g_gt.lockGetLevelFn) {
                                typedef int32_t (*PFN_LockLevel)(void*);
                                lockLevel = (int)((PFN_LockLevel)(exeBase + (uintptr_t)g_gt.lockGetLevelFn))((void*)lk);
                            } else {
                                lockLevel = (int)*(volatile uint8_t*)(lk + g_gt.lockBaseLevel);
                            }
                            if (g_gt.lockKey != UINT32_MAX) {
                                uintptr_t key = *(volatile uintptr_t*)(lk + g_gt.lockKey);
                                if (IsValidUserPtr(key))
                                    keyId = *(volatile uint32_t*)(key + g_pdb.offFormId);
                            }
                        } else {
                            sawBadLockPtr = true;
                        }
                    } else if (et == 50 && e.ft == 24 && g_gt.exTeleport != UINT32_MAX &&
                               g_gt.tpLinkedDoor != UINT32_MAX) {
                        uintptr_t tp = *(volatile uintptr_t*)(ex + g_gt.exTeleport);
                        if (IsValidUserPtr(tp)) {
                            uintptr_t dst = *(volatile uintptr_t*)(tp + g_gt.tpLinkedDoor);
                            if (IsValidUserPtr(dst))
                                linkId = *(volatile uint32_t*)(dst + g_pdb.offFormId);
                            if (g_gt.tpPos != UINT32_MAX) {
                                float px = *(volatile float*)(tp + g_gt.tpPos + 0);
                                float py = *(volatile float*)(tp + g_gt.tpPos + 4);
                                float pz = *(volatile float*)(tp + g_gt.tpPos + 8);
                                if (IsFiniteFloat(px) && IsFiniteFloat(py) && IsFiniteFloat(pz)) {
                                    destPos[0] = px; destPos[1] = py; destPos[2] = pz;
                                    hasDestPos = true;
                                }
                            }
                        }
                    }
                    ex = *(volatile uintptr_t*)(ex + g_possessions.extraNext);
                }
                lockReadOk = (ex == 0) && !sawBadLockPtr &&
                             g_gt.exLock != UINT32_MAX &&
                             g_gt.lockBaseLevel != UINT32_MAX &&
                             g_gt.lockFlags != UINT32_MAX;
                if (sawBadLockPtr) {
                    locked = -1;
                    lockLevel = -1;
                    keyId = 0;
                } else if (lockReadOk && locked < 0) {
                    locked = 0;
                }
            } __except (EXCEPTION_EXECUTE_HANDLER) {
                locked = -1; lockLevel = -1; keyId = 0; linkId = 0; hasDestPos = false; lockReadOk = false;
            }
            if (locked >= 0) {
                TurnObsAdd(",\"locked\":%d", locked);
                if (lockLevel >= 0)
                    TurnObsAdd(",\"lock_level\":%d", lockLevel);
                if (keyId)
                    TurnObsAdd(",\"key\":\"0x%08X\"", (unsigned)keyId);
            }
            if (linkId) {
                TurnObsAdd(",\"link\":\"0x%08X\"", (unsigned)linkId);
                if (hasDestPos)
                    TurnObsAdd(",\"dest_pos\":[%.2f,%.2f,%.2f]",
                               (double)destPos[0], (double)destPos[1], (double)destPos[2]);
            }
        }
        if (e.actor && g_pdb.offActorProcess && g_pdb.offProcSitSleep && g_pdb.rvaVtMidHighProc &&
            g_pdb.rvaVtHighProc) {
            // AI-294: sit/sleep state, read only from a middle-high or high process (the byte is beyond the
            // end of a low process). A vampire feeds on a sleeper; nothing else said who was asleep.
            int sit = -1, weap = -1, act = -99, los = -1, strat = -1, canReach = -1, maneuver = -1;
            uint32_t after = 0;
            float yaw = 1e9f;
            __try {
                uintptr_t exeBase = (uintptr_t)GetModuleHandleA(nullptr);
                uintptr_t proc = *(volatile uintptr_t*)(e.actor + g_pdb.offActorProcess);
                if (IsValidUserPtr(proc)) {
                    uintptr_t vt = *(volatile uintptr_t*)proc;
                    if (vt == exeBase + (uintptr_t)g_pdb.rvaVtMidHighProc ||
                        vt == exeBase + (uintptr_t)g_pdb.rvaVtHighProc) {
                        sit = (int)*(volatile uint8_t*)(proc + g_pdb.offProcSitSleep);
                        if (g_obsExt && g_pdb.offProcWeaponDrawn)
                            weap = *(volatile uint8_t*)(proc + g_pdb.offProcWeaponDrawn) ? 1 : 0;
                        // AI-352: the actor's current action (attack, follow-through, block, recoil,
                        // stagger...), the wind-up a person reads before raising a shield.
                        if (g_obsExt && g_pdb.offProcAnimAction && vt == exeBase + (uintptr_t)g_pdb.rvaVtHighProc)
                            act = (int)*(volatile int16_t*)(proc + g_pdb.offProcAnimAction);
                        // AI-352: its combat package, when it runs one: does it see its target, and how does it
                        // mean to fight (1 melee weapon, 2 bow, 3 melee magic, 4 ranged magic, 7 flee).
                        if (g_obsExt && g_pdb.offProcCurPackage && g_pdb.offCcTargetLos && g_pdb.offCcStrategy &&
                            g_pdb.rvaVtCombatCtrl) {
                            uintptr_t pkg = *(volatile uintptr_t*)(proc + g_pdb.offProcCurPackage);
                            if (IsValidUserPtr(pkg) &&
                                *(volatile uintptr_t*)pkg == exeBase + (uintptr_t)g_pdb.rvaVtCombatCtrl) {
                                los = *(volatile uint8_t*)(pkg + g_pdb.offCcTargetLos) ? 1 : 0;
                                strat = *(volatile int32_t*)(pkg + g_pdb.offCcStrategy);
                                if (g_pdb.offCcCanReach)
                                    canReach = *(volatile uint8_t*)(pkg + g_pdb.offCcCanReach) ? 1 : 0;
                                if (g_pdb.offCcManeuver)
                                    maneuver = *(volatile int32_t*)(pkg + g_pdb.offCcManeuver);
                                if (g_pdb.offCcTargetList && g_pdb.offFormId) {
                                    // CombatController::GetTarget: the actor of the first entry (both at +0).
                                    uintptr_t list = *(volatile uintptr_t*)(pkg + g_pdb.offCcTargetList);
                                    uintptr_t item = IsValidUserPtr(list) ? *(volatile uintptr_t*)list : 0;
                                    uintptr_t whom = IsValidUserPtr(item) ? *(volatile uintptr_t*)item : 0;
                                    if (IsValidUserPtr(whom))
                                        after = *(volatile uint32_t*)(whom + g_pdb.offFormId);
                                }
                            }
                        }
                    }
                }
                if (g_obsExt && g_pdb.offYaw)
                    yaw = *(volatile float*)(e.actor + g_pdb.offYaw);
            } __except (EXCEPTION_EXECUTE_HANDLER) {
                sit = weap = los = strat = canReach = maneuver = -1;
                act = -99;
                after = 0;
            }
            if (sit >= 0)
                TurnObsAdd(",\"sit_sleep\":%d", sit);
            if (weap >= 0)
                TurnObsAdd(",\"weapon_drawn\":%d", weap);
            if (act >= -1 && act < 13)
                TurnObsAdd(",\"act\":%d", act);
            if (IsFiniteFloat(yaw) && yaw > -100.0f && yaw < 100.0f)
                TurnObsAdd(",\"yaw\":%.4f", (double)yaw);
            if (los >= 0)
                TurnObsAdd(",\"los\":%d", los);
            if (strat >= 0 && strat <= 13)
                TurnObsAdd(",\"strat\":%d", strat);
            if (after)
                TurnObsAdd(",\"after\":\"0x%08X\"", after);
            if (canReach >= 0)
                TurnObsAdd(",\"can_reach\":%d", canReach);
            if (maneuver >= 0 && maneuver <= 16)
                TurnObsAdd(",\"maneuver\":%d", maneuver);
        }
        TurnObsAdd("}");
    }
    TurnObsAdd("]");
    if (ObsGroundTruthOn()) {
        int nf = g_nearbyFurnN < kNearbyFurnOut ? g_nearbyFurnN : kNearbyFurnOut;
        for (int i = 0; i < nf; ++i) {
            int m = i;
            for (int j = i + 1; j < g_nearbyFurnN; ++j)
                if (g_nearbyFurn[j].d2 < g_nearbyFurn[m].d2) m = j;
            if (m != i) { NearbyFurnEnt tmp = g_nearbyFurn[i]; g_nearbyFurn[i] = g_nearbyFurn[m]; g_nearbyFurn[m] = tmp; }
        }
        TurnObsAdd(",\"nearby_furn\":[");
        for (int i = 0; i < nf; ++i) {
            const NearbyFurnEnt& fe = g_nearbyFurn[i];
            TurnObsAdd("%s{\"ref\":\"0x%08X\",\"base\":\"0x%08X\",\"pos\":[%.2f,%.2f,%.2f]}",
                       i ? "," : "", (unsigned)fe.ref, (unsigned)fe.base,
                       (double)fe.pos[0], (double)fe.pos[1], (double)fe.pos[2]);
        }
        TurnObsAdd("]");
    }
}

static void TurnAddActiveQuests(const TurnSample& t) {
    if (!ObsGroundTruthOn() || !t.s.hasPlayer || !g_gt.dataHandler ||
        g_gt.dhQuests == UINT32_MAX || g_gt.questFlags == UINT32_MAX ||
        g_gt.questStages == UINT32_MAX || g_gt.qstageIdx == UINT32_MAX ||
        g_gt.qstageDone == UINT32_MAX || !g_pdb.offFormId || !g_pdb.offQuestStage)
        return;
    struct QuestOut { uint32_t id; int stage; int completed; int nDone; uint8_t done[64]; };
    static const int kMaxQuests = 512;
    static QuestOut qbuf[kMaxQuests];
    int qn = 0;
    bool complete = true;
    __try {
        uintptr_t exeBase = (uintptr_t)GetModuleHandleA(nullptr);
        uintptr_t dh = *(volatile uintptr_t*)(exeBase + (uintptr_t)g_gt.dataHandler);
        if (!IsValidUserPtr(dh))
            return;
        uintptr_t node = dh + g_gt.dhQuests;
        for (int guard = 0; node && guard < 2048; ++guard) {
            if (!IsValidUserPtr(node)) {
                complete = false;
                break;
            }
            uintptr_t q = *(volatile uintptr_t*)(node);
            uintptr_t next = *(volatile uintptr_t*)(node + sizeof(uintptr_t));
            node = IsValidUserPtr(next) ? next : 0;
            if (!IsValidUserPtr(q))
                continue;
            uint8_t flags = *(volatile uint8_t*)(q + g_gt.questFlags);
            if (!(flags & 1u))
                continue;
            uint32_t qid = *(volatile uint32_t*)(q + g_pdb.offFormId);
            if (!qid)
                continue;
            int stage = (int)*(volatile uint8_t*)(q + g_pdb.offQuestStage);
            int completed = (flags & 2u) ? 1 : 0;
            uint8_t doneBuf[64];
            int nDone = 0;
            uintptr_t snode = q + g_gt.questStages;
            for (int sg = 0; snode && sg < 128; ++sg) {
                if (!IsValidUserPtr(snode))
                    break;
                uintptr_t st = *(volatile uintptr_t*)(snode);
                uintptr_t snext = *(volatile uintptr_t*)(snode + sizeof(uintptr_t));
                snode = IsValidUserPtr(snext) ? snext : 0;
                if (!IsValidUserPtr(st))
                    continue;
                uint8_t done = *(volatile uint8_t*)(st + g_gt.qstageDone);
                if (!done || nDone >= 64)
                    continue;
                uint8_t idx = *(volatile uint8_t*)(st + g_gt.qstageIdx);
                bool seen = false;
                for (int k = 0; k < nDone; ++k)
                    if (doneBuf[k] == idx) { seen = true; break; }
                if (!seen)
                    doneBuf[nDone++] = idx;
            }
            if (stage == 0 && nDone == 0 && !completed)
                continue;
            if (qn >= kMaxQuests) {
                complete = false;
                break;
            }
            QuestOut& out = qbuf[qn++];
            out.id = qid;
            out.stage = stage;
            out.completed = completed;
            out.nDone = nDone;
            if (nDone)
                memcpy(out.done, doneBuf, (size_t)nDone);
        }
    } __except (EXCEPTION_EXECUTE_HANDLER) {
        return;
    }
    TurnObsAdd(",\"active_quests\":[");
    for (int i = 0; i < qn; ++i) {
        if (g_turnObsLen >= (int)sizeof(g_turnObsBuf) - 4096) {
            complete = false;
            break;
        }
        const QuestOut& q = qbuf[i];
        TurnObsAdd("%s{\"id\":\"%08X\",\"stage\":%d,\"completed\":%d,\"done_stages\":[",
                   i ? "," : "", (unsigned)q.id, q.stage, q.completed);
        for (int k = 0; k < q.nDone; ++k)
            TurnObsAdd("%s%u", k ? "," : "", (unsigned)q.done[k]);
        TurnObsAdd("]}");
    }
    TurnObsAdd("],\"active_quests_complete\":%s", complete ? "true" : "false");
}

// Compass quest markers: PlayerCharacter::listQuestTargets as the HUD reads it (HUDMainMenu.cpp:724-782).
// The list is the one the HUD rebuilt for the last drawn frame; a load door stands in for a target
// behind it. Null pActiveQuest means no markers.
static void TurnAddMarkers(const TurnSample& t) {
    if (!g_pdb.offPcQuestTargets || !g_pdb.offPcActiveQuest || !g_pdb.offQtTargetRef || !g_pdb.offQtLoadDoor ||
        !t.s.hasPlayer)
        return;
    char tmp[2048];
    int len = 0;
    int count = 0;
    bool ok = true;
    __try {
        uintptr_t exeBase = (uintptr_t)GetModuleHandleA(nullptr);
        uintptr_t pl = *(volatile uintptr_t*)(exeBase + (uintptr_t)g_pdb.rvaPlayer);
        if (!IsValidUserPtr(pl)) {
            ok = false;
        } else {
            uintptr_t quest = *(volatile uintptr_t*)(pl + g_pdb.offPcActiveQuest);
            if (IsValidUserPtr(quest)) {
                uint32_t qid = *(volatile uint32_t*)(quest + g_pdb.offFormId);
                len += _snprintf_s(tmp + len, sizeof(tmp) - (size_t)len, _TRUNCATE, ",\"active_quest\":\"0x%08X\"",
                                   (unsigned)qid);
                if (g_pdb.offQuestStage)
                    len += _snprintf_s(tmp + len, sizeof(tmp) - (size_t)len, _TRUNCATE, ",\"active_quest_stage\":%u",
                                       (unsigned)*(volatile uint8_t*)(quest + g_pdb.offQuestStage));
                len += _snprintf_s(tmp + len, sizeof(tmp) - (size_t)len, _TRUNCATE, ",\"markers\":[");
                uintptr_t node = pl + g_pdb.offPcQuestTargets;
                for (int guard = 0; node && guard < 64 && len < (int)sizeof(tmp) - 200; ++guard) {
                    uintptr_t qt = *(volatile uintptr_t*)(node);
                    uintptr_t next = *(volatile uintptr_t*)(node + sizeof(uintptr_t));
                    if (!IsValidUserPtr(qt))
                        break;
                    node = IsValidUserPtr(next) ? next : 0;
                    uintptr_t door = *(volatile uintptr_t*)(qt + g_pdb.offQtLoadDoor);
                    uintptr_t tgt = *(volatile uintptr_t*)(qt + g_pdb.offQtTargetRef);
                    uintptr_t at = IsValidUserPtr(door) ? door : tgt;
                    if (!IsValidUserPtr(at))
                        continue;
                    float x = *(volatile float*)(at + g_pdb.offPos + 0);
                    float y = *(volatile float*)(at + g_pdb.offPos + 4);
                    float z = *(volatile float*)(at + g_pdb.offPos + 8);
                    if (!IsFiniteFloat(x) || !IsFiniteFloat(y) || !IsFiniteFloat(z))
                        continue;
                    uint32_t tid = IsValidUserPtr(tgt) ? *(volatile uint32_t*)(tgt + g_pdb.offFormId) : 0u;
                    uint32_t did = IsValidUserPtr(door) ? *(volatile uint32_t*)(door + g_pdb.offFormId) : 0u;
                    len += _snprintf_s(tmp + len, sizeof(tmp) - (size_t)len, _TRUNCATE,
                                       "%s{\"target\":\"0x%08X\",\"door\":\"0x%08X\",\"pos\":[%.2f,%.2f,%.2f]}",
                                       count ? "," : "", (unsigned)tid, (unsigned)did, (double)x, (double)y, (double)z);
                    ++count;
                }
                len += _snprintf_s(tmp + len, sizeof(tmp) - (size_t)len, _TRUNCATE, "]");
            } else {
                len += _snprintf_s(tmp + len, sizeof(tmp) - (size_t)len, _TRUNCATE, ",\"active_quest\":null,\"markers\":[]");
            }
        }
    } __except (EXCEPTION_EXECUTE_HANDLER) {
        ok = false;
    }
    if (ok && len > 0)
        TurnObsAdd("%s", tmp);
    else
        TurnObsAdd(",\"markers_ok\":0");
}

// ---- senses v3: body state, watch list, menu tiles (docs/AI_PLAY_POC_SPEC.md section 16) ----
// Body: what the player feels and the HUD shows (breath meter, weapon in hand), from the player's
// HighProcess. Read at the hold only, inside an SEH guard.
// AI-553: HUDReticle::iDetectionLevel, 0 lost to 3 seen, or -1 when it cannot be read.
static int ReadSneakLevel() {
    __try {
        int level = *(volatile int*)((uintptr_t)GetModuleHandleA(nullptr) + (uintptr_t)g_pdb.rvaSneakLevel);
        return level >= 0 && level <= 3 ? level : -1;
    } __except (EXCEPTION_EXECUTE_HANDLER) {
        return -1;
    }
}

static void TurnAddBody(const TurnSample& t) {
    if (!g_pdb.offActorProcess || !g_pdb.offActorInWater || !t.s.hasPlayer)
        return;
    int inWater = -1, under = -1, swim = -1, weapon = -1, moveMode = -1, act = -99, sit = -1;
    float breath = -1.0f;
    int charState = -1, supportState = -1;
    bool hasGroundNormal = false;
    float groundNormal[3] = {}, fallTime = -1.0f;
    __try {
        uintptr_t exeBase = (uintptr_t)GetModuleHandleA(nullptr);
        uintptr_t pl = *(volatile uintptr_t*)(exeBase + (uintptr_t)g_pdb.rvaPlayer);
        if (!IsValidUserPtr(pl))
            return;
        inWater = *(volatile uint8_t*)(pl + g_pdb.offActorInWater) ? 1 : 0;
        if (g_pdb.offActorUnderWater)
            under = *(volatile uint8_t*)(pl + g_pdb.offActorUnderWater) ? 1 : 0;
        uintptr_t proc = *(volatile uintptr_t*)(pl + g_pdb.offActorProcess);
        if (IsValidUserPtr(proc)) {
            if (g_pdb.offProcMoveMode) {
                moveMode = *(volatile uint16_t*)(proc + g_pdb.offProcMoveMode);
                swim = (moveMode & 0x800u) ? 1 : 0;
            }
            if (g_pdb.offProcBreath) {
                float b = *(volatile float*)(proc + g_pdb.offProcBreath);
                if (IsFiniteFloat(b)) breath = b;
            }
            if (g_pdb.offProcWeaponDrawn)
                weapon = *(volatile uint8_t*)(proc + g_pdb.offProcWeaponDrawn) ? 1 : 0;
            if (g_pdb.offProcAnimAction && g_pdb.rvaVtHighProc &&
                *(volatile uintptr_t*)proc == exeBase + (uintptr_t)g_pdb.rvaVtHighProc) {
                if (ObsExtOn())
                    act = (int)*(volatile int16_t*)(proc + g_pdb.offProcAnimAction);
            }
            if (g_pdb.offProcSitSleep && g_pdb.rvaVtHighProc &&
                *(volatile uintptr_t*)proc == exeBase + (uintptr_t)g_pdb.rvaVtHighProc)
                sit = (int)*(volatile uint8_t*)(proc + g_pdb.offProcSitSleep);
            if (ObsGroundTruthOn() && g_gt.procCharCtrl != UINT32_MAX &&
                ((g_pdb.rvaVtHighProc && *(volatile uintptr_t*)proc == exeBase + (uintptr_t)g_pdb.rvaVtHighProc) ||
                 (g_pdb.rvaVtMidHighProc && *(volatile uintptr_t*)proc == exeBase + (uintptr_t)g_pdb.rvaVtMidHighProc))) {
                uintptr_t cc = *(volatile uintptr_t*)(proc + g_gt.procCharCtrl);
                if (IsValidUserPtr(cc)) {
                    if (g_gt.ccCtxState != UINT32_MAX) {
                        int cs = (int)*(volatile int32_t*)(cc + g_gt.ccCtxState);
                        if (cs >= 0 && cs <= 8) charState = cs;
                    }
                    if (g_gt.ccSurfState != UINT32_MAX) {
                        int ss = (int)*(volatile int32_t*)(cc + g_gt.ccSurfState);
                        if (ss >= 0 && ss <= 3) supportState = ss;
                    }
                    if (supportState > 0 && g_gt.ccSurfNorm != UINT32_MAX) {
                        float nx = *(volatile float*)(cc + g_gt.ccSurfNorm + 0);
                        float ny = *(volatile float*)(cc + g_gt.ccSurfNorm + 4);
                        float nz = *(volatile float*)(cc + g_gt.ccSurfNorm + 8);
                        if (IsFiniteFloat(nx) && IsFiniteFloat(ny) && IsFiniteFloat(nz)) {
                            groundNormal[0] = nx; groundNormal[1] = ny; groundNormal[2] = nz;
                            hasGroundNormal = true;
                        }
                    }
                    if (g_gt.ccFallTime != UINT32_MAX) {
                        float ft = *(volatile float*)(cc + g_gt.ccFallTime);
                        if (IsFiniteFloat(ft) && ft >= 0.0f) fallTime = ft;
                    }
                }
            }
        }
    } __except (EXCEPTION_EXECUTE_HANDLER) {
        TurnObsAdd(",\"body_ok\":0");
        return;
    }
    TurnObsAdd(",\"body\":{\"in_water\":%d,\"underwater\":%d,\"swimming\":%d,\"breath\":%.3f,\"weapon_out\":%d",
               inWater, under, swim, (double)breath, weapon);
    if (moveMode >= 0)
        TurnObsAdd(",\"sneaking\":%d", (moveMode & 0x400u) ? 1 : 0);
    if (moveMode >= 0 && (moveMode & 0x400u) && g_pdb.rvaSneakLevel)
        TurnObsAdd(",\"detected\":%d", ReadSneakLevel());
    if (act >= -1 && act < 13)
        TurnObsAdd(",\"act\":%d", act);
    if (sit >= 0)
        TurnObsAdd(",\"sit\":%d", sit);
    if (charState >= 0)
        TurnObsAdd(",\"char_state\":%d", charState);
    if (supportState >= 0)
        TurnObsAdd(",\"support\":%d", supportState);
    if (hasGroundNormal)
        TurnObsAdd(",\"ground_normal\":[%.4f,%.4f,%.4f]",
                   (double)groundNormal[0], (double)groundNormal[1], (double)groundNormal[2]);
    if (fallTime >= 0.0f)
        TurnObsAdd(",\"fall_time\":%.4f", (double)fallTime);
    TurnObsAdd("}");
}

// Watch list (VIBQA_TURN_WATCH="q00185FEE:10:100,i00185FE2"): for the private judge (quest stages) and the
// goal's inventory items. Quests report cCurrentStage and IsStageDone for the listed stages; items report
// the player's count through the GetItemCount condition function. Called at the hold on the main thread.
struct TurnWatch { char kind; uint32_t id; int nStages; uint8_t stages[8]; };
static TurnWatch g_watch[16];
static int g_watchN = 0;

static void TurnParseWatch(const char* raw) {
    g_watchN = 0;
    for (const char* p = raw; p && *p && g_watchN < 16;) {
        while (*p == ',' || *p == ' ') ++p;
        if (!*p) break;
        TurnWatch w = {};
        w.kind = (char)tolower((unsigned char)*p++);
        char* e = nullptr;
        w.id = (uint32_t)strtoul(p, &e, 16);
        p = e;
        while (*p == ':' && w.nStages < 8) {
            ++p;
            w.stages[w.nStages++] = (uint8_t)strtoul(p, &e, 10);
            p = e;
        }
        if ((w.kind == 'q' || w.kind == 'i') && w.id)
            g_watch[g_watchN++] = w;
        while (*p && *p != ',') ++p;
    }
}

static void TurnAddWatch(const TurnSample& t) {
    if (g_watchN == 0 || !g_pdb.rvaGetFormByNumericID || !t.s.hasPlayer)
        return;
    typedef void* (*PFN_GetForm)(uint32_t);
    typedef bool (*PFN_ItemCount)(void*, void*, void*, double*);
    typedef bool (*PFN_StageDone)(void*, uint8_t);
    char tmp[1024];
    int len = _snprintf_s(tmp, sizeof(tmp), _TRUNCATE, ",\"watch\":{");
    int emitted = 0;
    for (int i = 0; i < g_watchN; ++i) {
        const TurnWatch& w = g_watch[i];
        char one[256];
        int ol = 0;
        __try {
            uintptr_t exeBase = (uintptr_t)GetModuleHandleA(nullptr);
            uintptr_t pl = *(volatile uintptr_t*)(exeBase + (uintptr_t)g_pdb.rvaPlayer);
            PFN_GetForm getForm = (PFN_GetForm)(exeBase + (uintptr_t)g_pdb.rvaGetFormByNumericID);
            uintptr_t form = (uintptr_t)getForm(w.id);
            if (!IsValidUserPtr(form) || !IsValidUserPtr(pl)) {
                ol = _snprintf_s(one, sizeof(one), _TRUNCATE, "\"%c%08X\":null", w.kind, (unsigned)w.id);
            } else if (w.kind == 'q') {
                int stage = g_pdb.offQuestStage ? (int)*(volatile uint8_t*)(form + g_pdb.offQuestStage) : -1;
                ol = _snprintf_s(one, sizeof(one), _TRUNCATE, "\"q%08X\":{\"stage\":%d,\"done\":[", (unsigned)w.id,
                                 stage);
                if (g_pdb.rvaQuestStageDone) {
                    PFN_StageDone done = (PFN_StageDone)(exeBase + (uintptr_t)g_pdb.rvaQuestStageDone);
                    int nd = 0;
                    for (int s = 0; s < w.nStages; ++s)
                        if (done((void*)form, w.stages[s]))
                            ol += _snprintf_s(one + ol, sizeof(one) - (size_t)ol, _TRUNCATE, "%s%u", nd++ ? "," : "",
                                              (unsigned)w.stages[s]);
                }
                ol += _snprintf_s(one + ol, sizeof(one) - (size_t)ol, _TRUNCATE, "]}");
            } else {
                double cnt = -1.0;
                if (g_pdb.rvaItemCount) {
                    PFN_ItemCount fn = (PFN_ItemCount)(exeBase + (uintptr_t)g_pdb.rvaItemCount);
                    fn((void*)pl, (void*)form, nullptr, &cnt);
                }
                ol = _snprintf_s(one, sizeof(one), _TRUNCATE, "\"i%08X\":%d", (unsigned)w.id, (int)cnt);
            }
        } __except (EXCEPTION_EXECUTE_HANDLER) {
            ol = _snprintf_s(one, sizeof(one), _TRUNCATE, "\"%c%08X\":\"fault\"", w.kind, (unsigned)w.id);
        }
        if (ol > 0 && len + ol + 4 < (int)sizeof(tmp))
            len += _snprintf_s(tmp + len, sizeof(tmp) - (size_t)len, _TRUNCATE, "%s%s", emitted++ ? "," : "", one);
    }
    len += _snprintf_s(tmp + len, sizeof(tmp) - (size_t)len, _TRUNCATE, "}");
    TurnObsAdd("%s", tmp);
}

// Vision sessions get a read-only view of what the player owns. Inventory menu accessors
// create InventoryChanges and the weight getter can fill a cache, so do not call them.
static constexpr int kPossessionsRows = 2048;
static constexpr int kPossessionsScan = 4096;
static constexpr int kPossessionsStacks = 256;
static constexpr uint8_t kContainerChanges = 26; // ExtraDataList.h
static constexpr uint8_t kWornMask = (1u << (27 % 8)) | (1u << (28 % 8)); // Worn / WornLeft

struct PossessionItem {
    uint32_t id;
    int64_t count;
    uint8_t formType;
    bool inBase, hasChange, equipped, wornKnown;
};
struct PossessionSpell {
    uint32_t id;
    bool selected;
};
struct PossessionStack {
    uint32_t id;
    uint8_t formType;
    int32_t count;
    bool worn;
    bool hasHealth, hasCharge, hasSoul;
    float health, charge;
    int32_t soul;
    uint32_t poisonId;
};
struct TurnPossessions {
    PossessionItem items[kPossessionsRows];
    PossessionStack stacks[kPossessionsRows];
    PossessionSpell spells[kPossessionsRows];
    int nItems, nStacks, nSpells;
    bool stacksComplete;
    uint32_t selectedSpell;
    float weight, capacity, maxHp, maxMp;
    bool hasWeight, hasCapacity, hasMaxHp, hasMaxMp;
};

static uintptr_t PossessionPtr(uintptr_t base, uint32_t offset) {
    return *(volatile uintptr_t*)(base + offset);
}

static PossessionItem* PossessionItemOf(TurnPossessions* out, uintptr_t form) {
    if (!IsValidUserPtr(form))
        return nullptr;
    uint32_t id = *(volatile uint32_t*)(form + g_pdb.offFormId);
    uint8_t type = *(volatile uint8_t*)(form + g_pdb.offFormType);
    if (!id || !type || type == 37 || type == 43) // LVLC/LVLI are templates, not owned items
        return nullptr;
    for (int i = 0; i < out->nItems; ++i)
        if (out->items[i].id == id)
            return out->items[i].formType == type ? &out->items[i] : nullptr;
    if (out->nItems == kPossessionsRows)
        return nullptr;
    PossessionItem* item = &out->items[out->nItems++];
    item->id = id;
    item->formType = type;
    item->wornKnown = true;
    return item;
}

static bool PossessionWorn(uintptr_t list, bool* worn) {
    *worn = false;
    const auto& off = g_possessions;
    for (int i = 0; list && i < kPossessionsStacks; ++i) {
        if (!IsValidUserPtr(list))
            return false;
        uintptr_t extra = PossessionPtr(list, off.listItem);
        if (extra) {
            if (!IsValidUserPtr(extra))
                return false;
            // BaseExtraList stores the worn markers as bits 27 and 28. GetWorn(false) tests both.
            if (*(volatile uint8_t*)(extra + off.wornFlags + 27 / 8) & kWornMask) {
                *worn = true;
                return true;
            }
        }
        list = PossessionPtr(list, off.listNext);
    }
    return !list;
}

static bool SampleChangeStacks(uintptr_t list, const PossessionItem& item, TurnPossessions* out,
                               int64_t* explicitTotal) {
    const auto& off = g_possessions;
    *explicitTotal = 0;
    for (int i = 0; list && i < kPossessionsStacks; ++i) {
        if (!IsValidUserPtr(list))
            return false;
        uintptr_t extra = PossessionPtr(list, off.listItem);
        if (extra) {
            if (!IsValidUserPtr(extra))
                return false;
            if (out->nStacks >= kPossessionsRows)
                return false;
            PossessionStack st = {};
            st.id = item.id;
            st.formType = item.formType;
            st.count = 1;
            st.worn = (*(volatile uint8_t*)(extra + off.wornFlags + 27 / 8) & kWornMask) != 0;
            uintptr_t ex = g_gt.edlHead != UINT32_MAX ? PossessionPtr(extra, g_gt.edlHead) : 0;
            for (int guard = 0; ex && guard < 64; ++guard) {
                if (!IsValidUserPtr(ex))
                    return false;
                uint8_t et = *(volatile uint8_t*)(ex + off.extraType);
                if (et == 42 && g_gt.exCount != UINT32_MAX) {
                    int16_t cnt = *(volatile int16_t*)(ex + g_gt.exCount);
                    if (cnt >= 1) st.count = cnt;
                } else if (et == 43 && g_gt.exHealth != UINT32_MAX) {
                    float h = *(volatile float*)(ex + g_gt.exHealth);
                    if (IsFiniteFloat(h)) { st.health = h; st.hasHealth = true; }
                } else if (et == 46 && g_gt.exCharge != UINT32_MAX) {
                    float c = *(volatile float*)(ex + g_gt.exCharge);
                    if (IsFiniteFloat(c)) { st.charge = c; st.hasCharge = true; }
                } else if (et == 47 && g_gt.exSoul != UINT32_MAX) {
                    st.soul = (int32_t)*(volatile uint8_t*)(ex + g_gt.exSoul);
                    st.hasSoul = true;
                } else if (et == 72 && g_gt.exPoison != UINT32_MAX) {
                    uintptr_t poison = PossessionPtr(ex, g_gt.exPoison);
                    if (IsValidUserPtr(poison))
                        st.poisonId = *(volatile uint32_t*)(poison + g_pdb.offFormId);
                }
                ex = PossessionPtr(ex, off.extraNext);
            }
            if (*explicitTotal < item.count) {
                int64_t avail = item.count - *explicitTotal;
                int32_t emitCnt = (int64_t)st.count > avail ? (int32_t)avail : st.count;
                st.count = emitCnt;
                *explicitTotal += emitCnt;
                out->stacks[out->nStacks++] = st;
            }
        }
        list = PossessionPtr(list, off.listNext);
    }
    return !list;
}

static bool SamplePossessionItems(uintptr_t pl, uintptr_t npc, uintptr_t* inventory, TurnPossessions* out) {
    const auto& off = g_possessions;
    out->stacksComplete = true;
    if (off.container == UINT32_MAX || off.listItem == UINT32_MAX || off.listNext == UINT32_MAX ||
        off.baseCount == UINT32_MAX || off.baseForm == UINT32_MAX || off.extraHead == UINT32_MAX ||
        off.extraType == UINT32_MAX || off.extraNext == UINT32_MAX || off.changes == UINT32_MAX ||
        off.changeList == UINT32_MAX || off.delta == UINT32_MAX || off.changeForm == UINT32_MAX) {
        out->stacksComplete = false;
        return false;
    }

    bool complete = true;
    __try {
        uintptr_t node = npc + off.container;
        int scanned = 0;
        while (node && scanned++ < kPossessionsScan) {
            if (!IsValidUserPtr(node))
                return false;
            uintptr_t entry = PossessionPtr(node, off.listItem);
            if (entry) {
                if (!IsValidUserPtr(entry))
                    return false;
                auto* item = PossessionItemOf(out, PossessionPtr(entry, off.baseForm));
                if (!item || item->inBase) {
                    complete = false;
                } else {
                    int64_t count = *(volatile int32_t*)(entry + off.baseCount);
                    item->count = count < 0 ? -count : count;
                    item->inBase = true;
                }
            }
            node = PossessionPtr(node, off.listNext);
        }
        complete &= !node;

        // BaseExtraList::GetExtraData updates a lookup cache. Walk pHead directly instead.
        uintptr_t extra = PossessionPtr(pl, off.extraHead);
        scanned = 0;
        for (; extra && scanned++ < kPossessionsScan; extra = PossessionPtr(extra, off.extraNext)) {
            if (!IsValidUserPtr(extra))
                return false;
            if (*(volatile uint8_t*)(extra + off.extraType) == kContainerChanges) {
                *inventory = PossessionPtr(extra, off.changes);
                if (!IsValidUserPtr(*inventory))
                    return false;
                break;
            }
        }
        if (!*inventory) {
            if (ObsGroundTruthOn()) {
                for (int i = 0; i < out->nItems; ++i) {
                    const auto& item = out->items[i];
                    if (item.count <= 0 || item.count > INT32_MAX)
                        continue;
                    if (out->nStacks >= kPossessionsRows) { out->stacksComplete = false; break; }
                    PossessionStack st = {};
                    st.id = item.id; st.formType = item.formType; st.count = (int32_t)item.count;
                    out->stacks[out->nStacks++] = st;
                }
            }
            return complete && !extra;
        }

        bool wantStacks = ObsGroundTruthOn();
        node = PossessionPtr(*inventory, off.changeList);
        scanned = 0;
        while (node && scanned++ < kPossessionsScan) {
            if (!IsValidUserPtr(node))
                return false;
            uintptr_t change = PossessionPtr(node, off.listItem);
            if (change) {
                if (!IsValidUserPtr(change))
                    return false;
                auto* item = PossessionItemOf(out, PossessionPtr(change, off.changeForm));
                if (!item || item->hasChange) {
                    complete = false;
                } else {
                    int32_t delta = *(volatile int32_t*)(change + off.delta);
                    // InventoryChanges::GetObjectCount treats a zero/zero change entry as one item.
                    item->count = !item->count && !delta ? 1 : item->count + delta;
                    item->hasChange = true;
                    uintptr_t slist = off.stackList != UINT32_MAX ? PossessionPtr(change, off.stackList) : 0;
                    item->wornKnown = off.stackList != UINT32_MAX && off.wornFlags != UINT32_MAX &&
                        PossessionWorn(slist, &item->equipped);
                    complete &= item->wornKnown && item->count >= 0 && item->count <= INT32_MAX;
                    if (wantStacks && item->count > 0 && item->count <= INT32_MAX) {
                        int64_t explicitTotal = 0;
                        bool sok = off.stackList != UINT32_MAX && off.wornFlags != UINT32_MAX &&
                            SampleChangeStacks(slist, *item, out, &explicitTotal);
                        out->stacksComplete &= sok;
                        int64_t rem = item->count - explicitTotal;
                        if (rem > 0) {
                            if (out->nStacks >= kPossessionsRows) {
                                out->stacksComplete = false;
                            } else {
                                PossessionStack st = {};
                                st.id = item->id; st.formType = item->formType; st.count = (int32_t)rem;
                                out->stacks[out->nStacks++] = st;
                            }
                        }
                    }
                }
            }
            node = PossessionPtr(node, off.listNext);
        }
        if (wantStacks) {
            for (int i = 0; i < out->nItems; ++i) {
                const auto& item = out->items[i];
                if (item.hasChange || item.count <= 0 || item.count > INT32_MAX)
                    continue;
                if (out->nStacks >= kPossessionsRows) {
                    out->stacksComplete = false;
                    break;
                }
                PossessionStack st = {};
                st.id = item.id; st.formType = item.formType; st.count = (int32_t)item.count;
                out->stacks[out->nStacks++] = st;
            }
        }
        return complete && !node;
    } __except (EXCEPTION_EXECUTE_HANDLER) {
        out->stacksComplete = false;
        return false;
    }
}

static bool SamplePossessionSpells(uintptr_t exeBase, uintptr_t pl, uintptr_t npc, TurnPossessions* out) {
    const auto& off = g_possessions;
    if (off.spells == UINT32_MAX || off.listNext == UINT32_MAX || off.listItem == UINT32_MAX ||
        off.selected == UINT32_MAX || off.magic == UINT32_MAX)
        return false;
    bool complete = true;
    __try {
        uintptr_t selected = PossessionPtr(pl, off.selected);
        if (!selected) {
            // GetSelectedSpell falls back to this SpellItem global.
            complete = off.defaultSpell != 0;
            uintptr_t fallback = complete ? PossessionPtr(exeBase + (uintptr_t)off.defaultSpell, 0) : 0;
            if (IsValidUserPtr(fallback) && *(volatile uint8_t*)(fallback + g_pdb.offFormType) == 16) {
                out->selectedSpell = *(volatile uint32_t*)(fallback + g_pdb.offFormId);
                selected = fallback + off.magic;
            } else if (fallback) {
                complete = false;
            }
        }
        uintptr_t node = npc + off.spells;
        int scanned = 0;
        for (; node && scanned++ < kPossessionsScan; node = PossessionPtr(node, off.listNext)) {
            if (!IsValidUserPtr(node))
                return false;
            uintptr_t spell = PossessionPtr(node, off.listItem);
            if (!spell)
                continue;
            if (!IsValidUserPtr(spell) || *(volatile uint8_t*)(spell + g_pdb.offFormType) != 16)
                return false;
            uint32_t id = *(volatile uint32_t*)(spell + g_pdb.offFormId);
            if (!id || out->nSpells == kPossessionsRows)
                return false;
            bool picked = selected == spell + off.magic;
            if (picked)
                out->selectedSpell = id;
            out->spells[out->nSpells++] = {id, picked};
        }
        // Selected weapon enchantments, if any, are not part of the learned spell list.
        return complete && !node && (!selected || out->selectedSpell);
    } __except (EXCEPTION_EXECUTE_HANDLER) {
        return false;
    }
}

static void SamplePossessionCarry(uintptr_t exeBase, uintptr_t pl, uintptr_t inventory, TurnPossessions* out) {
    const auto& off = g_possessions;
    if (!off.capacityFn || !g_pdb.offPcMagicMod || !g_pdb.offPcScriptMod || !g_pdb.offPcGameMod)
        return;
    __try {
        // The capacity query reads Strength only. GetInventoryEncumbrance also recaches the inventory.
        typedef float (*GetCapacity)(void*);
        auto getCapacity = (GetCapacity)(exeBase + (uintptr_t)off.capacityFn);
        float capacity = getCapacity((void*)pl);
        constexpr uint32_t encumbrance = 11u * sizeof(float);
        float delta = *(volatile float*)(pl + g_pdb.offPcMagicMod + encumbrance) +
                      *(volatile float*)(pl + g_pdb.offPcScriptMod + encumbrance) +
                      *(volatile float*)(pl + g_pdb.offPcGameMod + encumbrance);
        if (!IsFiniteFloat(delta))
            return;
        if (delta < 0.0f)
            capacity -= delta;
        if (IsFiniteFloat(capacity) && capacity >= 0.0f) {
            out->capacity = capacity;
            out->hasCapacity = true;
        }
        if (IsValidUserPtr(inventory) && off.weight != UINT32_MAX) {
            float weight = *(volatile float*)(inventory + off.weight); // -1 means the cache is stale
            if (!IsFiniteFloat(weight) || weight < 0.0f)
                return;
            if (delta > 0.0f)
                weight += delta;
            if (IsFiniteFloat(weight)) {
                out->weight = weight;
                out->hasWeight = true;
            }
        }
    } __except (EXCEPTION_EXECUTE_HANDLER) {
        return;
    }
}

static bool SamplePlayerMaximum(uintptr_t exeBase, uintptr_t pl, int av, float* maximum) {
    // StatsMenu uses base value + positive magic fortification for the displayed maximum.
    typedef int32_t (*GetBaseAv)(void*, int);
    auto getBaseAv = (GetBaseAv)(exeBase + (uintptr_t)g_possessions.baseAvFn);
    float magic = *(volatile float*)(pl + g_pdb.offPcMagicMod + av * sizeof(float));
    if (!IsFiniteFloat(magic))
        return false;
    *maximum = (float)getBaseAv((void*)pl, av) + (magic > 0.0f ? magic : 0.0f);
    return IsFiniteFloat(*maximum) && *maximum >= 0.0f;
}

static void SamplePossessionMaxima(uintptr_t exeBase, uintptr_t pl, TurnPossessions* out) {
    if (!g_possessions.baseAvFn || !g_pdb.offPcMagicMod)
        return;
    __try {
        out->hasMaxHp = SamplePlayerMaximum(exeBase, pl, 8, &out->maxHp);
        out->hasMaxMp = SamplePlayerMaximum(exeBase, pl, 9, &out->maxMp);
    } __except (EXCEPTION_EXECUTE_HANDLER) {
        return;
    }
}

static void PublishTurnVitals(const TurnSample& t) {
    if (g_turnVitalsFile == INVALID_HANDLE_VALUE || !t.valid ||
        (g_turnNewGame && !g_turnEnteredWorld) ||
        !t.s.hasHp || !t.s.hasMp || !t.s.hasFatigue)
        return;

    float values[] = {t.s.hp, 0.0f, t.s.mp, 0.0f, t.s.fatigue, 0.0f};
    __try {
        uintptr_t exeBase = (uintptr_t)GetModuleHandleA(nullptr);
        uintptr_t pl = PossessionPtr(exeBase + (uintptr_t)g_pdb.rvaPlayer, 0);
        if (!IsValidUserPtr(pl))
            return;
        uintptr_t npc = PossessionPtr(pl, g_pdb.offRefBase);
        if (!IsValidUserPtr(npc) || *(volatile uint8_t*)(npc + g_pdb.offFormType) != 35)
            return;
        if (!SamplePlayerMaximum(exeBase, pl, 8, &values[1]) ||
            !SamplePlayerMaximum(exeBase, pl, 9, &values[3]) ||
            !SamplePlayerMaximum(exeBase, pl, 10, &values[5]))
            return;
        if (g_pdb.offActorLife) {
            int32_t life = *(volatile int32_t*)(pl + g_pdb.offActorLife);
            if (life == 1 || life == 2)  // AI-285: the health value can still be positive on death.
                values[0] = 0.0f;
        }
    } __except (EXCEPTION_EXECUTE_HANDLER) {
        return;
    }

    int vitals[6];
    for (int i = 0; i < 6; ++i) {
        double rounded = round((double)values[i]);
        if (!(rounded >= INT_MIN && rounded <= INT_MAX))
            return;
        vitals[i] = (int)rounded;
    }
    static bool hasPrevious = false;
    static int previous[6];
    if (hasPrevious && !g_turnVitalsFresh && memcmp(previous, vitals, sizeof(vitals)) == 0)
        return;
    g_turnVitalsFresh = false;

    char line[160];
    int n = _snprintf_s(line, sizeof(line), _TRUNCATE,
                        "{\"hp\":%d,\"max_hp\":%d,\"mp\":%d,\"max_mp\":%d,\"fatigue\":%d,\"max_fatigue\":%d}\n",
                        vitals[0], vitals[1], vitals[2], vitals[3], vitals[4], vitals[5]);
    DWORD written = 0;
    if (n <= 0 || !WriteFile(g_turnVitalsFile, line, (DWORD)n, &written, nullptr) || written != (DWORD)n) {
        // Optional UI telemetry must never turn a file error into a gate error or a per-frame retry.
        CloseHandle(g_turnVitalsFile);
        g_turnVitalsFile = INVALID_HANDLE_VALUE;
        return;
    }
    memcpy(previous, vitals, sizeof(vitals));
    hasPrevious = true;
}

static bool SamplePossessions(const TurnSample& t, TurnPossessions* out, bool* spellsComplete) {
    *spellsComplete = false;
    if (!t.s.hasPlayer || !t.s.hasCell)
        return false;
    __try {
        uintptr_t exeBase = (uintptr_t)GetModuleHandleA(nullptr);
        uintptr_t pl = PossessionPtr(exeBase + (uintptr_t)g_pdb.rvaPlayer, 0);
        if (!IsValidUserPtr(pl))
            return false;
        uintptr_t npc = PossessionPtr(pl, g_pdb.offRefBase);
        if (!IsValidUserPtr(npc) || *(volatile uint8_t*)(npc + g_pdb.offFormType) != 35)
            return false;
        uintptr_t inventory = 0;
        bool itemsComplete = SamplePossessionItems(pl, npc, &inventory, out);
        *spellsComplete = SamplePossessionSpells(exeBase, pl, npc, out);
        SamplePossessionCarry(exeBase, pl, inventory, out);
        SamplePossessionMaxima(exeBase, pl, out);
        return itemsComplete;
    } __except (EXCEPTION_EXECUTE_HANDLER) {
        return false;
    }
}

static constexpr int kActiveEffectRows = 256;
enum class ActiveEffectState { Inactive, Retired, Timed, Ongoing };
struct TurnActiveEffect {
    uint32_t code, spellId, sourceId;
    float magnitude, duration, remaining;
    ActiveEffectState state;
};

static bool SampleActiveEffectSpell(uintptr_t exeBase, uintptr_t effect, TurnActiveEffect* out) {
    const auto& off = g_activeEffects;
    __try {
        if (off.spell != UINT32_MAX && off.formIdFn) {
            uintptr_t magic = PossessionPtr(effect, off.spell);
            if (magic) {
                if (!IsValidUserPtr(magic))
                    return false;
                // This getter only casts to MagicItemForm or MagicItemObject and reads the form ID.
                typedef uint32_t (*GetFormId)(void*);
                auto getFormId = (GetFormId)(exeBase + (uintptr_t)off.formIdFn);
                out->spellId = getFormId((void*)magic);
            }
        }
        return true;
    } __except (EXCEPTION_EXECUTE_HANDLER) {
        return false;
    }
}

static bool SampleActiveEffects(const TurnSample& t, TurnActiveEffect* out, int* count, bool* valid) {
    const auto& off = g_activeEffects;
    if (!t.s.hasPlayer || !t.s.hasCell || off.list == UINT32_MAX || off.next == UINT32_MAX ||
        off.item == UINT32_MAX || off.elapsed == UINT32_MAX || off.effect == UINT32_MAX ||
        off.started == UINT32_MAX || off.finished == UINT32_MAX || off.done == UINT32_MAX ||
        off.source == UINT32_MAX || off.magnitude == UINT32_MAX || off.duration == UINT32_MAX ||
        off.type == UINT32_MAX || off.code == UINT32_MAX)
        return false;
    bool complete = true;
    __try {
        uintptr_t exeBase = (uintptr_t)GetModuleHandleA(nullptr);
        uintptr_t pl = PossessionPtr(exeBase + (uintptr_t)g_pdb.rvaPlayer, 0);
        if (!IsValidUserPtr(pl))
            return false;
        uintptr_t node = PossessionPtr(pl, off.list);
        if (!node) {
            *valid = true;
            return true;
        }
        int checked = 0;
        for (; node && checked < kActiveEffectRows; node = PossessionPtr(node, off.next), ++checked) {
            if (!IsValidUserPtr(node))
                return false;
            uintptr_t effect = PossessionPtr(node, off.item);
            *valid = true;
            if (!effect)
                continue;
            if (!IsValidUserPtr(effect))
                return false;
            uintptr_t item = PossessionPtr(effect, off.effect);
            if (!IsValidUserPtr(item)) {
                complete = false;
                continue;
            }
            float magnitude = *(volatile float*)(effect + off.magnitude);
            float duration = *(volatile float*)(effect + off.duration);
            float elapsed = *(volatile float*)(effect + off.elapsed);
            int32_t type = *(volatile int32_t*)(effect + off.type);
            if (!IsFiniteFloat(magnitude) || !IsFiniteFloat(duration) || !IsFiniteFloat(elapsed) ||
                duration < 0.0f || elapsed < 0.0f || type < 0 || type >= 10) {
                complete = false;
                continue;
            }
            uint32_t code = *(volatile uint32_t*)(item + off.code);
            uint8_t finished = *(volatile uint8_t*)(effect + off.finished);
            uint8_t done = *(volatile uint8_t*)(effect + off.done);
            uint8_t started = *(volatile uint8_t*)(effect + off.started);
            uintptr_t source = PossessionPtr(effect, off.source);
            if (!code || code == UINT32_MAX || finished > 1 || done > 1 || started > 1 ||
                (source && !IsValidUserPtr(source))) {
                complete = false;
                continue;
            }
            uint32_t sourceId = source ? *(volatile uint32_t*)(source + g_pdb.offFormId) : 0;
            uint8_t sourceType = source ? *(volatile uint8_t*)(source + g_pdb.offFormType) : 0;
            auto& row = out[(*count)++];
            row.code = code;
            row.sourceId = sourceId;
            row.magnitude = magnitude;
            row.duration = duration;
            row.remaining = duration > elapsed ? duration - elapsed : 0.0f;
            // FromWornEnchantment tests the source form (armor/clothing), not bWornEnchantment.
            bool ongoing = type == 1 || type == 4 || sourceType == 20 || sourceType == 22;
            if (finished || done)
                row.state = ActiveEffectState::Retired;
            else if (!started)
                row.state = ActiveEffectState::Inactive;
            else if (ongoing)
                row.state = ActiveEffectState::Ongoing;
            else if (row.remaining > 0.0f)
                row.state = ActiveEffectState::Timed;
            else
                row.state = ActiveEffectState::Inactive;
            complete &= SampleActiveEffectSpell(exeBase, effect, &row);
        }
        return complete && !node;
    } __except (EXCEPTION_EXECUTE_HANDLER) {
        return false;
    }
}

static void TurnAddActiveEffects(const TurnSample& t, int rowLimit, bool* complete) {
    TurnActiveEffect effects[kActiveEffectRows] = {};
    int count = 0;
    bool valid = false;
    *complete = SampleActiveEffects(t, effects, &count, &valid);
    TurnObsAdd(",\"effects\":[");
    for (int i = 0; i < count; ++i) {
        if (g_turnObsLen >= rowLimit) {
            *complete = false;
            break;
        }
        const auto& row = effects[i];
        char code[11] = {};
        bool readable = true;
        for (int ch = 0; ch < 4; ++ch) {
            char c = (char)(row.code >> (8 * ch));
            code[ch] = c;
            readable &= (c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') || c == '_';
        }
        if (!readable)
            _snprintf_s(code, sizeof(code), _TRUNCATE, "0x%08X", (unsigned)row.code);
        const char* state = "inactive";
        bool active = false;
        if (row.state == ActiveEffectState::Retired)
            state = "retired";
        else if (row.state == ActiveEffectState::Timed) {
            state = "timed";
            active = true;
        } else if (row.state == ActiveEffectState::Ongoing) {
            state = "ongoing";
            active = true;
        }
        TurnObsAdd("%s{\"code\":\"%s\",\"state\":\"%s\",\"active\":%s,\"magnitude\":%.6g,\"duration_s\":%.6g",
                   i ? "," : "", code, state, active ? "true" : "false", (double)row.magnitude, (double)row.duration);
        if (row.state == ActiveEffectState::Timed)
            TurnObsAdd(",\"remaining_s\":%.6g", (double)row.remaining);
        else
            TurnObsAdd(",\"remaining_s\":null");
        if (row.spellId)
            TurnObsAdd(",\"spell_id\":\"%08X\"", (unsigned)row.spellId);
        if (row.sourceId)
            TurnObsAdd(",\"source_id\":\"%08X\"", (unsigned)row.sourceId);
        TurnObsAdd("}");
    }
    TurnObsAdd("],\"effects_valid\":%s,\"effects_complete\":%s",
               valid ? "true" : "false", *complete ? "true" : "false");
}

static void TurnAddPossessions(const TurnSample& t) {
    static TurnPossessions sampled;  // too large for the stack
    memset(&sampled, 0, sizeof(sampled));
    bool spellsComplete = false;
    bool itemsComplete = SamplePossessions(t, &sampled, &spellsComplete);
    // Preserve a closing tail for this object and the observation's delivery and validity fields.
    constexpr int rowLimit = (int)sizeof(g_turnObsBuf) - 4096;
    TurnObsAdd(",\"possessions\":{\"items\":[");
    int emitted = 0;
    for (int i = 0; i < sampled.nItems; ++i) {
        const auto& item = sampled.items[i];
        if (item.count <= 0 || item.count > INT32_MAX)
            continue;
        if (g_turnObsLen >= rowLimit) {
            itemsComplete = false;
            break;
        }
        const char* equipped = !item.wornKnown ? "null" : item.equipped ? "true" : "false";
        TurnObsAdd("%s{\"id\":\"%08X\",\"ft\":%u,\"count\":%d,\"equipped\":%s}",
                   emitted++ ? "," : "", (unsigned)item.id, (unsigned)item.formType, (int)item.count, equipped);
    }
    TurnObsAdd("]");
    if (ObsGroundTruthOn()) {
        bool stacksComplete = sampled.stacksComplete && itemsComplete;
        TurnObsAdd(",\"stacks\":[");
        for (int i = 0; i < sampled.nStacks; ++i) {
            if (g_turnObsLen >= rowLimit) {
                stacksComplete = false;
                break;
            }
            const auto& st = sampled.stacks[i];
            TurnObsAdd("%s{\"id\":\"%08X\",\"ft\":%u,\"count\":%d,\"worn\":%s",
                       i ? "," : "", (unsigned)st.id, (unsigned)st.formType, (int)st.count,
                       st.worn ? "true" : "false");
            if (st.hasHealth)
                TurnObsAdd(",\"health\":%.3f", (double)st.health);
            if (st.hasCharge)
                TurnObsAdd(",\"charge\":%.3f", (double)st.charge);
            if (st.hasSoul)
                TurnObsAdd(",\"soul\":%d", (int)st.soul);
            if (st.poisonId)
                TurnObsAdd(",\"poison\":\"%08X\"", (unsigned)st.poisonId);
            TurnObsAdd("}");
        }
        TurnObsAdd("],\"stacks_complete\":%s", stacksComplete ? "true" : "false");
    }
    TurnObsAdd(",\"spells\":[");
    for (int i = 0; i < sampled.nSpells; ++i) {
        if (g_turnObsLen >= rowLimit) {
            spellsComplete = false;
            break;
        }
        const auto& spell = sampled.spells[i];
        TurnObsAdd("%s{\"id\":\"%08X\",\"selected\":%s}",
                   i ? "," : "", (unsigned)spell.id, spell.selected ? "true" : "false");
    }
    TurnObsAdd("]");
    if (sampled.selectedSpell)
        TurnObsAdd(",\"selected_spell\":\"%08X\"", (unsigned)sampled.selectedSpell);
    if (sampled.hasWeight)
        TurnObsAdd(",\"carry_weight\":%.3f", (double)sampled.weight);
    if (sampled.hasCapacity)
        TurnObsAdd(",\"carry_capacity\":%.3f", (double)sampled.capacity);
    if (sampled.hasMaxHp)
        TurnObsAdd(",\"max_hp\":%.3f", (double)sampled.maxHp);
    if (sampled.hasMaxMp)
        TurnObsAdd(",\"max_mp\":%.3f", (double)sampled.maxMp);
    bool effectsComplete = false;
    TurnAddActiveEffects(t, rowLimit, &effectsComplete);
    bool vitalsComplete = sampled.hasWeight && sampled.hasCapacity && sampled.hasMaxHp && sampled.hasMaxMp;
    TurnObsAdd(",\"items_complete\":%s,\"spells_complete\":%s,\"vitals_complete\":%s,\"complete\":%s}",
               itemsComplete ? "true" : "false", spellsComplete ? "true" : "false",
               vitalsComplete ? "true" : "false", itemsComplete && spellsComplete && vitalsComplete && effectsComplete ? "true" : "false");
}

// Menu tiles: the top menu's tile tree (Menu::xMenuList[top - 1001]) as the player sees it. Every tile that
// has text (trait `string`) or a click id (trait `id` > 0) is listed with its position in menu units from the
// top-left of the canvas (Tile::GetRealX/Y: a tile's x plus the x of every ancestor whose locus is set), its
// size, visibility (trait `visible` 1 = false on it or an ancestor) and `target` (accepts clicks). The cursor
// is InterfaceManager::sRealCursorPos in screen pixels. The session turns this into menu options.
enum { kTrVisible = 4001, kTrLocus = 4006, kTrAlpha = 4007, kTrId = 4008, kTrListIndex = 4010, kTrY = 4012,
       kTrX = 4013, kTrTarget = 4041, kTrHeight = 4042, kTrWidth = 4043, kTrString = 4062,
       kTrUser1 = 4015, kTrUser2 = 4016, kTrUser6 = 4020, kTrUser7 = 4021, kTrUser9 = 4023,
       kTrUser10 = 4024, kTrRed = 4044, kTrBlue = 4046, kTrFilename = 4070 };
// DialogMenu::UpdateTopicsList sets user2 to zero and copies the pane's viewed
// color onto read rows. Stock topic_template has no user2 on fresh rows.
struct DialogColor {
    float rgb[3];
    unsigned mask;

    void set(int channel, float value) {
        if (IsFiniteFloat(value)) {
            rgb[channel] = value;
            mask |= 1u << channel;
        }
    }
};
struct DialogTraits {
    DialogColor row, viewed;
    bool hasUser2;
    float user2;

    void sample(int trait, float value) {
        if (trait == kTrUser2) {
            hasUser2 = true;
            user2 = value;
        } else if (trait >= kTrRed && trait <= kTrBlue)
            row.set(trait - kTrRed, value);
        else if (trait >= kTrUser7 && trait <= kTrUser9)
            viewed.set(trait - kTrUser7, value);
    }

    int topicIsNew(const DialogColor& pane) const {
        if (hasUser2) return IsFiniteFloat(user2) ? (user2 != 0.0f) : -1;
        if (row.mask != 7 || pane.mask != 7) return -1;
        return row.rgb[0] != pane.rgb[0] || row.rgb[1] != pane.rgb[1] || row.rgb[2] != pane.rgb[2];
    }
};
struct MenuTileOut {
    uintptr_t sourceTile;  // Only for cross-checking menu-specific telemetry. Never serialized.
    int parent;
    int id, listIndex;
    float x, y, w, h, alpha;
    int vis, visTrait, target, hasAlpha, equipped, mapIconRow, topicIsNew;
    char name[48];
    char str[320];
};
// A pack with 56 kinds of ingredients needs 236 of these, and a list is read from its end: with 160 the
// first 17 rows were on the screen and not in the view (AI-797). No other menu in play needs 140.
static const int kMenuTilesOut = 1280;
static MenuTileOut g_menuOut[kMenuTilesOut];
static int g_menuOutN = 0;
// Every row of a gear list by name, also those outside the pane: where a thing stands, or that it is not
// there, is known without paging through the list (AI-846). The rows' tiles stay out of the sample above.
struct MenuRowOut { int listIndex, menuId; char name[64]; };
static const int kMenuRowsOut = 4096;
static MenuRowOut g_menuRows[kMenuRowsOut];
static int g_menuRowsN = 0;
static bool g_menuRowsAll = true;
struct MenuStackEnt { uintptr_t tile; int parentOut; float ox, oy; int hidden; int depth; };
// The list of a pack is one tile with a child for every thing in it, and a child that did not fit was dropped
// without a word: from 257 things on, the first rows of every tab were gone, and "all" of the list was still
// told (AI-884; AI-797 was the same with the tiles). Far more than any pack holds, and what is cut is told.
static const int kMenuKids = 8192;
static const int kMenuStack = 16384;
static const int kMenuVisits = 65536;
static MenuStackEnt g_menuStack[kMenuStack];
static uintptr_t g_menuKids[kMenuKids];
static bool g_menuCut = false;
static_assert(kMenuKids >= kMenuRowsOut && kMenuStack > kMenuKids && kMenuVisits > kMenuStack, "a list fits");

static void CopyGameStr(uintptr_t p, char* out, size_t n) {
    out[0] = '\0';
    if (!IsValidUserPtr(p))
        return;
    size_t i = 0;
    for (; i + 1 < n; ++i) {
        char c = *(volatile char*)(p + i);
        if (!c) break;
        out[i] = c;
    }
    out[i] = '\0';
}

// A tile's own `visible` trait (0 when absent). Caller holds the SEH frame.
static float TileVisibleTrait(uintptr_t tile) {
    uintptr_t it = *(volatile uintptr_t*)(tile + g_pdb.offTileTraits + g_pdb.offListHead);
    for (int guard = 0; IsValidUserPtr(it) && guard < 512; ++guard) {
        uintptr_t v = *(volatile uintptr_t*)(it + g_pdb.offItemElem);
        it = *(volatile uintptr_t*)(it + g_pdb.offItemNext);
        if (IsValidUserPtr(v) && (int)*(volatile uint16_t*)(v + g_pdb.offTvIndex) == kTrVisible)
            return *(volatile float*)(v + g_pdb.offTvValue);
    }
    return 0.0f;
}

// The menus of menu mode's main screen share top-menu id 1 (Interface::GetTopMenuID); the one shown is the
// main menu whose root tile is not `visible` = false: map (journal) 1023, inventory 1002, stats 1003, magic 1022.
static const int kMainMenus[] = {1023, 1002, 1003, 1022};

// Gear lists can be emitted bottom first. Keep their off-canvas rows and all
// child stat tiles out of the bounded sample so the tabs and footer still fit.
// Other menus use offscreen rows for scroll-to-selection.
static constexpr bool IsGearList(int cls) { return cls == 1002 || cls == 1008 || cls == 1022; }
static constexpr bool SkipOffscreenGearRow(int cls, float li, float y, float h) {
    return IsGearList(cls) && li >= 0 && h > 0 &&
           (y >= 960.0f || y + h <= 0.0f);
}
// Every row of a chest or a merchant has the id 51 (ContainerMenu::eItem). Rows of the other side and of other tabs
// stay in its list at the place 99999, or below 0. The rows of the other two menus have ids above 1000.
static constexpr bool IsGearRow(int cls, float li, float id) {
    return IsGearList(cls) && li >= 0 && li < 90000.0f && (cls == 1008 ? id == 51.0f : id > 1000.0f);
}
static_assert(IsGearRow(1008, 3, 51) && !IsGearRow(1008, 99999, 51), "container rows of the open side");
static_assert(IsGearRow(1002, 3, 1043) && !IsGearRow(1002, 3, 51), "inventory rows");
static_assert(SkipOffscreenGearRow(1002, 29, 2562, 81), "offscreen inventory row");
static_assert(!SkipOffscreenGearRow(1002, 6, 699, 81), "keep a row behind the footer for tab lookup");
static_assert(!SkipOffscreenGearRow(1008, 1, -20, 81), "partially visible container row");
static_assert(!SkipOffscreenGearRow(1003, 29, 2562, 81), "keep scrollable stats");

// The text of a gear row: the string of its child "<menu>_item_name". Caller holds the SEH frame.
static void AddMenuRow(uintptr_t tile, int listIndex, int menuId) {
    if (g_menuRowsN >= kMenuRowsOut) {
        g_menuRowsAll = false;
        return;
    }
    uintptr_t c = *(volatile uintptr_t*)(tile + g_pdb.offTileChildren + g_pdb.offListHead);
    for (int guard = 0; IsValidUserPtr(c) && guard < 64; ++guard) {
        uintptr_t kid = *(volatile uintptr_t*)(c + g_pdb.offItemElem);
        c = *(volatile uintptr_t*)(c + g_pdb.offItemNext);
        if (!IsValidUserPtr(kid)) continue;
        char name[48];
        CopyGameStr(*(volatile uintptr_t*)(kid + g_pdb.offTileName), name, sizeof(name));
        size_t len = strlen(name);
        if (len < 10 || strcmp(name + len - 10, "_item_name") != 0) continue;
        uintptr_t it = *(volatile uintptr_t*)(kid + g_pdb.offTileTraits + g_pdb.offListHead);
        for (int g2 = 0; IsValidUserPtr(it) && g2 < 512; ++g2) {
            uintptr_t v = *(volatile uintptr_t*)(it + g_pdb.offItemElem);
            it = *(volatile uintptr_t*)(it + g_pdb.offItemNext);
            if (!IsValidUserPtr(v) || *(volatile uint16_t*)(v + g_pdb.offTvIndex) != kTrString) continue;
            MenuRowOut& r = g_menuRows[g_menuRowsN];
            CopyGameStr(*(volatile uintptr_t*)(v + g_pdb.offTvString), r.name, sizeof(r.name));
            r.listIndex = listIndex;
            r.menuId = menuId;
            if (r.name[0]) ++g_menuRowsN;
            return;
        }
    }
}

static bool SampleMenuTiles(int top, int* outVisited, int* outClass) {
    g_menuOutN = 0;
    g_menuRowsN = 0;
    g_menuRowsAll = true;
    g_menuCut = false;
    *outVisited = 0;
    *outClass = top;
    __try {
        uintptr_t exeBase = (uintptr_t)GetModuleHandleA(nullptr);
        uintptr_t arr = exeBase + (uintptr_t)g_pdb.rvaMenuList;
        uintptr_t base = *(volatile uintptr_t*)(arr + g_pdb.offArrBase);
        int maxN = (int)*(volatile uint16_t*)(arr + g_pdb.offArrMax);
        if (!IsValidUserPtr(base))
            return false;
        uintptr_t root = 0;
        if (top == 1) {
            for (int cls : kMainMenus) {
                int i = cls - 1001;
                if (i < 0 || i >= maxN) continue;
                uintptr_t r = *(volatile uintptr_t*)(base + (uintptr_t)i * sizeof(uintptr_t));
                if (IsValidUserPtr(r) && TileVisibleTrait(r) != 1.0f) {
                    root = r;
                    *outClass = cls;
                    break;
                }
            }
        } else {
            int idx = top - 1001;
            if (idx < 0 || idx >= maxN)
                return false;
            root = *(volatile uintptr_t*)(base + (uintptr_t)idx * sizeof(uintptr_t));
        }
        if (!IsValidUserPtr(root))
            return false;
        const bool dialog = *outClass == 1009;
        int topicPane = -1;
        DialogColor viewed = {};
        bool goodbye = false;
        int sp = 0;
        g_menuStack[sp++] = {root, -1, 0.0f, 0.0f, 0, 0};
        while (sp > 0 && *outVisited < kMenuVisits) {
            MenuStackEnt cur = g_menuStack[--sp];
            ++*outVisited;
            uintptr_t tile = cur.tile;
            float x = 0, y = 0, w = 0, h = 0, locus = 0, alpha = 1, vis = 0, id = 0, tgt = 0, li = -1;
            int hasAlpha = 0, hasId = 0, hasLi = 0;
            float user6 = 0, user10 = 0;
            DialogTraits traits = {};
            uintptr_t str = 0, icon = 0;
            uintptr_t it = *(volatile uintptr_t*)(tile + g_pdb.offTileTraits + g_pdb.offListHead);
            for (int guard = 0; IsValidUserPtr(it) && guard < 512; ++guard) {
                uintptr_t v = *(volatile uintptr_t*)(it + g_pdb.offItemElem);
                it = *(volatile uintptr_t*)(it + g_pdb.offItemNext);
                if (!IsValidUserPtr(v)) continue;
                int ti = (int)*(volatile uint16_t*)(v + g_pdb.offTvIndex);
                float fv = *(volatile float*)(v + g_pdb.offTvValue);
                if (dialog) traits.sample(ti, fv);
                if (!IsFiniteFloat(fv)) fv = 0.0f;
                switch (ti) {
                case kTrX: x = fv; break;
                case kTrY: y = fv; break;
                case kTrWidth: w = fv; break;
                case kTrHeight: h = fv; break;
                case kTrLocus: locus = fv; break;
                case kTrAlpha: alpha = fv; hasAlpha = 1; break;
                case kTrVisible: vis = fv; break;
                case kTrId: id = fv; hasId = 1; break;
                case kTrTarget: tgt = fv; break;
                case kTrListIndex: li = fv; hasLi = 1; break;
                case kTrString: str = *(volatile uintptr_t*)(v + g_pdb.offTvString); break;
                case kTrUser6: user6 = fv; break;
                case kTrUser10: user10 = fv; break;
                case kTrFilename: icon = *(volatile uintptr_t*)(v + g_pdb.offTvString); break;
                default: break;
                }
            }
            // Only `visible` = 1 hides a subtree. Alpha is not inherited (a text child sets its own alpha,
            // often 255 under a layout tile with alpha 0), so it is reported per tile and judged by the session.
            int hidden = cur.hidden || (vis == 1.0f);
            // Hundreds of invisible face sliders otherwise fill all the slots before
            // the visible name field. The visibility trait hides the entire subtree.
            if (g_turnVision && hidden)
                continue;
            if (g_turnVision && hasLi && IsGearRow(*outClass, li, id))
                AddMenuRow(tile, (int)li, (int)id);
            if (g_turnVision && hasLi && SkipOffscreenGearRow(*outClass, li, y + cur.oy, h))
                continue;
            int outIdx = cur.parentOut;
            char sbuf[320];
            // HUDMainMenu IDs 5 and 6 are the equipped item and selected spell icons.
            if (top == 1004 && (id == 5.0f || id == 6.0f))
                str = icon;
            CopyGameStr(str, sbuf, sizeof(sbuf));
            const bool told = sbuf[0] || (hasId && id > 0.0f);
            if (told && g_menuOutN >= kMenuTilesOut)
                g_menuCut = true;
            if (told && g_menuOutN < kMenuTilesOut) {
                MenuTileOut& o = g_menuOut[g_menuOutN];
                o.sourceTile = tile;
                o.parent = cur.parentOut;
                o.id = hasId ? (int)id : -1;
                o.listIndex = hasLi ? (int)li : -1;
                o.x = x + cur.ox;
                o.y = y + cur.oy;
                o.w = w;
                o.h = h;
                o.alpha = alpha;
                o.hasAlpha = hasAlpha;
                // InventoryMenu and MagicMenu set row user10 to 2 for worn/selected, 1 otherwise.
                o.equipped = user10 == 2.0f ? 1 : user10 == 1.0f ? 0 : -1;
                // The stock world map draws the icon from sprite row (user6 - 1).
                // A location may be a visible mouse target in either state.
                o.mapIconRow = user6 == 1.0f ? 1 : user6 == 2.0f ? 2 : 0;
                o.vis = hidden ? 0 : 1;
                o.visTrait = (int)vis;
                o.target = (tgt == 2.0f) ? 1 : 0;
                CopyGameStr(*(volatile uintptr_t*)(tile + g_pdb.offTileName), o.name, sizeof(o.name));
                o.topicIsNew = -1;
                if (dialog && o.vis) {
                    if (o.id == 1 && !strcmp(o.name, "dialog_topics_scroll_pane")) {
                        topicPane = g_menuOutN;
                        viewed = traits.viewed;
                    } else if (o.id == 3 && !strcmp(o.name, "dialog_goodbye")) {
                        goodbye = true;
                    } else if (topicPane >= 0 && o.parent == topicPane && o.listIndex >= 0 &&
                               o.id >= 101 && o.id - 101 == o.listIndex) {
                        o.topicIsNew = traits.topicIsNew(viewed);
                    }
                }
                memcpy(o.str, sbuf, sizeof(o.str));
                outIdx = g_menuOutN++;
            }
            float cox = cur.ox + (locus != 0.0f ? x : 0.0f);
            float coy = cur.oy + (locus != 0.0f ? y : 0.0f);
            // Push children in reverse so they are visited in list order.
            int nk = 0;
            uintptr_t c = *(volatile uintptr_t*)(tile + g_pdb.offTileChildren + g_pdb.offListHead);
            for (int guard = 0; IsValidUserPtr(c) && guard < kMenuKids; ++guard) {
                uintptr_t ct = *(volatile uintptr_t*)(c + g_pdb.offItemElem);
                c = *(volatile uintptr_t*)(c + g_pdb.offItemNext);
                if (IsValidUserPtr(ct)) g_menuKids[nk++] = ct;
            }
            if (IsValidUserPtr(c))
                g_menuCut = true, g_menuRowsAll = false;
            if (cur.depth < 24)
                for (int k = nk - 1; k >= 0; --k) {
                    if (sp >= kMenuStack) {
                        g_menuCut = true, g_menuRowsAll = false;
                        break;
                    }
                    g_menuStack[sp++] = {g_menuKids[k], outIdx, cox, coy, hidden, cur.depth + 1};
                }
        }
        if (sp > 0)
            g_menuCut = true, g_menuRowsAll = false;
        // Choices reuse the topic template but hide Goodbye, which can follow the list.
        if (dialog && !goodbye)
            for (int i = 0; i < g_menuOutN; ++i)
                g_menuOut[i].topicIsNew = -1;
        return true;
    } __except (EXCEPTION_EXECUTE_HANDLER) {
        g_menuOutN = 0;
        return false;
    }
}

static void TurnAddJsonStr(const char* s) {
    char buf[700];
    int o = 0;
    buf[o++] = '"';
    for (const unsigned char* p = (const unsigned char*)s; *p && o < (int)sizeof(buf) - 8; ++p) {
        unsigned char c = *p;
        if (c == '"' || c == '\\') { buf[o++] = '\\'; buf[o++] = (char)c; }
        else if (c == '\n') { buf[o++] = '\\'; buf[o++] = 'n'; }
        else if (c < 0x20 || c >= 0x7F) o += _snprintf_s(buf + o, sizeof(buf) - (size_t)o, _TRUNCATE, "\\u%04x", c);
        else buf[o++] = (char)c;
    }
    buf[o++] = '"';
    buf[o] = '\0';
    TurnObsAdd("%s", buf);
}

// General subtitles and transient notices can come and go entirely within a
// walk or wait. Keep their order between physical turns. Only read visible
// text from HUDSubtitleMenu and destination/lock text from HUDInfoMenu.
// The compass and private quest data never feed these fields.
static char g_hudNow[2][320] = {};
static char g_hudSince[12][320] = {};
static int g_hudSinceN = 0;

static bool VisibleHudText(const MenuTileOut& o) {
    return o.vis && (!o.hasAlpha || o.alpha > 0) && o.str[strspn(o.str, " \r\n\t")];
}

static void SampleTurnHud(const TurnSample& t) {
    if (!g_pdb.rvaMenuList || !g_pdb.offTileTraits || !g_pdb.offTileChildren)
        return;
    int visited = 0, cls = 0;
    const char* lines[2] = {"", ""};
    if (t.imOk && t.im.hasIm && (t.im.mode == 1 || t.im.mode == 2) &&
        SampleMenuTiles(1010, &visited, &cls)) {
        for (int i = 0; i < g_menuOutN; ++i) {
            const MenuTileOut& o = g_menuOut[i];
            if (((o.id == 1 && t.im.mode == 1) || o.id == 2) && VisibleHudText(o))
                lines[o.id - 1] = o.str;
        }
    }
    for (int i = 0; i < 2; ++i) {
        if (strcmp(g_hudNow[i], lines[i]) == 0)
            continue;
        strcpy_s(g_hudNow[i], lines[i]);
        if (*lines[i] && g_hudSinceN < (int)_countof(g_hudSince))
            strcpy_s(g_hudSince[g_hudSinceN++], sizeof(g_hudSince[0]), lines[i]);
    }
}

// hud_reticle.xml marks criminal interactions with a red crosshair (user1).
// Unknown or hidden controls cannot establish permission to take an item.
static int ReticleCrimeWarning() {
    if (!g_pdb.rvaInterfaceMgr || !g_pdb.offImReticle || !g_pdb.offTileName ||
        !g_pdb.offTileTraits || !g_pdb.offTileChildren) return -1;
    __try {
        uintptr_t base = (uintptr_t)GetModuleHandleA(nullptr);
        uintptr_t im = *(volatile uintptr_t*)(base + (uintptr_t)g_pdb.rvaInterfaceMgr);
        if (!IsValidUserPtr(im)) return -1;
        uintptr_t tile = *(volatile uintptr_t*)(im + g_pdb.offImReticle);
        if (!IsValidUserPtr(tile) || TileVisibleTrait(tile) == 1.0f) return -1;
        char name[64];
        CopyGameStr(*(volatile uintptr_t*)(tile + g_pdb.offTileName), name, sizeof(name));
        if (_stricmp(name, "HUDReticle") == 0) {
            // The sneak eye is a sibling and may be first in the list.
            uintptr_t child = *(volatile uintptr_t*)(tile + g_pdb.offTileChildren + g_pdb.offListHead);
            for (int i = 0; IsValidUserPtr(child) && i < 32; ++i) {
                tile = *(volatile uintptr_t*)(child + g_pdb.offItemElem);
                child = *(volatile uintptr_t*)(child + g_pdb.offItemNext);
                if (!IsValidUserPtr(tile)) continue;
                CopyGameStr(*(volatile uintptr_t*)(tile + g_pdb.offTileName), name, sizeof(name));
                if (_stricmp(name, "hudreticle_reticle") == 0) break;
            }
        }
        if (_stricmp(name, "hudreticle_reticle") != 0 || TileVisibleTrait(tile) == 1.0f) return -1;
        uintptr_t it = *(volatile uintptr_t*)(tile + g_pdb.offTileTraits + g_pdb.offListHead);
        for (int guard = 0; IsValidUserPtr(it) && guard < 512; ++guard) {
            uintptr_t v = *(volatile uintptr_t*)(it + g_pdb.offItemElem);
            it = *(volatile uintptr_t*)(it + g_pdb.offItemNext);
            if (!IsValidUserPtr(v) || *(volatile uint16_t*)(v + g_pdb.offTvIndex) != kTrUser1) continue;
            float value = *(volatile float*)(v + g_pdb.offTvValue);
            return value == 2.0f ? 1 : value == 1.0f ? 0 : -1;
        }
    } __except (EXCEPTION_EXECUTE_HANDLER) {
        return -1;
    }
    return -1;
}

static void TurnAddHud(const TurnSample& t) {
    if (t.valid && t.im.mode == 1 && t.im.hasTarget && t.im.targetPtrValid) {
        int crime = ReticleCrimeWarning();
        if (crime >= 0) TurnObsAdd(",\"crime_warning\":%s", crime ? "true" : "false");
    }
    TurnObsAdd(",\"hud_since\":[");
    for (int i = 0; i < g_hudSinceN; ++i) {
        if (i) TurnObsAdd(",");
        TurnAddJsonStr(g_hudSince[i]);
    }
    TurnObsAdd("],\"hud\":[");
    int n = 0, visited = 0, cls = 0;
    for (const auto& line : g_hudNow) {
        if (!line[0]) continue;
        if (n++) TurnObsAdd(",");
        TurnAddJsonStr(line);
    }
    if (t.valid && t.im.mode == 1 && g_pdb.rvaMenuList && g_pdb.offTileTraits &&
        g_pdb.offTileChildren && SampleMenuTiles(1005, &visited, &cls)) {
        for (int i = 0; i < g_menuOutN; ++i) {
            const MenuTileOut& o = g_menuOut[i];
            if ((o.id != 9 && o.id != 10) || !VisibleHudText(o)) continue;
            if (n++) TurnObsAdd(",");
            TurnAddJsonStr(o.str);
        }
    }
    TurnObsAdd("]");
    if (t.valid && g_pdb.rvaMenuList && g_pdb.offTileTraits && g_pdb.offTileChildren &&
        SampleMenuTiles(1004, &visited, &cls)) {
        for (int i = 0; i < g_menuOutN; ++i) {
            const MenuTileOut& o = g_menuOut[i];
            if ((o.id != 5 && o.id != 6) || !o.str[0]) continue;
            TurnObsAdd(o.id == 5 ? ",\"equipment_icon\":" : ",\"spell_icon\":");
            TurnAddJsonStr(o.str);
        }
        bool targets = false;
        for (int i = 0; i < g_menuOutN; ++i) {
            const MenuTileOut& o = g_menuOut[i];
            if (!o.target || !o.vis || o.id < 9 || o.id > 12) continue;
            if (!targets) {
                TurnObsAdd(",\"hud_targets\":[");
                targets = true;
            } else {
                TurnObsAdd(",");
            }
            TurnObsAdd("{\"id\":%d,\"name\":", o.id);
            TurnAddJsonStr(o.name);
            TurnObsAdd(",\"x\":%.1f,\"y\":%.1f,\"w\":%.1f,\"h\":%.1f}",
                       (double)o.x, (double)o.y, (double)o.w, (double)o.h);
        }
        if (targets)
            TurnObsAdd("]");
    }
}

static constexpr int kPersuasionMenu = 1034;
static constexpr int kPersuasionPlaying = 2;

static bool PersuasionLayoutReady() {
    const auto& p = g_persuasion;
    auto fits = [](uint32_t off, uint32_t width, uint32_t size) { return off <= size && width <= size - off; };
    return p.tileMenu < 1024 && p.menuSize <= 4096 && p.wedgeSize <= 256 &&
           fits(p.menuRoot, sizeof(uintptr_t), p.menuSize) && fits(p.menuClass, 4, p.menuSize) &&
           fits(p.state, 4, p.menuSize) && fits(p.disposition, 4, p.menuSize) &&
           fits(p.dispositionTile, sizeof(uintptr_t), p.menuSize) &&
           fits(p.wedges, 4 * p.wedgeSize, p.menuSize) && p.wedgesEnd == p.wedges + 4 * p.wedgeSize &&
           fits(p.reaction, 4, p.wedgeSize) && fits(p.action, 4, p.wedgeSize) &&
           fits(p.sizePct, 4, p.wedgeSize) && fits(p.picked, 1, p.wedgeSize) &&
           fits(p.dimmer, sizeof(uintptr_t), p.wedgeSize);
}

static void TurnAddPersuasionWheel() {
    if (!PersuasionLayoutReady() || g_turnObsLen >= (int)sizeof(g_turnObsBuf) - 512)
        return;
    struct Wedge { int action, reaction, sizePct; bool picked; };
    Wedge wedges[4] = {};
    int disposition = 0, roundStart = 0;
    const auto& p = g_persuasion;
    __try {
        uintptr_t arr = (uintptr_t)GetModuleHandleA(nullptr) + (uintptr_t)g_pdb.rvaMenuList;
        uintptr_t base = *(volatile uintptr_t*)(arr + g_pdb.offArrBase);
        constexpr int index = kPersuasionMenu - 1001;
        if (!IsValidUserPtr(base) || *(volatile uint16_t*)(arr + g_pdb.offArrMax) <= index)
            return;
        uintptr_t root = *(volatile uintptr_t*)(base + index * sizeof(uintptr_t));
        if (!IsValidUserPtr(root) || TileVisibleTrait(root) == 1.0f)
            return;
        uintptr_t menu = *(volatile uintptr_t*)(root + p.tileMenu);
        if (!IsValidUserPtr(menu) || *(volatile uintptr_t*)(menu + p.menuRoot) != root ||
            *(volatile int32_t*)(menu + p.menuClass) != kPersuasionMenu ||
            *(volatile int32_t*)(menu + p.state) != kPersuasionPlaying)
            return;

        // This field is the round baseline. The live center includes the player's choices.
        roundStart = *(volatile int32_t*)(menu + p.disposition);
        if (roundStart < 0 || roundStart > 100)
            return;
        uintptr_t center = *(volatile uintptr_t*)(menu + p.dispositionTile);
        int centers = 0, images = 0;
        for (int i = 0; i < g_menuOutN; ++i) {
            const MenuTileOut& tile = g_menuOut[i];
            if (!tile.vis || (tile.hasAlpha && tile.alpha <= 0.0f))
                continue;
            if (strcmp(tile.name, "persuasion_disposition_text") == 0) {
                char* tail = nullptr;
                long shown = strtol(tile.str, &tail, 10);
                if (tile.sourceTile != center || tail == tile.str || *tail || shown < 0 || shown > 100)
                    return;
                disposition = (int)shown;
                ++centers;
            }
            if (strcmp(tile.name, "Gradient_image") == 0 && tile.target)
                ++images;
        }
        if (centers != 1 || images != 1 || disposition < 0 || disposition > 100)
            return;

        unsigned slots = 0, reactions = 0, actions = 0, sizes = 0;
        for (int i = 0; i < 4; ++i) {
            uintptr_t entry = menu + p.wedges + i * p.wedgeSize;
            uintptr_t dimmer = *(volatile uintptr_t*)(entry + p.dimmer);
            if (!IsValidUserPtr(dimmer))
                return;
            char name[16];
            CopyGameStr(*(volatile uintptr_t*)(dimmer + g_pdb.offTileName), name, sizeof(name));
            if (strncmp(name, "Dimmer_", 7) != 0 || name[7] < '1' || name[7] > '4' || name[8])
                return;
            int slot = name[7] - '1';
            int action = *(volatile int32_t*)(entry + p.action);
            int reaction = *(volatile int32_t*)(entry + p.reaction);
            int size = *(volatile int32_t*)(entry + p.sizePct);
            uint8_t picked = *(volatile uint8_t*)(entry + p.picked);
            if (action < 0 || action > 3 || reaction < 1 || reaction > 4 ||
                size < 25 || size > 100 || size % 25 != 0 || picked > 1)
                return;
            slots |= 1u << slot;
            actions |= 1u << action;
            reactions |= 1u << (reaction - 1);
            sizes |= 1u << (size / 25 - 1);
            wedges[slot] = {action, reaction, size, picked != 0};
        }
        if (slots != 15 || actions != 15 || reactions != 15 || sizes != 15)
            return;
    } __except (EXCEPTION_EXECUTE_HANDLER) {
        return;
    }
    TurnObsAdd(",\"persuasion_wheel\":{\"disposition\":%d,\"round_start\":%d,\"wedges\":[",
               disposition, roundStart);
    for (int i = 0; i < 4; ++i) {
        const Wedge& w = wedges[i];
        TurnObsAdd("%s{\"quadrant\":%d,\"action\":%d,\"reaction\":%d,\"size_pct\":%d,\"picked\":%s}",
                   i ? "," : "", i + 1, w.action, w.reaction, w.sizePct, w.picked ? "true" : "false");
    }
    TurnObsAdd("]}");
}

static void TurnAddMenu(const TurnSample& t) {
    if (!g_pdb.rvaMenuList || !g_pdb.offTileTraits || !g_pdb.offTileChildren || !t.im.hasIm)
        return;
    if (g_pdb.offImCursorReal) {
        float cx = 0, cz = 0;
        bool ok = false;
        __try {
            uintptr_t exeBase = (uintptr_t)GetModuleHandleA(nullptr);
            uintptr_t im = *(volatile uintptr_t*)(exeBase + (uintptr_t)g_pdb.rvaInterfaceMgr);
            if (IsValidUserPtr(im)) {
                cx = *(volatile float*)(im + g_pdb.offImCursorReal + 0);
                cz = *(volatile float*)(im + g_pdb.offImCursorReal + 8);
                ok = IsFiniteFloat(cx) && IsFiniteFloat(cz);
            }
        } __except (EXCEPTION_EXECUTE_HANDLER) {
            ok = false;
        }
        if (ok)
            TurnObsAdd(",\"cursor\":[%.1f,%.1f]", (double)cx, (double)cz);
    }
    if (t.im.mode == 1 || t.im.top == 0 || t.im.top == 1007)
        return;
    int visited = 0, menuClass = 0;
    bool ok = SampleMenuTiles(t.im.top, &visited, &menuClass);
    TurnObsAdd(",\"menu_class\":%d,\"menu_tiles_ok\":%d,\"menu_tiles_visited\":%d,\"menu_tiles\":[", menuClass,
               ok ? 1 : 0, visited);
    for (int i = 0; ok && i < g_menuOutN; ++i) {
        if (g_turnObsLen >= (int)sizeof(g_turnObsBuf) - 65536) {  // the rows and the pack still follow
            g_menuCut = true;
            break;
        }
        const MenuTileOut& o = g_menuOut[i];
        TurnObsAdd("%s{\"i\":%d,\"p\":%d,\"n\":", i ? "," : "", i, o.parent);
        TurnAddJsonStr(o.name);
        TurnObsAdd(",\"id\":%d,\"li\":%d,\"x\":%.1f,\"y\":%.1f,\"w\":%.1f,\"h\":%.1f,\"v\":%d,\"vt\":%d,\"tg\":%d",
                   o.id, o.listIndex, (double)o.x, (double)o.y, (double)o.w, (double)o.h, o.vis, o.visTrait,
                   o.target);
        if (o.hasAlpha)
            TurnObsAdd(",\"a\":%.0f", (double)o.alpha);
        if (g_turnVision && (menuClass == 1002 || menuClass == 1022) && o.id > 0 && o.equipped >= 0)
            TurnObsAdd(",\"equipped\":%s", o.equipped ? "true" : "false");
        if (g_turnVision && menuClass == 1023 && o.id == 43 && o.target && o.mapIconRow)
            TurnObsAdd(",\"map_icon_row\":%d", o.mapIconRow);
        if (menuClass == 1009 && o.topicIsNew >= 0)
            TurnObsAdd(",\"topic_is_new\":%s", o.topicIsNew ? "true" : "false");
        if (o.str[0]) {
            TurnObsAdd(",\"s\":");
            TurnAddJsonStr(o.str);
        }
        TurnObsAdd("}");
    }
    TurnObsAdd("]");
    if (g_turnVision && g_menuCut)
        TurnObsAdd(",\"menu_cut\":true");
    // Present, even when empty, on every shim that takes `mouse_wheel`.
    if (g_turnVision && ok && IsGearList(menuClass)) {
        bool all = g_menuRowsAll;
        TurnObsAdd(",\"menu_rows\":[");
        for (int i = 0; i < g_menuRowsN; ++i) {
            if (g_turnObsLen >= (int)sizeof(g_turnObsBuf) - 32768) {  // the pack itself still follows
                all = false;
                break;
            }
            TurnObsAdd("%s[%d,%d,", i ? "," : "", g_menuRows[i].listIndex, g_menuRows[i].menuId);
            TurnAddJsonStr(g_menuRows[i].name);
            TurnObsAdd("]");
        }
        TurnObsAdd("],\"menu_rows_all\":%s", all ? "true" : "false");
    }
    if (g_turnVision && ok && menuClass == kPersuasionMenu)
        TurnAddPersuasionWheel();
}

static void TurnWriteObs(const TurnSample& t) {
    g_turnObsLen = 0;
#define add TurnObsAdd
    LONG64 world = g_frame - g_worldAnchorFrame;
    add("{\"v\":1,\"seq\":%lld,\"frame\":%lld,\"world_frame\":%lld,\"stop_reason\":\"%s%s\",\"frames_run\":%d,"
        "\"settle_frames\":%d",
        (long long)g_turnSeq, (long long)g_frame, (long long)world, g_turnStopReason,
        g_turnSettleTimeout ? "+settle_timeout" : "", g_turnGap + g_turnFramesRun, g_turnSettle);
    if (g_flowClock)
        add(",\"gap_frames\":%d,\"held\":%d", g_turnGap, g_turnState == TS_HOLD ? 1 : 0);
    if (t.im.hasIm)
        add(",\"mode\":%d,\"fade_lock\":%d,\"top_menu\":%d", t.im.mode, t.im.fade ? 1 : 0, t.im.top);
    if (ReadControlsOff())
        add(",\"controls_off\":1");
    if (t.s.hasCell)
        add(",\"cell_id\":\"0x%08X\",\"cflags\":%u", (unsigned)t.s.cellId, (unsigned)t.s.cflags);
    if (t.s.hasGameHour && t.s.gameHour >= 0.f && t.s.gameHour < 24.f)
        add(",\"game_hour\":%.7f", (double)t.s.gameHour);
    if (t.s.hasPlayer)
        add(",\"pos\":[%.4f,%.4f,%.4f],\"rot\":[%.6f,%.6f]", (double)t.s.pos[0], (double)t.s.pos[1],
            (double)t.s.pos[2], (double)t.s.rot[0], (double)t.s.rot[1]);
    if (t.im.hasIm && t.im.targetPtrValid) {
        if (TurnTargetId(t) == 0) {
            add(",\"target\":null");
        } else if (t.im.hasBase) {
            add(",\"target\":{\"ref\":\"0x%08X\",\"base\":\"0x%08X\",\"form_type\":%d}", (unsigned)t.im.ref,
                (unsigned)t.im.base, t.im.formType);
        } else {
            add(",\"target\":{\"ref\":\"0x%08X\"}", (unsigned)t.im.ref);
        }
    }
    if (t.s.hasHp)
        add(",\"hp\":%.3f", (double)t.s.hp);
    if (t.s.hasMp)
        add(",\"mp\":%.3f", (double)t.s.mp);
    if (t.s.hasFatigue)
        add(",\"fatigue\":%.3f", (double)t.s.fatigue);
    TurnAddNearby(t);
    TurnAddMarkers(t);
    TurnAddActiveQuests(t);
    TurnAddBody(t);
    TurnAddWatch(t);
    if (g_turnVision)
        TurnAddHud(t);
    TurnAddMenu(t);
    if (g_turnVision)
        TurnAddPossessions(t);
    if (g_introSkipSeq == g_turnSeq)
        add(",\"opening_skip_requested\":true");
    if (g_turnObsLen >= (int)sizeof(g_turnObsBuf) - 512)
        add(",\"obs_truncated\":1");
    add(",\"buttons\":%u", (unsigned)g_mouseBtnMask);   // SDL: 1 left, 4 right. What is down now
    add(",\"delivered\":{\"key_down\":%lld,\"key_up\":%lld,\"mouse_dx\":%lld,\"mouse_dy\":%lld,\"btn_down\":%lld,"
        "\"btn_up\":%lld,\"forced_release\":%lld}",
        (long long)g_turnDel.keyDown, (long long)g_turnDel.keyUp, (long long)g_turnDel.mouseDx,
        (long long)g_turnDel.mouseDy, (long long)g_turnDel.btnDown, (long long)g_turnDel.btnUp,
        (long long)g_turnDel.forcedRelease);
    if (g_turnNoBmp)
        add(",\"capture\":{\"file\":\"\",\"ok\":0,\"shm\":1}");
    else
        add(",\"capture\":{\"file\":\"frame_%06lld.bmp\",\"ok\":%d}", (long long)g_turnSeq, vkcap::g_turnShotOk);
    add(",\"valid\":{\"player\":%s,\"cell\":%s,\"im\":%s,\"target\":%s}}\n",
        (t.podOk && t.s.hasPlayer) ? "true" : "false", (t.podOk && t.s.hasCell) ? "true" : "false",
        (t.imOk && t.im.hasIm) ? "true" : "false", (t.imOk && t.im.targetPtrValid) ? "true" : "false");
#undef add
    char name[64];
    _snprintf_s(name, sizeof(name), _TRUNCATE, "obs_%06lld.json", (long long)g_turnSeq);
    if (g_turnObsLen <= 0 || !TurnWriteFile(name, g_turnObsBuf, (size_t)g_turnObsLen, !g_flowClock))
        ShimLog("TURN f=%lld obs write FAILED seq=%lld", (long long)g_frame, (long long)g_turnSeq);
    else if (g_turnObsEvent)
        SetEvent(g_turnObsEvent);
}

// Parse act_<seq>.txt. Returns 1 when the turn's events were appended, 0 when the file is incomplete
// (no `end` line yet), -1 when it is rejected (why), -2 when it names another turn (ignored).
static int TurnParseAct(const char* path, LONG64 rel, int* outFrames, bool* outStopOnTarget, int* outEvents,
                        char* why, size_t whyN) {
    HANDLE h = CreateFileA(path, GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE, nullptr,
                           OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE)
        return 0;
    static char text[65536];
    DWORD rd = 0;
    BOOL ok = ReadFile(h, text, sizeof(text) - 1, &rd, nullptr);
    CloseHandle(h);
    if (!ok)
        return 0;
    text[rd] = '\0';
    // Pass 1: header lines and the `end` marker.
    LONG64 turn = -1;
    long frames = -1;
    long sot = 0;
    long keep = 0, hold = 1, shot = 1, pace = 1, grace = -1, deductCarry = 0;
    bool sawGrace = false;
    int carry[8] = {}, carryN = 0;
    bool haveEnd = false;
    static char line[1024];
    for (const char* p = text; *p;) {
        const char* eol = strchr(p, '\n');
        size_t len = eol ? (size_t)(eol - p) : strlen(p);
        size_t cl = len < sizeof(line) - 1 ? len : sizeof(line) - 1;
        memcpy(line, p, cl);
        line[cl] = '\0';
        while (cl > 0 && (line[cl - 1] == '\r' || line[cl - 1] == ' ' || line[cl - 1] == '\t'))
            line[--cl] = '\0';
        const char* q = line;
        while (*q == ' ' || *q == '\t') ++q;
        if (strcmp(q, "end") == 0)
            haveEnd = true;
        else if (strncmp(q, "turn ", 5) == 0)
            turn = _strtoi64(q + 5, nullptr, 10);
        else if (strncmp(q, "frames ", 7) == 0)
            frames = strtol(q + 7, nullptr, 10);
        else if (strncmp(q, "stop_on_target ", 15) == 0)
            sot = strtol(q + 15, nullptr, 10);
        else if (strncmp(q, "keep_buttons ", 13) == 0)
            keep = strtol(q + 13, nullptr, 10);
        else if (strncmp(q, "hold ", 5) == 0)
            hold = strtol(q + 5, nullptr, 10);
        else if (strncmp(q, "shot ", 5) == 0)
            shot = strtol(q + 5, nullptr, 10);
        else if (strncmp(q, "pace ", 5) == 0)
            pace = strtol(q + 5, nullptr, 10);
        else if (strncmp(q, "grace ", 6) == 0) {
            grace = strtol(q + 6, nullptr, 10);
            sawGrace = true;
        } else if (strncmp(q, "deduct_carry ", 13) == 0) {
            deductCarry = strtol(q + 13, nullptr, 10);
        } else if (strncmp(q, "carry ", 6) == 0) {
            for (char* c = line + (q - line) + 6; *c && carryN < 8;) {
                char* e = nullptr;
                long dik = strtol(c, &e, 0);
                if (e == c)
                    break;
                carry[carryN++] = (int)(dik & 0xFF);
                c = e;
            }
        }
        p = eol ? eol + 1 : p + len;
    }
    if (!haveEnd)
        return 0;
    if (turn != g_turnSeq) {
        _snprintf_s(why, whyN, _TRUNCATE, "turn %lld != seq %lld", (long long)turn, (long long)g_turnSeq);
        return -2;
    }
    if (frames < 1 || frames > kTurnMaxFrames) {
        _snprintf_s(why, whyN, _TRUNCATE, "frames %ld outside 1..%d", frames, kTurnMaxFrames);
        return -1;
    }
    if (pace < 1 || pace > kFlowPaceMax) {
        _snprintf_s(why, whyN, _TRUNCATE, "pace %ld outside 1..%ld", pace, kFlowPaceMax);
        return -1;
    }
    if (sawGrace && (grace < 1 || grace > 120)) {
        _snprintf_s(why, whyN, _TRUNCATE, "grace %ld outside 1..120", grace);
        return -1;
    }
    if (deductCarry != 0 && deductCarry != 1) {
        _snprintf_s(why, whyN, _TRUNCATE, "deduct_carry %ld outside 0..1", deductCarry);
        return -1;
    }
    // Pass 2: input lines through the script parser, turn verbs only; roll back on any rejection.
    int saved = g_numEvents;
    for (const char* p = text; *p;) {
        const char* eol = strchr(p, '\n');
        size_t len = eol ? (size_t)(eol - p) : strlen(p);
        size_t cl = len < sizeof(line) - 1 ? len : sizeof(line) - 1;
        memcpy(line, p, cl);
        line[cl] = '\0';
        p = eol ? eol + 1 : p + len;
        LONG64 off = -1;
        int r = ParseScriptLine(line, rel, true, &off);
        if (r == 0)
            continue;
        if (r < 0) {
            g_numEvents = saved;
            _snprintf_s(why, whyN, _TRUNCATE, "verb not allowed: %.60s", line);
            return -1;
        }
        if (off < 0 || off >= frames) {
            g_numEvents = saved;
            _snprintf_s(why, whyN, _TRUNCATE, "offset %lld outside 0..%ld", (long long)off, frames - 1);
            return -1;
        }
    }
    if (deductCarry == 1 && hold == 0 && carryN == 0 && g_turnCarriedFwdFrames > 0) {
        LONG64 walkOff = -1;
        for (int i = saved; i < g_numEvents; ++i) {
            const ScriptEv& ev = g_events[i];
            if (ev.type == EV_KEY_UP && (ev.a & 0xFF) == 0x11 && ev.frame > rel) {
                walkOff = ev.frame - rel;
                break;
            }
        }
        if (walkOff > 0) {
            int shift = g_turnCarriedFwdFrames < (int)walkOff ? g_turnCarriedFwdFrames : (int)walkOff;
            for (int i = saved; i < g_numEvents; ++i) {
                ScriptEv& ev = g_events[i];
                int dik = ev.a & 0xFF;
                if (ev.type == EV_KEY_UP && (dik == 0x11 || dik == 0x2A) && ev.frame >= rel + shift)
                    ev.frame -= shift;
            }
            if (shift == (int)walkOff) {
                int dst = saved;
                for (int i = saved; i < g_numEvents; ++i) {
                    const ScriptEv& ev = g_events[i];
                    int dik = ev.a & 0xFF;
                    if (ev.type == EV_KEY_DOWN && ev.frame == rel && (dik == 0x11 || dik == 0x2A))
                        continue;
                    g_events[dst++] = ev;
                }
                g_numEvents = dst;
            }
            LONG64 maxOff = 0;
            for (int i = saved; i < g_numEvents; ++i) {
                LONG64 off = g_events[i].frame - rel;
                if (off > maxOff)
                    maxOff = off;
            }
            long nextFrames = (long)((frames - shift) > (maxOff + 1) ? (frames - shift) : (maxOff + 1));
            frames = nextFrames < 1 ? 1 : nextFrames;
        }
    }
    // Stable insertion sort of this turn's events by frame (the earlier ones have all fired).
    for (int i = g_evCursor + 1; i < g_numEvents; ++i) {
        ScriptEv x = g_events[i];
        int j = i - 1;
        while (j >= g_evCursor && g_events[j].frame > x.frame) {
            g_events[j + 1] = g_events[j];
            --j;
        }
        g_events[j + 1] = x;
    }
    *outFrames = (int)frames;
    *outStopOnTarget = sot != 0;
    g_turnKeepBtns = (int)(keep & 0x1F);
    g_turnHoldNext = hold != 0 || !g_flow || (g_turnNewGame && !g_turnEnteredWorld);
    g_turnShotNext = !g_turnNoBmp && (shot != 0 || g_turnHoldNext);
    g_turnPaceNext = pace;
    g_turnGraceNext = sawGrace ? (int)grace : -1;
    g_turnCarriedFwdFrames = 0;
    g_turnCarryNextN = g_turnHoldNext ? 0 : carryN;
    memcpy(g_turnCarryNext, carry, sizeof(carry));
    *outEvents = g_numEvents - saved;
    return 1;
}

// The keys still down from the turn before: one that this turn presses at once just stays down, the rest go up.
static void TurnTakeOverKeys(LONG64 rel) {
    int left[8], n = 0;
    for (int i = 0; i < g_turnCarryN; ++i) {
        bool again = false;
        for (int e = g_evCursor; e < g_numEvents && g_events[e].frame <= rel; ++e) {
            if (g_events[e].type == EV_KEY_DOWN && (g_events[e].a & 0xFF) == g_turnCarry[i]) {
                again = true;
                for (int k = e; k + 1 < g_numEvents; ++k)
                    g_events[k] = g_events[k + 1];
                --g_numEvents;
                break;
            }
        }
        if (!again)
            left[n++] = g_turnCarry[i];
    }
    g_turnCarryN = 0;
    for (int i = 0; i < n; ++i) {   // released in this same frame, before the turn's own events
        AddEvent(rel, EV_KEY_UP, left[i], 0);
        ScriptEv up = g_events[g_numEvents - 1];
        for (int k = g_numEvents - 1; k > g_evCursor; --k)
            g_events[k] = g_events[k - 1];
        g_events[g_evCursor] = up;
    }
}

static void TurnStart(const TurnSample& t, LONG64 rel, int frames, int events, bool sot, ULONGLONG waitedMs) {
    TurnTakeOverKeys(rel);
    g_turnDel = {};
    g_hudSinceN = 0;
    g_turnBudget = frames;
    g_turnFramesRun = 0;
    g_turnSettle = 0;
    g_turnSettleTimeout = false;
    g_turnStopOnTarget = sot;
    g_turnStartMode = t.im.mode;
    g_turnStartMenu = t.im.top;
    g_turnStartCell = t.s.cellId;
    g_turnStartTarget = TurnTargetId(t);
    vkcap::g_turnShotOk = -1;
    ShimLog("TURN start seq=%lld f=%lld rel=%lld frames=%d events=%d stop_on_target=%d held_ms=%llu gap=%d",
            (long long)g_turnSeq, (long long)g_frame, (long long)rel, frames, events, (int)sot,
            (unsigned long long)waitedMs, g_turnGap);
    ++g_turnSeq;
    g_turnState = TS_RUN;
}

// An act file that does not fit: set it aside, and tell the harness when it was meant for this turn.
static void TurnRefuse(const char* actPath, int r, const char* why) {
    ShimLog("TURN %s act seq=%lld: %s", r == -2 ? "ignored" : "rejected", (long long)g_turnSeq, why);
    char moved[MAX_PATH];
    _snprintf_s(moved, sizeof(moved), _TRUNCATE, "%s.%s", actPath, r == -2 ? "ignored" : "rejected");
    MoveFileExA(actPath, moved, MOVEFILE_REPLACE_EXISTING);
    if (r == -1) {
        char buf[320];
        int n = _snprintf_s(buf, sizeof(buf), _TRUNCATE, "{\"v\":1,\"seq\":%lld,\"error\":\"%s\"}\n",
                            (long long)g_turnSeq, why);
        char rej[64];
        _snprintf_s(rej, sizeof(rej), _TRUNCATE, "reject_%06lld.json", (long long)g_turnSeq);
        if (n > 0)
            TurnWriteFile(rej, buf, (size_t)n);
    }
}

// Try to consume act_<seq>.txt in flow mode. Returns true when the next turn started immediately.
static bool TurnTryStartFlowAct(const TurnSample& t, ULONGLONG t0) {
    char actName[64], actPath[MAX_PATH];
    _snprintf_s(actName, sizeof(actName), _TRUNCATE, "act_%06lld.txt", (long long)g_turnSeq);
    TurnPath(actPath, sizeof(actPath), actName);
    if (GetFileAttributesA(actPath) == INVALID_FILE_ATTRIBUTES)
        return false;
    int frames = 0, events = 0;
    bool sot = false;
    char why[160] = {};
    LONG64 rel = ScriptRelFrame();
    int r = TurnParseAct(actPath, rel, &frames, &sot, &events, why, sizeof(why));
    if (r == 1) {
        g_flowGapSum += g_turnGap;
        if (g_turnGap == 0)
            ++g_flowZeroGapN;
        TurnStart(t, rel, frames, events, sot, GetTickCount64() - t0);
        FlowSetPace(g_turnPaceNext);
        return true;
    }
    if (r < 0)
        TurnRefuse(actPath, r, why);
    return false;
}

// Real time, at the end of a turn: write what is seen and wait briefly inline for zero-gap next act.
static void TurnReport(const TurnSample& t) {
    if (g_turnActEvent)
        WaitForSingleObject(g_turnActEvent, 0);
    LARGE_INTEGER a, b;
    g_realQPC(&a);
    TurnWriteObs(t);
    g_realQPC(&b);
    LONG64 us = (b.QuadPart - a.QuadPart) * 1000000LL / g_realQpf;
    g_flowObsUsSum += us;
    if (us > g_flowObsUsMax)
        g_flowObsUsMax = us;
    if (++g_flowObsN % 500 == 0) {
        ShimLog("TURN flow f=%lld turns=%lld obs_avg_us=%lld obs_max_us=%lld gap_avg=%.2f zero_gap=%lld",
                (long long)g_frame, (long long)g_flowObsN, (long long)(g_flowObsUsSum / 500),
                (long long)g_flowObsUsMax, (double)g_flowGapSum / 500.0, (long long)g_flowZeroGapN);
        g_flowObsUsSum = g_flowObsUsMax = g_flowGapSum = g_flowZeroGapN = 0;
    }
    g_turnGap = 0;
    g_turnCarriedFwdFrames = 0;
    g_turnGraceActive = (g_turnGraceNext >= 1) ? g_turnGraceNext : g_flowGraceFrames;
    g_turnFlowT0 = GetTickCount64();
    const bool safeCarry = t.valid && t.im.hasIm && t.im.mode == 1 && t.im.top != 1007;
    if (!safeCarry)
        TurnDropCarry();
    DWORD waitMs = (g_flowPace > 1) ? (DWORD)(g_flowInlineWaitMs > 2 ? 2 : g_flowInlineWaitMs)
                                    : (DWORD)g_flowInlineWaitMs;
    if (waitMs > 0) {
        if (TurnTryStartFlowAct(t, g_turnFlowT0))
            return;
        if (g_turnActEvent && WaitForSingleObject(g_turnActEvent, waitMs) == WAIT_OBJECT_0
            && TurnTryStartFlowAct(t, g_turnFlowT0))
            return;
    }
    g_turnCarriedFwdFrames = TurnCarriesDik(0x11) ? 1 : 0;
    g_turnState = TS_FLOW;
}

// Real time, each frame between two turns: take the next act the moment it is there.
static void TurnFlow(const TurnSample& t) {
    ULONGLONG now = GetTickCount64();
    if (g_turnGap == 0 && g_turnFlowT0 == 0)
        g_turnFlowT0 = now;
    ++g_turnGap;
    if (TurnTryStartFlowAct(t, g_turnFlowT0))
        return;
    if (!(t.valid && t.im.hasIm && t.im.mode == 1 && t.im.top != 1007) || g_turnGap >= g_turnGraceActive)
        TurnDropCarry();
    if (TurnCarriesDik(0x11))
        ++g_turnCarriedFwdFrames;
    if (now - g_turnFlowT0 > (ULONGLONG)g_turnHoldTimeoutMs)
        TurnExit("hold_timeout");
}

static void TurnHold(const TurnSample& t) {
    FlowSetPace(1);   // before the hold is taken off the clock
    LARGE_INTEGER held;
    g_realQPC(&held);
    TurnWriteObs(t);
    g_turnGap = 0;
    g_turnCarriedFwdFrames = 0;
    ShimLog("TURN hold seq=%lld f=%lld world=%lld reason=%s frames_run=%d settle=%d mode=%d cell=0x%08X target=0x%08X",
            (long long)g_turnSeq, (long long)g_frame, (long long)(g_frame - g_worldAnchorFrame), g_turnStopReason,
            g_turnFramesRun, g_turnSettle, t.im.mode, (unsigned)t.s.cellId, (unsigned)TurnTargetId(t));
    char actName[64], actPath[MAX_PATH];
    _snprintf_s(actName, sizeof(actName), _TRUNCATE, "act_%06lld.txt", (long long)g_turnSeq);
    TurnPath(actPath, sizeof(actPath), actName);
    ULONGLONG t0 = GetTickCount64();
    ULONGLONG lastPump = t0;
    for (;;) {
        if (TurnParked())
            return;
        const char* reason = TurnExitCheck();
        if (reason) {
            TurnExit(reason);
            return;
        }
        ULONGLONG now = GetTickCount64();
        if (now - t0 > (ULONGLONG)g_turnHoldTimeoutMs) {
            TurnExit("hold_timeout");
            return;
        }
        if (GetFileAttributesA(actPath) != INVALID_FILE_ATTRIBUTES) {
            int frames = 0, events = 0;
            bool sot = false;
            char why[160] = {};
            LONG64 rel = ScriptRelFrame();
            int r = TurnParseAct(actPath, rel, &frames, &sot, &events, why, sizeof(why));
            if (r == 1) {
                TurnStart(t, rel, frames, events, sot, now - t0);
                if (g_flow && (!g_turnNewGame || g_turnEnteredWorld)) {
                    LARGE_INTEGER go;
                    g_realQPC(&go);
                    if (g_flowClock) {
                        g_flowSkew += go.QuadPart - held.QuadPart;   // a hold is no time
                    } else {
                        g_flowSkew = go.QuadPart - GameQpcForFrame(g_frame);
                        g_flowClock = true;
                        ShimLog("TURN flow: real clock from f=%lld", (long long)g_frame);
                    }
                    FlowSetPace(g_turnPaceNext);
                }
                return;
            }
            if (r < 0)
                TurnRefuse(actPath, r, why);
        }
        if (now - lastPump >= 50 && g_realSdlPumpEvents) {
            g_realSdlPumpEvents();   // keep the window responsive; real input is filtered at PeepEvents
            lastPump = now;
        }
        Sleep(2);
    }
}

static void TurnEnd(const char* reason) {
    int unfired = g_numEvents - g_evCursor;
    g_numEvents = g_evCursor;
    Uint32 keepSdl = 0;
    for (int i = 0; i < 5; ++i)
        if (g_turnKeepBtns & (1 << i))
            keepSdl |= 1u << (ScriptBtnToSdlBtn(i) - 1);
    g_turnKeepBtns = 0;
    g_turnCarryN = 0;
    for (int i = 0; i < g_turnCarryNextN; ++i)
        if (g_keyState[g_dikToScancode[g_turnCarryNext[i] & 0xFF]])
            g_turnCarry[g_turnCarryN++] = g_turnCarryNext[i];
    g_turnCarryNextN = 0;
    int released = TurnReleaseAll(keepSdl);
    g_turnDel.forcedRelease += released;
    strncpy_s(g_turnStopReason, sizeof(g_turnStopReason), reason, _TRUNCATE);
    g_turnSettle = 0;
    ShimLog("TURN end seq=%lld f=%lld reason=%s frames_run=%d unfired=%d forced_release=%d",
            (long long)(g_turnSeq - 1), (long long)g_frame, reason, g_turnFramesRun, unfired, released);
}

static bool g_turnDrainEvery = false;

static bool TurnSyncDue() {
    return g_turnDrainEvery || g_turnState == TS_CAPTURE || g_turnState == TS_HOLD;
}

static void TurnGate() {
    if (!g_turn || g_turnState == TS_EXIT || !g_worldAnchored)
        return;
    if (g_turnError[0]) {
        TurnExit("gate_error");
        return;
    }
    // In rt mode (the game's render thread, default settings) off-main presents are expected and paired by
    // RtShotSync, from the game's own counters where the PDB has them. Without either, off main is refused.
    if (g_turnPresentOffMain && RhiCaughtUp() < 0 && !(g_rtMode && g_rtSync)) {
        TurnSetError("rhi_worker_present", "vkQueuePresentKHR ran off the main thread and cannot be paired");
        TurnExit("gate_error");
        return;
    }
    if (TurnParked())
        return;
    if (const char* reason = TurnExitCheck()) {
        TurnExit(reason);
        return;
    }
    TurnSample t;
    SampleTurn(&t);
    if (g_turnNewGame && !g_turnEnteredWorld) {
        // Title and confirmation menus have no loaded cell. Do not end a click on
        // its first frame just because the player has not entered the world yet.
        const bool menu = t.imOk && t.im.hasIm && t.im.mode == 2 && t.im.top > 0 && t.im.top != 1007;
        // A movie can present many frames between two HarnessTicks. Never pair
        // its first frame with an observation taken after playback finishes.
        if (g_turnState == TS_CAPTURE && (g_frame != g_turnLastTick + 1 || !menu))
            g_turnState = TS_SETTLE;
        g_turnLastTick = g_frame;
        g_tickPresent = vkcap::g_presentSeq;
        if (g_turnSeq == 0 && !menu)
            return;
        if (menu)
            t.valid = true;
        else if (t.valid && t.im.mode == 1) {
            LARGE_INTEGER now;
            g_realQPC(&now);
            // Resume frame-based timing without a jump back to the old epoch.
            g_baseQpc += now.QuadPart - VirtualQpcForFrame(g_frame);
            g_turnEnteredWorld = true;
        } else {
            if (g_turnState == TS_RUN) {
                TurnEnd("menu_closed");
                g_turnState = TS_SETTLE;
            }
            return;
        }
    }
    PublishTurnVitals(t);
    if (g_turnVision && g_turnEnteredWorld)
        SampleTurnHud(t);
    switch (g_turnState) {
    case TS_RUN: {
        ++g_turnFramesRun;
        const char* stop = nullptr;
        // A load door changes the cell and opens the loading menu together: report the cell change.
        if (!t.valid)
            stop = "invalid_sample";
        else if (t.s.cellId != g_turnStartCell)
            stop = "cell_changed";
        else if (g_turnStartMode == 1 && t.im.mode != 1)
            stop = "menu_opened";
        else if (g_turnStartMode != 1 && t.im.mode == 1)
            stop = "menu_closed";
        else if (g_turnStopOnTarget && TurnTargetId(t) != g_turnStartTarget)
            stop = "target_changed";
        else if (g_turnFramesRun >= g_turnBudget)
            stop = "completed";
        if (!stop)
            return;
        TurnEnd(stop);
        g_turnState = TS_SETTLE;
    }
        // fall through: this pass may already be settled
    case TS_SETTLE: {
        // The loading menu (eLoadingMenu, 1007) is not interactive: settle through it like a fade.
        // In real time the world does not wait for a menu that fades in mode 1: that is a label of the HUD, such
        // as the name of the thing under the crosshair, and the keys she holds would go up for it.
        const bool label = t.im.mode == 1 && !g_turnHoldNext;
        bool transitional = t.im.hasIm && (t.im.mode == 3 || t.im.mode == 4 || t.im.mode == 5 ||
                                           (t.im.fade && !label) ||
                                           t.im.top == 1007);
        if (transitional && g_turnSettle < kTurnSettleCap) {
            ++g_turnSettle;
            TurnDropCarry();   // a menu or a door
            return;
        }
        if (transitional)
            g_turnSettleTimeout = true;
        if (!g_turnShotNext) {
            vkcap::g_turnShotOk = 0;
            if (!g_turnHoldNext) {
                TurnReport(t);
            } else {
                g_turnState = TS_HOLD;
                TurnHold(t);
            }
            return;
        }
        if (vkcap::g_turnShotArmed && (RhiCaughtUp() >= 0 || (g_rtMode && g_rtSync)))
            RtShotSync();
        char name[64];
        _snprintf_s(name, sizeof(name), _TRUNCATE, "frame_%06lld.bmp", (long long)g_turnSeq);
        TurnPath(vkcap::g_turnShotPath, sizeof(vkcap::g_turnShotPath), name);
        vkcap::g_turnShotOk = -1;
        if (!g_turnHoldNext) {   // a picture for the record only: whichever frame is shown next
            vkcap::g_turnShotArmed = true;
            TurnReport(t);
            return;
        }
        // Earlier frames may still be queued, and the next present takes the picture: let them go first.
        if (RhiCaughtUp() >= 0 || (g_rtMode && g_rtSync))
            RtShotSync();
        vkcap::g_turnShotArmed = true;
        g_turnState = TS_CAPTURE;
        return;
    }
    case TS_FLOW:
        TurnFlow(t);
        return;
    case TS_CAPTURE:
        g_turnState = TS_HOLD;
        // fall through
    case TS_HOLD:
        TurnHold(t);
        return;
    default:
        return;
    }
}

// Called at the end of InitShim. Inert unless VIBQA_TURN_DIR is set.
static void InitTurnGate() {
    DWORD n = GetEnvironmentVariableA("VIBQA_TURN_DIR", g_turnDir, sizeof(g_turnDir));
    if (n == 0 || n >= sizeof(g_turnDir) || !g_turnDir[0]) {
        g_turnDir[0] = '\0';
        return;
    }
    g_turn = true;
    vkcap::g_turnHooks = true;
    livevid::Init();
    char buf[64] = {};
    g_flow = GetEnvironmentVariableA("VIBQA_TURN_FLOW", buf, sizeof(buf)) == 1 && buf[0] == '1';
    g_turnDrainEvery = GetEnvironmentVariableA("VIBQA_TURN_DRAIN_EVERY", buf, sizeof(buf)) == 1 && buf[0] == '1';
    g_turnNewGame = GetEnvironmentVariableA("VIBQA_TURN_NEW_GAME", buf, sizeof(buf)) == 1 && buf[0] == '1';
    g_turnVision = g_turnNewGame ||
        (GetEnvironmentVariableA("VIBQA_TURN_VISION", buf, sizeof(buf)) == 1 && buf[0] == '1');
    g_turnNoBmp = GetEnvironmentVariableA("VIBQA_TURN_NO_BMP", buf, sizeof(buf)) == 1 && buf[0] == '1';
    if (g_turnNoBmp)
        g_turnShotNext = false;
    if (GetEnvironmentVariableA("VIBQA_FLOW_GRACE_FRAMES", buf, sizeof(buf)) > 0 && buf[0]) {
        long gf = strtol(buf, nullptr, 10);
        if (gf >= 1 && gf <= 120)
            g_flowGraceFrames = (int)gf;
    }
    g_turnGraceActive = g_flowGraceFrames;
    if (GetEnvironmentVariableA("VIBQA_FLOW_INLINE_MS", buf, sizeof(buf)) > 0 && buf[0]) {
        long iw = strtol(buf, nullptr, 10);
        if (iw >= 0 && iw <= 12)
            g_flowInlineWaitMs = (int)iw;
    }
    if (g_flow) {
        char evName[128];
        DWORD pid = GetCurrentProcessId();
        _snprintf_s(evName, sizeof(evName), _TRUNCATE, "Local\\vibqa_turn_%lu_obs", (unsigned long)pid);
        g_turnObsEvent = CreateEventA(nullptr, FALSE, FALSE, evName);
        _snprintf_s(evName, sizeof(evName), _TRUNCATE, "Local\\vibqa_turn_%lu_act", (unsigned long)pid);
        g_turnActEvent = CreateEventA(nullptr, FALSE, FALSE, evName);
        ShimLog("TURN flow_ipc grace=%d inline_ms=%d obs_ev=%p act_ev=%p",
                g_flowGraceFrames, g_flowInlineWaitMs, g_turnObsEvent, g_turnActEvent);
    }
    g_turnEnteredWorld = g_turnVision && !g_turnNewGame;  // resuming a natural save
    if (GetEnvironmentVariableA("VIBQA_TURN_HOLD_TIMEOUT_S", buf, sizeof(buf)) > 0 && buf[0]) {
        LONG64 s = _strtoi64(buf, nullptr, 10);
        if (s >= 1 && s <= 86400)
            g_turnHoldTimeoutMs = (DWORD)(s * 1000);
    }
    {
        char wbuf[512] = {};
        DWORD wn = GetEnvironmentVariableA("VIBQA_TURN_WATCH", wbuf, sizeof(wbuf));
        if (wn > 0 && wn < sizeof(wbuf)) {
            TurnParseWatch(wbuf);
            ShimLog("TURN watch '%s' entries=%d", wbuf, g_watchN);
        }
    }
    memset(buf, 0, sizeof(buf));
    if (GetEnvironmentVariableA("VIBQA_TURN_OWNER_PID", buf, sizeof(buf)) > 0 && buf[0]) {
        g_turnOwnerPid = (DWORD)strtoul(buf, nullptr, 10);
        g_turnOwner = OpenProcess(SYNCHRONIZE, FALSE, g_turnOwnerPid);
        if (!g_turnOwner)
            TurnSetError("owner_not_found", "VIBQA_TURN_OWNER_PID is not a running process");
    }
    ShimLog("TURN init dir='%s' owner_pid=%lu hold_timeout_ms=%lu drain=%d harness_tick=0x%llX im=0x%llX player=0x%llX "
            "off_im(mode=0x%X fade=0x%X act=0x%X stack=0x%X) script_events=%d",
            g_turnDir, (unsigned long)g_turnOwnerPid, (unsigned long)g_turnHoldTimeoutMs, (int)g_drain,
            (unsigned long long)g_harnessTickLo, (unsigned long long)g_pdb.rvaInterfaceMgr,
            (unsigned long long)g_pdb.rvaPlayer, g_pdb.offImMode, g_pdb.offImFade, g_pdb.offImActivateRef,
            g_pdb.offImEnterStack, g_numEvents);
    if (!g_drain)
        TurnSetError("drain_inactive", "turn mode needs VIBQA_DRAIN=1 with thread_proc_* and harness_tick RVAs");
    else if (!g_harnessTickLo)
        TurnSetError("harness_tick_missing", "harness_tick / harness_tick_size RVAs not supplied");
    else if (!g_pdb.rvaInterfaceMgr || !g_pdb.rvaPlayer)
        TurnSetError("rva_missing", "im and pPlayer RVAs are required");
    else if (!g_pdb.offImFade || !g_pdb.offImActivateRef || !g_pdb.offImEnterStack)
        TurnSetError("offset_missing", "off_im_fade, off_im_activate_ref and off_im_enter_stack are required");
    else if (g_numEvents > 0)
        TurnSetError("input_script_set", "VIBQA_INPUT_SCRIPT must not be combined with turn mode");
    else if (g_bootAnchor != g_turnNewGame)
        TurnSetError("boot_anchor", "boot anchoring requires VIBQA_TURN_NEW_GAME=1 and vice versa");

    char path[MAX_PATH];
    DWORD len = GetEnvironmentVariableA("VIBQA_TURN_VITALS", path, sizeof(path));
    if (!g_turnError[0] && len > 0 && len < sizeof(path)) {
        if (g_possessions.baseAvFn && g_pdb.offPcMagicMod) {
            g_turnVitalsFile = CreateFileA(path, FILE_APPEND_DATA,
                                         FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE,
                                         nullptr, OPEN_ALWAYS, FILE_ATTRIBUTE_NORMAL, nullptr);
            if (g_turnVitalsFile == INVALID_HANDLE_VALUE)
                ShimLog("TURN vitals file open failed: error=%lu", (unsigned long)GetLastError());
        } else {
            ShimLog("TURN vitals unavailable: missing base actor value symbol or magic modifier offset");
        }
    }
}

// ---- Zero-Pause Real-Time Stream Mode (VIBQA_RT_STREAM=1; src/vibqa/rt_play/shm_bridge.py) ----
// Exposes a 256 KB shared-memory seqlock state page + 60 Hz virtual controller (`Local\vibqa_rt_<pid>`)
// alongside `live_video.inl` (`Local\vibqa_live_<pid>`), running on the real FlowQpc clock with natural
// multithreaded worker/render overlap (no per-turn DrainWorkers or hold pauses).
namespace rtstream {

static const uint32_t kMagic = 0x54525156u; // 'VQRT'
static const uint32_t kVersion = 1u;
static const DWORD    kShmBytes = 262144u;
static const size_t   kObsOffset = 1024u;
static const size_t   kObsCap = kShmBytes - kObsOffset;

enum TapKind : uint8_t {
    TAP_NONE = 0,
    TAP_KEY = 1,            // arg0 = dik (0..127), arg1 = hold_frames (1..120)
    TAP_MOUSE_BTN = 2,      // arg0 = script btn (0=left, 1=right, 2=mid), arg1 = hold_frames (1..120)
    TAP_REQUEST_QUIT = 3,   // clean SDL_QUIT
    TAP_SET_PACE = 4,       // arg0 = FlowSetPace (1..8)
    TAP_FORCE_FULL_OBS = 5  // force immediate full possessions + JSON obs on next tick
};

#pragma pack(push, 8)
struct TapCmd {
    uint32_t seq;
    uint8_t  kind;
    uint8_t  pad0[3];
    int32_t  arg0;
    int32_t  arg1;
};

struct Header {
    // Shim -> Python binary telemetry (0..255)
    uint32_t        magic;                 // 0
    uint32_t        version;               // 4
    uint32_t        pid;                   // 8
    volatile LONG   flags;                 // 12  bit0=anchored, bit1=entered_world, bit2=quit_sent, bit3=valid
    volatile LONG64 main_beat;             // 16
    volatile LONG64 tick_count;            // 24
    volatile LONG64 frame;                 // 32
    volatile LONG64 world_frame;           // 40
    volatile LONG64 qpc;                   // 48
    LONG64          qpc_freq;              // 56
    volatile LONG64 frame_dt_us;           // 64
    volatile LONG64 obs_gen;               // 72  seqlock (odd = writing, even = consistent)
    volatile uint32_t obs_len;             // 80
    volatile int32_t  mode;                // 84
    volatile int32_t  top_menu;            // 88
    volatile int32_t  fade_lock;           // 92
    volatile uint32_t cell_id;             // 96
    volatile float    pos[3];              // 100..111
    volatile float    rot[2];              // 112..119
    volatile float    hp;                  // 120
    volatile float    mp;                  // 124
    volatile float    fatigue;             // 128
    volatile float    max_hp;              // 132
    volatile float    max_mp;              // 136
    volatile float    max_fatigue;         // 140
    volatile LONG64   last_tap_seq_ack;    // 144
    volatile LONG64   inputs_applied;      // 152
    volatile uint32_t target_ref;          // 160
    volatile int32_t  target_form_type;    // 164
    uint8_t           reserved_s[88];      // 168..255

    // Python -> Shim virtual controller (256..1023)
    volatile LONG64   ctrl_seq;              // 256
    volatile LONG64   watchdog_deadline_qpc; // 264
    volatile uint64_t held_dik_lo;           // 272 (DIK 0x00..0x3F)
    volatile uint64_t held_dik_hi;           // 280 (DIK 0x40..0x7F)
    volatile uint32_t held_mouse_mask;       // 288 (bit0=L, bit1=R, bit2=M)
    volatile LONG     accum_mouse_dx;        // 292
    volatile LONG     accum_mouse_dy;        // 296
    volatile uint32_t tap_write_seq;         // 300
    volatile uint32_t want_obs_hz;           // 304 (default 20 Hz; 0 = 60 Hz)
    uint8_t           reserved_c[204];       // 308..511
    TapCmd            taps[32];              // 512..1023
};
#pragma pack(pop)

static_assert(sizeof(TapCmd) == 16, "TapCmd size");
static_assert(offsetof(Header, obs_gen) == 72, "obs_gen offset");
static_assert(offsetof(Header, ctrl_seq) == 256, "ctrl_seq offset");
static_assert(offsetof(Header, taps) == 512, "taps offset");
static_assert(sizeof(Header) == 1024, "Header size");

struct ActiveTap {
    uint8_t kind;
    int32_t code;
    int32_t framesLeft;
};

static HANDLE    g_map = nullptr;
static uint8_t*  g_view = nullptr;
static Header*   g_hdr = nullptr;
static HANDLE    g_obsEvent = nullptr;
static HANDLE    g_owner = nullptr;
static DWORD     g_ownerPid = 0;

static uint64_t  g_appliedDikLo = 0;
static uint64_t  g_appliedDikHi = 0;
static uint32_t  g_appliedMouse = 0;
static uint32_t  g_lastTapSeq = 0;
static ActiveTap g_activeTaps[16] = {};
static LONG64    g_prevTickQpc = 0;
static LONG64    g_lastObsTick = -1000;
static LONG64    g_lastPossTick = -1000;
static bool      g_forceFullObs = true;
static int32_t   g_prevMode = -1;
static int32_t   g_prevMenu = -1;
static int32_t   g_prevFade = -1;
static uint32_t  g_prevCell = 0xFFFFFFFFu;
static uint32_t  g_prevTarget = 0xFFFFFFFFu;
static bool      g_quitSent = false;

static void EmitKeyEdge(int dik, bool down, Uint32 ts) {
    if (dik <= 0 || dik >= 128)
        return;
    uint16_t sc = g_dikToScancode[dik];
    if (sc == 0 || sc >= SDL_NUM_SCANCODES_VAL)
        return;
    if ((g_keyState[sc] != 0) == down)
        return;
    g_keyState[sc] = down ? 1 : 0;
    SDL_Event_Abi sev = {};
    sev.key.type = down ? SDL_KEYDOWN_EVENT : SDL_KEYUP_EVENT;
    sev.key.timestamp = ts;
    sev.key.windowID = 1;
    sev.key.state = down ? 1 : 0;
    sev.key.repeat = 0;
    sev.key.keysym.scancode = (int32_t)sc;
    PushSynthEvent(sev);
    if (g_hdr)
        InterlockedIncrement64(&g_hdr->inputs_applied);
}

static void EmitMouseBtnEdge(int scriptBtn, bool down, Uint32 ts) {
    Uint8 sdlBtn = ScriptBtnToSdlBtn(scriptBtn);
    if (sdlBtn < 1 || sdlBtn > 5)
        return;
    Uint32 bit = 1u << (sdlBtn - 1);
    bool wasDown = (g_mouseBtnMask & bit) != 0;
    if (wasDown == down)
        return;
    if (down)
        g_mouseBtnMask |= bit;
    else
        g_mouseBtnMask &= ~bit;
    SDL_Event_Abi sev = {};
    sev.button.type = down ? SDL_MOUSEBUTTONDOWN_EVENT : SDL_MOUSEBUTTONUP_EVENT;
    sev.button.timestamp = ts;
    sev.button.windowID = 1;
    sev.button.button = sdlBtn;
    sev.button.state = down ? 1 : 0;
    sev.button.clicks = 1;
    PushSynthEvent(sev);
    if (g_hdr)
        InterlockedIncrement64(&g_hdr->inputs_applied);
}

static void AddOrRefreshTap(uint8_t kind, int32_t code, int32_t holdFrames) {
    int32_t hf = holdFrames < 1 ? 1 : (holdFrames > 120 ? 120 : holdFrames);
    int emptySlot = -1;
    for (int i = 0; i < 16; ++i) {
        if (g_activeTaps[i].framesLeft > 0 && g_activeTaps[i].kind == kind && g_activeTaps[i].code == code) {
            if (hf > g_activeTaps[i].framesLeft)
                g_activeTaps[i].framesLeft = hf;
            return;
        }
        if (g_activeTaps[i].framesLeft <= 0 && emptySlot < 0)
            emptySlot = i;
    }
    if (emptySlot >= 0) {
        g_activeTaps[emptySlot].kind = kind;
        g_activeTaps[emptySlot].code = code;
        g_activeTaps[emptySlot].framesLeft = hf;
    }
}

static void RequestCleanQuit(const char* reason) {
    if (g_quitSent)
        return;
    g_quitSent = true;
    for (int i = 0; i < 16; ++i)
        g_activeTaps[i].framesLeft = 0;
    Uint32 ts = (Uint32)VirtualTickForFrame(g_frame);
    for (int d = 1; d < 128; ++d) {
        uint64_t mask = 1ULL << (d & 63);
        bool was = (d < 64) ? ((g_appliedDikLo & mask) != 0) : ((g_appliedDikHi & mask) != 0);
        if (was)
            EmitKeyEdge(d, false, ts);
    }
    g_appliedDikLo = g_appliedDikHi = 0;
    for (int b = 0; b < 3; ++b) {
        if (g_appliedMouse & (1u << b))
            EmitMouseBtnEdge(b, false, ts);
    }
    g_appliedMouse = 0;
    g_mouseDx = g_mouseDy = 0;
    if (g_hdr)
        InterlockedOr(&g_hdr->flags, 4);
    ShimLog("RTSTREAM quit reason=%s f=%lld", reason, (long long)g_frame);
    if (!g_exitSent && g_realSdlPushEvent) {
        g_exitSent = true;
        SDL_Event_Abi qe = {};
        qe.type = SDL_QUIT_EVENT;
        g_realSdlPushEvent(&qe);
    }
}

static void ApplyControllerInputs(LONGLONG nowQpc) {
    if (!g_hdr || g_quitSent)
        return;
    // Drain new tap ring entries
    uint32_t writeSeq = g_hdr->tap_write_seq;
    MemoryBarrier();
    if (writeSeq > g_lastTapSeq) {
        uint32_t startSeq = (writeSeq - g_lastTapSeq > 32u) ? (writeSeq - 32u + 1u) : (g_lastTapSeq + 1u);
        for (uint32_t s = startSeq; s <= writeSeq; ++s) {
            const TapCmd& cmd = g_hdr->taps[s & 31u];
            if (cmd.seq != s)
                continue;
            switch (cmd.kind) {
            case TAP_KEY:
                AddOrRefreshTap(TAP_KEY, cmd.arg0 & 0x7F, cmd.arg1);
                break;
            case TAP_MOUSE_BTN:
                AddOrRefreshTap(TAP_MOUSE_BTN, cmd.arg0 & 0x03, cmd.arg1);
                break;
            case TAP_REQUEST_QUIT:
                g_lastTapSeq = s;
                g_hdr->last_tap_seq_ack = (LONG64)s;
                RequestCleanQuit("controller_request");
                return;
            case TAP_SET_PACE: {
                long p = cmd.arg0 < 1 ? 1 : (cmd.arg0 > kFlowPaceMax ? kFlowPaceMax : cmd.arg0);
                FlowSetPace(p);
                break;
            }
            case TAP_FORCE_FULL_OBS:
                g_forceFullObs = true;
                break;
            default:
                break;
            }
        }
        g_lastTapSeq = writeSeq;
        g_hdr->last_tap_seq_ack = (LONG64)writeSeq;
    }

    // Watchdog check: drop continuous held inputs if controller stopped heartbeating
    LONGLONG deadline = g_hdr->watchdog_deadline_qpc;
    bool watchdogOk = (deadline == 0) || (nowQpc <= deadline);
    uint64_t wantLo = watchdogOk ? g_hdr->held_dik_lo : 0ULL;
    uint64_t wantHi = watchdogOk ? g_hdr->held_dik_hi : 0ULL;
    uint32_t wantMouse = watchdogOk ? (g_hdr->held_mouse_mask & 0x07u) : 0u;

    // Overlay active multi-frame taps
    for (int i = 0; i < 16; ++i) {
        if (g_activeTaps[i].framesLeft <= 0)
            continue;
        if (g_activeTaps[i].kind == TAP_KEY) {
            int d = g_activeTaps[i].code;
            if (d > 0 && d < 64)
                wantLo |= (1ULL << d);
            else if (d >= 64 && d < 128)
                wantHi |= (1ULL << (d - 64));
        } else if (g_activeTaps[i].kind == TAP_MOUSE_BTN) {
            int b = g_activeTaps[i].code;
            if (b >= 0 && b < 3)
                wantMouse |= (1u << b);
        }
        --g_activeTaps[i].framesLeft;
    }

    Uint32 ts = (Uint32)VirtualTickForFrame(g_frame);
    uint64_t diffLo = wantLo ^ g_appliedDikLo;
    while (diffLo) {
        unsigned long bit = 0;
        _BitScanForward64(&bit, diffLo);
        uint64_t m = 1ULL << bit;
        EmitKeyEdge((int)bit, (wantLo & m) != 0, ts);
        diffLo &= ~m;
    }
    uint64_t diffHi = wantHi ^ g_appliedDikHi;
    while (diffHi) {
        unsigned long bit = 0;
        _BitScanForward64(&bit, diffHi);
        uint64_t m = 1ULL << bit;
        EmitKeyEdge(64 + (int)bit, (wantHi & m) != 0, ts);
        diffHi &= ~m;
    }
    g_appliedDikLo = wantLo;
    g_appliedDikHi = wantHi;

    uint32_t diffM = wantMouse ^ g_appliedMouse;
    for (int b = 0; b < 3; ++b) {
        uint32_t m = 1u << b;
        if (diffM & m)
            EmitMouseBtnEdge(b, (wantMouse & m) != 0, ts);
    }
    g_appliedMouse = wantMouse;

    LONG dx = InterlockedExchange(&g_hdr->accum_mouse_dx, 0);
    LONG dy = InterlockedExchange(&g_hdr->accum_mouse_dy, 0);
    if (dx != 0 || dy != 0) {
        if (watchdogOk) {
            g_mouseDx += (int)dx;
            g_mouseDy += (int)dy;
            InterlockedIncrement64(&g_hdr->inputs_applied);
        }
    }
}

static void SampleMaxVitals(float outMax[3], float* ioHp) {
    outMax[0] = outMax[1] = outMax[2] = 0.0f;
    if (!g_possessions.baseAvFn || !g_pdb.offPcMagicMod)
        return;
    __try {
        uintptr_t exeBase = (uintptr_t)GetModuleHandleA(nullptr);
        uintptr_t pl = PossessionPtr(exeBase + (uintptr_t)g_pdb.rvaPlayer, 0);
        if (!IsValidUserPtr(pl))
            return;
        uintptr_t npc = PossessionPtr(pl, g_pdb.offRefBase);
        if (!IsValidUserPtr(npc) || *(volatile uint8_t*)(npc + g_pdb.offFormType) != 35)
            return;
        SamplePlayerMaximum(exeBase, pl, 8, &outMax[0]);
        SamplePlayerMaximum(exeBase, pl, 9, &outMax[1]);
        SamplePlayerMaximum(exeBase, pl, 10, &outMax[2]);
        if (ioHp && g_pdb.offActorLife) {
            int32_t life = *(volatile int32_t*)(pl + g_pdb.offActorLife);
            if (life == 1 || life == 2)
                *ioHp = 0.0f;
        }
    } __except (EXCEPTION_EXECUTE_HANDLER) {
    }
}

static void WriteJsonObs(const TurnSample& t, LONG64 tick, bool includePossessions) {
    g_turnObsLen = 0;
#define add TurnObsAdd
    LONG64 world = g_worldAnchored ? (g_frame - g_worldAnchorFrame) : 0;
    add("{\"v\":1,\"rt\":1,\"seq\":%lld,\"frame\":%lld,\"world_frame\":%lld",
        (long long)tick, (long long)g_frame, (long long)world);
    if (t.im.hasIm)
        add(",\"mode\":%d,\"fade_lock\":%d,\"top_menu\":%d", t.im.mode, t.im.fade ? 1 : 0, t.im.top);
    if (ReadControlsOff())
        add(",\"controls_off\":1");
    if (t.s.hasCell)
        add(",\"cell_id\":\"0x%08X\",\"cflags\":%u", (unsigned)t.s.cellId, (unsigned)t.s.cflags);
    if (t.s.hasGameHour && t.s.gameHour >= 0.f && t.s.gameHour < 24.f)
        add(",\"game_hour\":%.7f", (double)t.s.gameHour);
    if (t.s.hasPlayer)
        add(",\"pos\":[%.4f,%.4f,%.4f],\"rot\":[%.6f,%.6f]", (double)t.s.pos[0], (double)t.s.pos[1],
            (double)t.s.pos[2], (double)t.s.rot[0], (double)t.s.rot[1]);
    if (t.im.hasIm && t.im.targetPtrValid) {
        if (TurnTargetId(t) == 0) {
            add(",\"target\":null");
        } else if (t.im.hasBase) {
            add(",\"target\":{\"ref\":\"0x%08X\",\"base\":\"0x%08X\",\"form_type\":%d}", (unsigned)t.im.ref,
                (unsigned)t.im.base, t.im.formType);
        } else {
            add(",\"target\":{\"ref\":\"0x%08X\"}", (unsigned)t.im.ref);
        }
    }
    if (t.s.hasHp)
        add(",\"hp\":%.3f", (double)t.s.hp);
    if (t.s.hasMp)
        add(",\"mp\":%.3f", (double)t.s.mp);
    if (t.s.hasFatigue)
        add(",\"fatigue\":%.3f", (double)t.s.fatigue);
    TurnAddNearby(t);
    TurnAddMarkers(t);
    TurnAddActiveQuests(t);
    TurnAddBody(t);
    TurnAddWatch(t);
    TurnAddHud(t);
    TurnAddMenu(t);
    if (includePossessions) {
        TurnAddPossessions(t);
    } else {
        add(",\"possessions_cached\":true");
    }
    g_hudSinceN = 0;
    if (g_turnObsLen >= (int)sizeof(g_turnObsBuf) - 512)
        add(",\"obs_truncated\":1");
    add(",\"buttons\":%u", (unsigned)g_mouseBtnMask);
    add(",\"valid\":{\"player\":%s,\"cell\":%s,\"im\":%s,\"target\":%s}}\n",
        (t.podOk && t.s.hasPlayer) ? "true" : "false", (t.podOk && t.s.hasCell) ? "true" : "false",
        (t.imOk && t.im.hasIm) ? "true" : "false", (t.imOk && t.im.targetPtrValid) ? "true" : "false");
#undef add

    if (g_turnObsLen <= 0)
        return;
    size_t copyLen = (size_t)g_turnObsLen < (kObsCap - 1) ? (size_t)g_turnObsLen : (kObsCap - 1);
    InterlockedIncrement64(&g_hdr->obs_gen); // odd: writer active
    MemoryBarrier();
    memcpy(g_view + kObsOffset, g_turnObsBuf, copyLen);
    g_view[kObsOffset + copyLen] = 0;
    g_hdr->obs_len = (uint32_t)copyLen;
    MemoryBarrier();
    InterlockedIncrement64(&g_hdr->obs_gen); // even: snapshot complete
    if (g_obsEvent)
        SetEvent(g_obsEvent);
}

static void Init() {
    char buf[64] = {};
    if (GetEnvironmentVariableA("VIBQA_RT_STREAM", buf, sizeof(buf)) != 1 || buf[0] != '1')
        return;
    if (g_turn || g_numEvents > 0) {
        ShimLog("RTSTREAM refused: mutually exclusive with VIBQA_TURN_DIR and VIBQA_INPUT_SCRIPT");
        return;
    }
    vkcap::g_turnHooks = true;
    livevid::Init();
    if (!g_harnessTickLo && g_rvaHarnessTick && g_harnessTickSize) {
        uintptr_t exeBase = (uintptr_t)GetModuleHandleA(nullptr);
        g_harnessTickLo = exeBase + (uintptr_t)g_rvaHarnessTick;
        g_harnessTickHi = g_harnessTickLo + (uintptr_t)g_harnessTickSize;
    }
    g_rtNewGame = GetEnvironmentVariableA("VIBQA_TURN_NEW_GAME", buf, sizeof(buf)) == 1 && buf[0] == '1';
    g_turnVision = true;
    g_rtEnteredWorld = !g_rtNewGame;

    DWORD pid = GetCurrentProcessId();
    char name[96];
    _snprintf_s(name, sizeof(name), _TRUNCATE, "Local\\vibqa_rt_%lu", (unsigned long)pid);
    g_map = CreateFileMappingA(INVALID_HANDLE_VALUE, livevid::g_pSa, PAGE_READWRITE, 0, kShmBytes, name);
    g_view = g_map ? (uint8_t*)MapViewOfFile(g_map, FILE_MAP_ALL_ACCESS, 0, 0, kShmBytes) : nullptr;
    _snprintf_s(name, sizeof(name), _TRUNCATE, "Local\\vibqa_rt_%lu_obs", (unsigned long)pid);
    g_obsEvent = CreateEventA(livevid::g_pSa, FALSE, FALSE, name);
    if (!g_view || !g_obsEvent) {
        ShimLog("RTSTREAM init failed: CreateFileMapping/Event error=%lu", (unsigned long)GetLastError());
        return;
    }
    memset(g_view, 0, kShmBytes);
    g_hdr = (Header*)g_view;
    g_hdr->version = kVersion;
    g_hdr->pid = pid;
    g_hdr->qpc_freq = g_realQpf;
    g_hdr->want_obs_hz = 20;

    memset(buf, 0, sizeof(buf));
    if ((GetEnvironmentVariableA("VIBQA_RT_OWNER_PID", buf, sizeof(buf)) > 0 ||
         GetEnvironmentVariableA("VIBQA_TURN_OWNER_PID", buf, sizeof(buf)) > 0) && buf[0]) {
        g_ownerPid = (DWORD)strtoul(buf, nullptr, 10);
        g_owner = OpenProcess(SYNCHRONIZE, FALSE, g_ownerPid);
    }

    MemoryBarrier();
    g_hdr->magic = kMagic;
    g_rtStream = true;
    ShimLog("RTSTREAM ready shm='Local\\vibqa_rt_%lu' owner_pid=%lu new_game=%d",
            (unsigned long)pid, (unsigned long)g_ownerPid, (int)g_rtNewGame);
}

static void Shutdown() {
    if (g_owner) {
        CloseHandle(g_owner);
        g_owner = nullptr;
    }
    if (g_obsEvent) {
        CloseHandle(g_obsEvent);
        g_obsEvent = nullptr;
    }
    if (g_view) {
        UnmapViewOfFile(g_view);
        g_view = nullptr;
        g_hdr = nullptr;
    }
    if (g_map) {
        CloseHandle(g_map);
        g_map = nullptr;
    }
    g_rtStream = false;
}

} // namespace rtstream

static void RtStreamUpdateBeat() {
    if (rtstream::g_hdr)
        InterlockedExchange64(&rtstream::g_hdr->main_beat, g_mainBeat);
}

static void RtStreamOnHarnessTick() {
    if (!rtstream::g_hdr)
        return;
    if (rtstream::g_owner && WaitForSingleObject(rtstream::g_owner, 0) == WAIT_OBJECT_0) {
        rtstream::RequestCleanQuit("owner_died");
        return;
    }
    CheckWorldAnchor();
    LARGE_INTEGER now;
    g_realQPC(&now);
    LONG64 dtUs = (rtstream::g_prevTickQpc > 0 && g_realQpf > 0)
                      ? ((now.QuadPart - rtstream::g_prevTickQpc) * 1000000LL / g_realQpf)
                      : 16667LL;
    rtstream::g_prevTickQpc = now.QuadPart;

    TurnSample t;
    SampleTurn(&t);
    g_rtLastTickFrame = g_frame;
    g_tickPresent = vkcap::g_presentSeq;
    if (t.imOk && t.im.hasIm)
        g_rtLastMenu = t.im.top;

    if (g_rtNewGame && !g_rtEnteredWorld) {
        const bool menu = t.imOk && t.im.hasIm && t.im.mode == 2 && t.im.top > 0 && t.im.top != 1007;
        if (menu) {
            t.valid = true;
        } else if (t.valid && t.im.mode == 1) {
            g_baseQpc += now.QuadPart - VirtualQpcForFrame(g_frame);
            g_rtEnteredWorld = true;
        }
    }
    if (g_worldAnchored && (!g_rtNewGame || g_rtEnteredWorld) && !g_flowClock) {
        g_flowSkew = now.QuadPart - GameQpcForFrame(g_frame);
        g_flowClock = true;
        ShimLog("RTSTREAM flow clock active from f=%lld", (long long)g_frame);
    }

    if (g_rtEnteredWorld && t.valid)
        SampleTurnHud(t);

    float hpVal = t.s.hasHp ? t.s.hp : 0.0f;
    float maxVitals[3] = {};
    if (t.valid && t.s.hasPlayer)
        rtstream::SampleMaxVitals(maxVitals, &hpVal);
    t.s.hp = hpVal;

    LONG64 tick = InterlockedIncrement64(&rtstream::g_hdr->tick_count);
    rtstream::g_hdr->frame = g_frame;
    rtstream::g_hdr->world_frame = g_worldAnchored ? (g_frame - g_worldAnchorFrame) : 0;
    rtstream::g_hdr->qpc = now.QuadPart;
    rtstream::g_hdr->frame_dt_us = dtUs;
    int32_t curMode = t.im.hasIm ? t.im.mode : 0;
    int32_t curMenu = t.im.hasIm ? t.im.top : 0;
    int32_t curFade = (t.im.hasIm && t.im.fade) ? 1 : 0;
    uint32_t curCell = t.s.hasCell ? t.s.cellId : 0u;
    uint32_t curTarget = TurnTargetId(t);

    rtstream::g_hdr->mode = curMode;
    rtstream::g_hdr->top_menu = curMenu;
    rtstream::g_hdr->fade_lock = curFade;
    rtstream::g_hdr->cell_id = curCell;
    if (t.s.hasPlayer) {
        for (int i = 0; i < 3; ++i)
            rtstream::g_hdr->pos[i] = t.s.pos[i];
        rtstream::g_hdr->rot[0] = t.s.rot[0];
        rtstream::g_hdr->rot[1] = t.s.rot[1];
    }
    rtstream::g_hdr->hp = hpVal;
    rtstream::g_hdr->mp = t.s.hasMp ? t.s.mp : 0.0f;
    rtstream::g_hdr->fatigue = t.s.hasFatigue ? t.s.fatigue : 0.0f;
    if (maxVitals[0] > 0.0f) rtstream::g_hdr->max_hp = maxVitals[0];
    if (maxVitals[1] > 0.0f) rtstream::g_hdr->max_mp = maxVitals[1];
    if (maxVitals[2] > 0.0f) rtstream::g_hdr->max_fatigue = maxVitals[2];
    rtstream::g_hdr->target_ref = curTarget;
    rtstream::g_hdr->target_form_type = (curTarget && t.im.hasBase) ? t.im.formType : 0;

    LONG fl = (g_worldAnchored ? 1 : 0) | (g_rtEnteredWorld ? 2 : 0) |
              (rtstream::g_quitSent ? 4 : 0) | (t.valid ? 8 : 0);
    InterlockedExchange(&rtstream::g_hdr->flags, fl);

    uint32_t hz = rtstream::g_hdr->want_obs_hz;
    LONG64 interval = (hz == 0 || hz >= 60) ? 1 : (LONG64)(60u / hz);
    if (interval < 1)
        interval = 1;
    bool stateEdge = (curMode != rtstream::g_prevMode) || (curMenu != rtstream::g_prevMenu) ||
                     (curFade != rtstream::g_prevFade) || (curCell != rtstream::g_prevCell) ||
                     (curTarget != rtstream::g_prevTarget);
    if (t.valid && (stateEdge || rtstream::g_forceFullObs || (tick - rtstream::g_lastObsTick) >= interval)) {
        bool wantPoss = rtstream::g_forceFullObs || (curMode != 1) || (rtstream::g_prevMode != 1) ||
                        ((tick - rtstream::g_lastPossTick) >= 60);
        rtstream::WriteJsonObs(t, tick, wantPoss);
        rtstream::g_lastObsTick = tick;
        if (wantPoss)
            rtstream::g_lastPossTick = tick;
        rtstream::g_forceFullObs = false;
        rtstream::g_prevMode = curMode;
        rtstream::g_prevMenu = curMenu;
        rtstream::g_prevFade = curFade;
        rtstream::g_prevCell = curCell;
        rtstream::g_prevTarget = curTarget;
    }

    rtstream::ApplyControllerInputs(now.QuadPart);
}

// H-170 debug knob (env only, no runner flag): VIBQA_REAL_FRAME_US=<us> holds each present until <us> of
// REAL time has passed since the previous one (a real frame-time floor; the virtual clock is untouched), to
// imitate a loaded host. VIBQA_REAL_FRAME_FROM/TO limit it to world-relative frames [from, to) (default:
// every frame, also before the world anchor). Unset (0) does nothing.
static LONG64 g_capUs = 0, g_capFrom = LLONG_MIN, g_capTo = LLONG_MAX;
static LONGLONG g_capLast = 0;
static void RealFrameFloor() {
    if (g_capUs <= 0)
        return;
    LONG64 rel = g_worldAnchored ? (g_frame - g_worldAnchorFrame) : LLONG_MIN + 1;
    if (g_capFrom != LLONG_MIN || g_capTo != LLONG_MAX) {
        if (!g_worldAnchored || rel < g_capFrom || rel >= g_capTo) {
            LARGE_INTEGER n; QueryPerformanceCounter(&n); g_capLast = n.QuadPart;
            return;
        }
    }
    LONGLONG period = g_capUs * g_realQpf / 1000000LL;
    for (;;) {
        LARGE_INTEGER n; QueryPerformanceCounter(&n);
        LONGLONG left = g_capLast + period - n.QuadPart;
        if (!g_capLast || left <= 0) { g_capLast = n.QuadPart; return; }
        LONGLONG ms = left * 1000LL / g_realQpf;
        if (ms >= 2) Sleep((DWORD)(ms - 1)); else YieldProcessor();
    }
}

// One shim frame ends: the per-frame work, then g_frame advances. Called under g_frameEndCs at a present
// (the main thread's, or any thread's before rt mode) or, in rt mode (H-280), at the main loop's pump.
static void EndShimFrame() {
    ApplyHarnessShots();
    CheckWorldAnchor();
    StepVirtualAudio();
    EmitStateTelemetry();
    UpdateLoadPause();
    if (g_realQuitDelivered && !g_exitSent) {
        ++g_postQuitPresents;
        ShimLog("post_quit_present: f=%lld rel=%lld quit_frame=%lld count=%d",
                (long long)g_frame,
                (long long)(g_worldAnchored ? g_frame - g_worldAnchorFrame : -1),
                (long long)g_quitDeliveredFrame, g_postQuitPresents);
    }
    SchedOnPresent();
    AdvanceRetailClock(g_frame + 1);
    LONG64 nextFrame = InterlockedIncrement64(&g_frame);
    ++g_mtAllEnds;
    if (GetCurrentThreadId() == g_mainTid)
        ++g_mtMainEnds;
    if (g_worldAnchored && g_exitFrame >= 0 && !g_exitSent) {
        LONG64 rel = nextFrame - g_worldAnchorFrame - g_pausedFrames;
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

// H-280: is this SDL_PumpEvents call the main loop's (WinMain -> port::PumpEvents -> SDL_PumpEvents)?
// `callers` are the return addresses of the caller of Shim_SDL_PumpEvents and of its caller; WinMain is the
// first or the second depending on whether port::PumpEvents was inlined. Pumps inside a frame (loading,
// model loader waits, message boxes) are reached through Main::OnIdle and never return into WinMain directly.
static bool IsMainLoopPump(void* const* callers, USHORT n) {
    static int s_logged = 0;
    bool hit = false;
    for (USHORT i = 0; i < n; ++i) {
        uintptr_t a = (uintptr_t)callers[i];
        if (a >= g_mainLoopLo && a < g_mainLoopHi)
            hit = true;
    }
    if (s_logged < 12) {
        static uintptr_t s_seen[12][2];
        uintptr_t base = (uintptr_t)GetModuleHandleA(nullptr);
        uintptr_t c0 = n > 0 ? (uintptr_t)callers[0] - base : 0, c1 = n > 1 ? (uintptr_t)callers[1] - base : 0;
        bool known = false;
        for (int i = 0; i < s_logged; ++i)
            if (s_seen[i][0] == c0 && s_seen[i][1] == c1)
                known = true;
        if (!known) {
            s_seen[s_logged][0] = c0;
            s_seen[s_logged][1] = c1;
            ++s_logged;
            ShimLog("main_thread_clock: pump caller rva=0x%llX,0x%llX main_loop=%d f=%lld",
                    (unsigned long long)c0, (unsigned long long)c1, (int)hit, (long long)g_frame);
        }
    }
    return hit;
}

// H-280, main thread, at the main loop's pump: end the OnIdle that just finished if no present ended it.
static void MainLoopPump() {
    ++g_mtPumps;
    EnterCriticalSection(&g_frameEndCs);
    if (g_mtIdleOpen && g_mtMainEnds == 0) {
        if (!g_rtMode) {
            // This OnIdle's job counts unless its present already ran (and ended the frame) before the latch.
            g_rtJobs = 0;
            InterlockedExchange64(&g_mtRtPresents, 0);
            InterlockedExchange(&g_rtMode, 1);
            ShimLog("main_thread_clock: rt mode from f=%lld rel=%lld (Main::OnIdle ended without a main-thread "
                    "present; off-main frame end already=%d)",
                    (long long)g_frame, (long long)(g_worldAnchored ? g_frame - g_worldAnchorFrame : -1),
                    (int)(g_mtAllEnds != 0));
        }
        // Before the latch the render thread may already have ended this OnIdle's frame at its present.
        if (g_mtAllEnds == 0) {
            ++g_rtJobs;
            EndShimFrame();
            if ((++g_mtPumpEnds % 1000) == 0)
                ShimLog("main_thread_clock: f=%lld pump_ends=%lld pumps=%lld rt_presents=%lld jobs=%lld "
                        "shot_sync_waits=%lld timeouts=%lld",
                        (long long)g_frame, (long long)g_mtPumpEnds, (long long)g_mtPumps,
                        (long long)g_mtRtPresents, (long long)g_rtJobs, (long long)g_rtSyncWaits,
                        (long long)g_rtSyncTimeouts);
        }
    }
    g_mtIdleOpen = false;
    g_mtMainEnds = 0;
    g_mtAllEnds = 0;
    LeaveCriticalSection(&g_frameEndCs);
}

static void InitMainThreadClock() {
    char buf[16] = {};
    bool off = GetEnvironmentVariableA("VIBQA_MAIN_THREAD_CLOCK", buf, sizeof(buf)) > 0 && buf[0] == '0';
    uintptr_t exeBase = (uintptr_t)GetModuleHandleA(nullptr);
    if (g_rvaMainLoop && g_mainLoopSize) {
        g_mainLoopLo = exeBase + (uintptr_t)g_rvaMainLoop;
        g_mainLoopHi = g_mainLoopLo + (uintptr_t)g_mainLoopSize;
    }
    if (g_rvaHarnessTick && g_harnessTickSize) {
        g_mtHarnessLo = exeBase + (uintptr_t)g_rvaHarnessTick;
        g_mtHarnessHi = g_mtHarnessLo + (uintptr_t)g_harnessTickSize;
    }
    g_mtClock = g_enabled && !off && g_mainLoopLo && g_mtHarnessLo;
    char sbuf[16] = {};
    g_rtSync = !(GetEnvironmentVariableA("VIBQA_RT_SHOT_SYNC", sbuf, sizeof(sbuf)) > 0 && sbuf[0] == '0');
    ShimLog("main_thread_clock: enabled=%d%s shot_sync=%d main_loop=0x%llX..0x%llX harness_tick=0x%llX..0x%llX",
            (int)g_mtClock, off ? " (VIBQA_MAIN_THREAD_CLOCK=0)" : "", (int)g_rtSync,
            (unsigned long long)g_mainLoopLo, (unsigned long long)g_mainLoopHi,
            (unsigned long long)g_mtHarnessLo, (unsigned long long)g_mtHarnessHi);
}

static int32_t __stdcall HkVkQueuePresentKHR(void* queue, const void* pPresentInfo) {
    if (g_enabled) RealFrameFloor();
    LONG64 vkPresNum = InterlockedIncrement64(&vkcap::g_presentSeq);
    if (vkcap::g_shotCount > 0 && vkcap::WantFrame(vkPresNum)) {
        vkcap::CaptureBeforePresent(queue, (const vkcap::VkPresentInfoKHR*)pPresentInfo, vkPresNum);
    }
    if (g_turn) {
        // Startup movies present on a decoder thread outside interactive turns.
        // Refuse every off-main turn capture, including title and creation menus.
        if (GetCurrentThreadId() != g_mainTid &&
            (!g_turnNewGame || g_turnEnteredWorld || vkcap::g_turnShotArmed))
            g_turnPresentOffMain = true;   // TurnGate refuses: state and image would not be the same frame
        if (vkcap::g_turnShotArmed) {
            char shotPath[MAX_PATH] = {};
            strncpy_s(shotPath, sizeof(shotPath), vkcap::g_turnShotPath, _TRUNCATE);
            vkcap::g_turnShotArmed = false;
            bool ok = vkcap::CaptureBeforePresent(queue, (const vkcap::VkPresentInfoKHR*)pPresentInfo, vkPresNum,
                                                  shotPath);
            vkcap::g_turnShotOk = ok ? 1 : 0;
            ShimLog("TURN capture f=%lld present=%lld ok=%d", (long long)g_frame, (long long)vkPresNum, (int)ok);
        }
        if (g_turnError[0] && !g_exitSent && g_turnState != TS_EXIT)
            TurnExit("gate_error");   // an init-time gate error: quit through the normal exit path
    }
    vkcap::VkPresentInfoKHR livePresent;
    pPresentInfo = livevid::BeforePresent(queue, pPresentInfo, &livePresent);
    LARGE_INTEGER t0, t1;
    QueryPerformanceCounter(&t0);
    int32_t r = g_realVkQueuePresentKHR(queue, pPresentInfo);
    QueryPerformanceCounter(&t1);
    if (g_enabled) {
        if (!g_presentQpcFreq) {
            LARGE_INTEGER fq;
            QueryPerformanceFrequency(&fq);
            g_presentQpcFreq = fq.QuadPart;
        }
        LONG64 inside = t1.QuadPart - t0.QuadPart;
        g_presentInSum += inside;
        if (inside > g_presentInMax) g_presentInMax = inside;
        if (g_presentLastEnd) g_presentPeriodSum += t1.QuadPart - g_presentLastEnd;
        g_presentLastEnd = t1.QuadPart;
        if (++g_presentWindowCount == 1000) {
            double toMs = 1000.0 / (double)g_presentQpcFreq;
            LONG64 fenceSum = InterlockedExchange64(&g_fenceWaitSum, 0);
            LONG64 acqSum = InterlockedExchange64(&g_acquireWaitSum, 0);
            ShimLog("present_time: f=%lld in_avg_ms=%.3f in_max_ms=%.3f frame_avg_ms=%.3f fence_ms_per_frame=%.3f acquire_ms_per_frame=%.3f",
                    (long long)g_frame, g_presentInSum * toMs / 1000.0, g_presentInMax * toMs,
                    g_presentPeriodSum * toMs / 1000.0, fenceSum * toMs / 1000.0, acqSum * toMs / 1000.0);
            g_presentWindowCount = 0;
            g_presentInSum = g_presentInMax = g_presentPeriodSum = 0;
        }
        g_sawVkPresent = true;
        if (GetCurrentThreadId() == g_mainTid) {
            EnterCriticalSection(&g_frameEndCs);
            EndShimFrame();
            LeaveCriticalSection(&g_frameEndCs);
        } else if (g_rtMode) {
            InterlockedIncrement64(&g_mtRtPresents);   // H-280: the main thread ends this frame
        } else {
            EnterCriticalSection(&g_frameEndCs);
            if (g_rtMode)
                InterlockedIncrement64(&g_mtRtPresents);
            else
                EndShimFrame();
            LeaveCriticalSection(&g_frameEndCs);
        }
    }
    return r;
}

typedef void (__stdcall *PFN_vkCmdDrawIndexed)(void* cmd, uint32_t indexCount, uint32_t instanceCount,
                                               uint32_t firstIndex, int32_t vertexOffset, uint32_t firstInstance);
static PFN_vkCmdDrawIndexed g_realVkCmdDrawIndexed = nullptr;
static int g_rtDrawDelayUs = -1;
static volatile LONG g_rtDrawCounter = 0;

static void InitRtDrawDelay() {
    if (g_rtDrawDelayUs >= 0) return;
    char buf[32] = {};
    DWORD n = GetEnvironmentVariableA("VIBQA_RT_DRAW_DELAY_US", buf, sizeof(buf));
    g_rtDrawDelayUs = (n > 0 && n < sizeof(buf)) ? atoi(buf) : 0;
    if (g_rtDrawDelayUs < 0) g_rtDrawDelayUs = 0;
}

static void __stdcall HkVkCmdDrawIndexed(void* cmd, uint32_t indexCount, uint32_t instanceCount,
                                         uint32_t firstIndex, int32_t vertexOffset, uint32_t firstInstance) {
    if (g_rtDrawDelayUs > 0 && GetCurrentThreadId() != g_mainTid) {
        // Yield/pace every 32 draws on the non-main render/worker thread so Main::OnIdle()
        // reliably overlaps FinishAccumulating() even on fast GPUs (e.g. RTX 4090).
        if ((InterlockedIncrement(&g_rtDrawCounter) & 31) == 0) {
            LARGE_INTEGER freq, t0, t1;
            QueryPerformanceFrequency(&freq);
            QueryPerformanceCounter(&t0);
            LONGLONG waitTicks = (freq.QuadPart * (LONGLONG)g_rtDrawDelayUs) / 1000000LL;
            do {
                SwitchToThread();
                QueryPerformanceCounter(&t1);
            } while (t1.QuadPart - t0.QuadPart < waitTicks);
        }
    }
    g_realVkCmdDrawIndexed(cmd, indexCount, instanceCount, firstIndex, vertexOffset, firstInstance);
}

static PFN_vkVoidFunction __stdcall HkVkGetDeviceProcAddr(void* device, const char* pName) {
    PFN_vkVoidFunction fn = g_realVkGetDeviceProcAddr(device, pName);
    if (!fn || !pName)
        return fn;
    InitRtDrawDelay();
    if (g_rtDrawDelayUs > 0 && strcmp(pName, "vkCmdDrawIndexed") == 0) {
        g_realVkCmdDrawIndexed = (PFN_vkCmdDrawIndexed)fn;
        ShimLog("vk: hooked vkCmdDrawIndexed (VIBQA_RT_DRAW_DELAY_US=%d)", g_rtDrawDelayUs);
        return (PFN_vkVoidFunction)HkVkCmdDrawIndexed;
    }
    if (strcmp(pName, "vkQueuePresentKHR") == 0) {
        g_realVkQueuePresentKHR = (PFN_vkQueuePresentKHR)fn;
        ShimLog("vk: hooked vkQueuePresentKHR via vkGetDeviceProcAddr");
        return (PFN_vkVoidFunction)HkVkQueuePresentKHR;
    }
    if (strcmp(pName, "vkWaitForFences") == 0) {
        g_realVkWaitForFences = (PFN_vkWaitForFences)fn;
        return (PFN_vkVoidFunction)HkVkWaitForFences;
    }
    if (strcmp(pName, "vkAcquireNextImageKHR") == 0) {
        g_realVkAcquireNextImageKHR = (PFN_vkAcquireNextImageKHR)fn;
        return (PFN_vkVoidFunction)HkVkAcquireNextImageKHR;
    }
    if (vkcap::g_shotCount > 0 || vkcap::g_turnHooks) {
        if (strcmp(pName, "vkCreateSwapchainKHR") == 0) {
            vkcap::g_realCreateSwapchain = (vkcap::PFN_vkCreateSwapchainKHR)fn;
            return (PFN_vkVoidFunction)vkcap::HkCreateSwapchainKHR;
        }
        if (strcmp(pName, "vkDestroySwapchainKHR") == 0) {
            vkcap::g_realDestroySwapchain = (vkcap::PFN_vkDestroySwapchainKHR)fn;
            return (PFN_vkVoidFunction)vkcap::HkDestroySwapchainKHR;
        }
        if (strcmp(pName, "vkGetSwapchainImagesKHR") == 0) {
            vkcap::g_realGetSwapchainImages = (vkcap::PFN_vkGetSwapchainImagesKHR)fn;
            return (PFN_vkVoidFunction)vkcap::HkGetSwapchainImagesKHR;
        }
    }
    return fn;
}

static PFN_vkVoidFunction __stdcall HkVkGetInstanceProcAddr(void* instance, const char* pName) {
    if (instance)
        vkcap::g_instance = instance;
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
    if ((vkcap::g_shotCount > 0 || vkcap::g_turnHooks) && strcmp(pName, "vkCreateDevice") == 0) {
        vkcap::g_realCreateDevice = (vkcap::PFN_vkCreateDevice)fn;
        return (PFN_vkVoidFunction)vkcap::HkCreateDevice;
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

// ---- H-69 thread scheduler install (after VIBQA_PDB_RVAS was parsed) ----
static void InstallThreadSched() {
    char modeBuf[32] = {};
    if (GetEnvironmentVariableA("VIBQA_THREAD_MODE", modeBuf, sizeof(modeBuf)) == 0 ||
        _stricmp(modeBuf, "sched") != 0)
        return;
    g_schedRequested = true;
    char buf[32] = {};
    if (GetEnvironmentVariableA("VIBQA_THREAD_ROUNDS", buf, sizeof(buf)) > 0) {
        int n = atoi(buf);
        if (n >= 1 && n <= 100000)
            g_schedRounds = n;
    }
    memset(buf, 0, sizeof(buf));
    if (GetEnvironmentVariableA("VIBQA_THREAD_PROBE_MS", buf, sizeof(buf)) > 0) {
        int n = atoi(buf);
        if (n >= 0 && n <= 50)
            g_schedProbeMs = (DWORD)n;
    }
    if (g_numSchedProcs == 0) {
        ShimLog("thread_sched: requested but no thread_proc_* RVAs in VIBQA_PDB_RVAS; scheduler off");
        return;
    }
    int ok = 0;
    bool okCreate = PatchExeIat("KERNEL32.dll", "CreateThread", (void*)HkCreateThread, (void**)&g_realCreateThread);
    ok += okCreate ? 1 : 0;
    ok += PatchExeIat("KERNEL32.dll", "ResumeThread", (void*)HkResumeThread, (void**)&g_realResumeThread) ? 1 : 0;
    ok += PatchExeIat("KERNEL32.dll", "Sleep", (void*)HkSleep, (void**)&g_realSleep) ? 1 : 0;
    ok += PatchExeIat("KERNEL32.dll", "SleepEx", (void*)HkSleepEx, (void**)&g_realSleepEx) ? 1 : 0;
    ok += PatchExeIat("KERNEL32.dll", "SwitchToThread", (void*)HkSwitchToThread, (void**)&g_realSwitchToThread) ? 1 : 0;
    ok += PatchExeIat("KERNEL32.dll", "WaitForSingleObject", (void*)HkWaitForSingleObject, (void**)&g_realWfso) ? 1 : 0;
    ok += PatchExeIat("KERNEL32.dll", "WaitForSingleObjectEx", (void*)HkWaitForSingleObjectEx, (void**)&g_realWfsoEx) ? 1 : 0;
    ok += PatchExeIat("KERNEL32.dll", "WaitForMultipleObjects", (void*)HkWaitForMultipleObjects, (void**)&g_realWfmo) ? 1 : 0;
    ok += PatchExeIat("KERNEL32.dll", "EnterCriticalSection", (void*)HkEnterCriticalSection, (void**)&g_realEnterCs) ? 1 : 0;
    ok += PatchExeIat("KERNEL32.dll", "AcquireSRWLockExclusive", (void*)HkAcquireSRWLockExclusive, (void**)&g_realAcquireSrwExcl) ? 1 : 0;
    ok += PatchExeIat("KERNEL32.dll", "AcquireSRWLockShared", (void*)HkAcquireSRWLockShared, (void**)&g_realAcquireSrwShared) ? 1 : 0;
    ok += PatchExeIat("KERNEL32.dll", "SleepConditionVariableSRW", (void*)HkSleepConditionVariableSRW, (void**)&g_realSleepCvSrw) ? 1 : 0;
    // Imports the exe does not have keep the real API (the hooks call these pointers unconditionally).
    if (!g_realCreateThread) g_realCreateThread = CreateThread;
    if (!g_realResumeThread) g_realResumeThread = ResumeThread;
    if (!g_realSleep) g_realSleep = Sleep;
    if (!g_realSleepEx) g_realSleepEx = SleepEx;
    if (!g_realSwitchToThread) g_realSwitchToThread = SwitchToThread;
    if (!g_realWfso) g_realWfso = WaitForSingleObject;
    if (!g_realWfsoEx) g_realWfsoEx = WaitForSingleObjectEx;
    if (!g_realWfmo) g_realWfmo = WaitForMultipleObjects;
    if (!g_realEnterCs) g_realEnterCs = EnterCriticalSection;
    if (!g_realAcquireSrwExcl) g_realAcquireSrwExcl = AcquireSRWLockExclusive;
    if (!g_realAcquireSrwShared) g_realAcquireSrwShared = AcquireSRWLockShared;
    if (!g_realSleepCvSrw) g_realSleepCvSrw = SleepConditionVariableSRW;
    // Without the CreateThread hook no thread is ever scheduled; the other hooks then only pass through.
    g_sched = okCreate;
    char procs[256] = {};
    for (int i = 0; i < g_numSchedProcs; ++i) {
        char one[80];
        _snprintf_s(one, sizeof(one), _TRUNCATE, "%s%s=0x%llX", i ? "," : "", g_schedProcNames[i],
                    (unsigned long long)g_schedProcRvas[i]);
        strncat_s(procs, sizeof(procs), one, _TRUNCATE);
    }
    ShimLog("thread_sched: init enabled=%d hooks=%d/12 rounds=%d probe_ms=%lu procs=%s", (int)g_sched, ok,
            g_schedRounds, (unsigned long)g_schedProbeMs, procs);
    if (g_sched) {
        HANDLE wd = CreateThread(nullptr, 0, SchedWatchdog, nullptr, 0, nullptr);
        if (wd)
            CloseHandle(wd);
    }
}

// ---- H-170 drain hooks (only the workers' own calls are tracked; every call passes through) ----
static DWORD WINAPI DrainTramp(LPVOID p) {
    DrainWorker* w = (DrainWorker*)p;
    t_dw = w;
    w->tid = GetCurrentThreadId();
    w->alive = 1;
    DWORD r = w->fn(w->prm);
    w->alive = 0;
    return r;
}

static HANDLE WINAPI DrHkCreateThread(LPSECURITY_ATTRIBUTES sa, SIZE_T ss, LPTHREAD_START_ROUTINE fn, LPVOID prm,
                                      DWORD fl, LPDWORD tid) {
    uintptr_t base = (uintptr_t)GetModuleHandleA(nullptr);
    int proc = -1;
    if (base && (uintptr_t)fn >= base)
        for (int i = 0; i < g_nDrainRvas; ++i)
            if (g_drainRvas[i] == (uint64_t)((uintptr_t)fn - base))
                proc = i;
    if (proc < 0 || g_ndw >= 16)
        return g_realCreateThread(sa, ss, fn, prm, fl, tid);
    LONG slot = InterlockedIncrement(&g_ndw) - 1;
    DrainWorker* w = &g_dw[slot];
    w->fn = fn;
    w->prm = prm;
    w->proc = proc;
    ShimLog("drain: worker %ld rva=0x%llX f=%lld suspended=%d", (long)slot, (unsigned long long)g_drainRvas[proc],
            (long long)g_frame, (int)((fl & CREATE_SUSPENDED) != 0));
    return g_realCreateThread(sa, ss, DrainTramp, w, fl, tid);
}

static DWORD WINAPI DrHkWfso(HANDLE h, DWORD ms) {
    DrainWorker* w = DrainSelf();
    if (!w || ms == 0)
        return g_realWfso(h, ms);
    DWORD r = g_realWfso(h, 0);
    if (r != WAIT_TIMEOUT)
        return r;
    DrainEnter(w, 1, &h, FALSE);
    r = g_realWfso(h, ms);
    DrainLeave(w);
    return r;
}

static DWORD WINAPI DrHkWfsoEx(HANDLE h, DWORD ms, BOOL alertable) {
    DrainWorker* w = DrainSelf();
    if (!w || ms == 0)
        return g_realWfsoEx(h, ms, alertable);
    DWORD r = g_realWfsoEx(h, 0, alertable);
    if (r != WAIT_TIMEOUT)
        return r;
    DrainEnter(w, 1, &h, FALSE);
    r = g_realWfsoEx(h, ms, alertable);
    DrainLeave(w);
    return r;
}

static DWORD WINAPI DrHkWfmo(DWORD n, const HANDLE* hs, BOOL all, DWORD ms) {
    DrainWorker* w = DrainSelf();
    if (!w || ms == 0)
        return g_realWfmo(n, hs, all, ms);
    DWORD r = g_realWfmo(n, hs, all, 0);
    if (r != WAIT_TIMEOUT)
        return r;
    DrainEnter(w, n, hs, all);
    r = g_realWfmo(n, hs, all, ms);
    DrainLeave(w);
    return r;
}

static VOID WINAPI DrHkEnterCs(LPCRITICAL_SECTION cs) {
    DrainWorker* w = DrainSelf();
    if (!w) {
        g_realEnterCs(cs);
        return;
    }
    if (TryEnterCriticalSection(cs))
        return;
    w->waitCs = cs;
    DrainEnter(w, 0, nullptr, FALSE);
    g_realEnterCs(cs);
    w->waitCs = nullptr;
    DrainLeave(w);
}

static VOID WINAPI DrHkSleep(DWORD ms) {
    DrainWorker* w = DrainSelf();
    if (!w || ms == 0) {
        g_realSleep(FlowSleepMs(ms));
        SleptOnFrameClock(ms);
        return;
    }
    DrainEnter(w, 0, nullptr, FALSE);
    g_realSleep(ms);
    DrainLeave(w);
}

static DWORD WINAPI DrHkSleepEx(DWORD ms, BOOL alertable) {
    DrainWorker* w = DrainSelf();
    if (!w || ms == 0)
        return g_realSleepEx(FlowSleepMs(ms), alertable);
    DrainEnter(w, 0, nullptr, FALSE);
    DWORD r = g_realSleepEx(ms, alertable);
    DrainLeave(w);
    return r;
}

static BOOL WINAPI DrHkSleepCvSrw(PCONDITION_VARIABLE cv, PSRWLOCK l, DWORD ms, ULONG flags) {
    DrainWorker* w = DrainSelf();
    if (!w || ms == 0)
        return g_realSleepCvSrw(cv, l, ms, flags);
    w->waitCv = cv;
    DrainEnter(w, 0, nullptr, FALSE);
    BOOL r = g_realSleepCvSrw(cv, l, ms, flags);
    w->waitCv = nullptr;
    DrainLeave(w);
    return r;
}

// A signal makes the workers waiting on that object runnable: mark them woken (not idle) until they leave
// the wait, so the drain cannot pass while a woken worker is still waiting to be scheduled.
static void DrainMarkHandle(HANDLE h) {
    LONG n = g_ndw;
    for (LONG i = 0; i < n; ++i) {
        DrainWorker* w = &g_dw[i];
        if (!w->inWait)
            continue;
        LONG k = w->nWaitH;
        for (LONG j = 0; j < k; ++j)
            if (w->waitH[j] == h)
                DrainMarkWoken(w);
    }
}

static void DrainMarkCv(PCONDITION_VARIABLE cv) {
    LONG n = g_ndw;
    for (LONG i = 0; i < n; ++i)
        if (g_dw[i].inWait && g_dw[i].waitCv == cv)
            DrainMarkWoken(&g_dw[i]);
}

typedef BOOL (WINAPI *PFN_ReleaseSemaphore)(HANDLE, LONG, LPLONG);
typedef BOOL (WINAPI *PFN_SetEvent)(HANDLE);
typedef VOID (WINAPI *PFN_WakeCv)(PCONDITION_VARIABLE);
static PFN_ReleaseSemaphore g_realReleaseSem = nullptr;
static PFN_SetEvent g_realSetEvent = nullptr;
static PFN_WakeCv g_realWakeCv = nullptr, g_realWakeAllCv = nullptr;

static BOOL WINAPI DrHkReleaseSemaphore(HANDLE h, LONG n, LPLONG prev) {
    DrainMarkHandle(h);
    BOOL r = g_realReleaseSem(h, n, prev);
    DrainMarkHandle(h);
    return r;
}

static BOOL WINAPI DrHkSetEvent(HANDLE h) {
    DrainMarkHandle(h);
    BOOL r = g_realSetEvent(h);
    DrainMarkHandle(h);
    return r;
}

static VOID WINAPI DrHkWakeCv(PCONDITION_VARIABLE cv) {
    DrainMarkCv(cv);
    g_realWakeCv(cv);
    DrainMarkCv(cv);
}

static VOID WINAPI DrHkWakeAllCv(PCONDITION_VARIABLE cv) {
    DrainMarkCv(cv);
    g_realWakeAllCv(cv);
    DrainMarkCv(cv);
}

static void InstallDrain() {
    char buf[256] = {};
    if (GetEnvironmentVariableA("VIBQA_DRAIN", buf, sizeof(buf)) == 0 || strcmp(buf, "1") != 0)
        return;
    if (g_schedRequested) {
        ShimLog("drain: not with VIBQA_THREAD_MODE=sched");
        return;
    }
    memset(buf, 0, sizeof(buf));
    GetEnvironmentVariableA("VIBQA_DRAIN_PROCS", buf, sizeof(buf));
    for (char* p = buf; *p && g_nDrainRvas < 8;) {
        char* e = nullptr;
        unsigned long long v = _strtoui64(p, &e, 16);
        if (e == p)
            break;
        g_drainRvas[g_nDrainRvas++] = v;
        p = e;
        while (*p == ',' || *p == ' ')
            ++p;
    }
    // Default: the worker start routines the runner resolved from the PDB (VIBQA_PDB_RVAS "thread_proc_*").
    const char* procSrc = "VIBQA_DRAIN_PROCS";
    if (g_nDrainRvas == 0) {
        procSrc = "thread_proc_*";
        for (int i = 0; i < g_numSchedProcs && g_nDrainRvas < 8; ++i)
            g_drainRvas[g_nDrainRvas++] = g_schedProcRvas[i];
    }
    memset(buf, 0, sizeof(buf));
    if (GetEnvironmentVariableA("VIBQA_DRAIN_TIMEOUT_MS", buf, sizeof(buf)) > 0)
        g_drainTimeoutMs = (DWORD)atoi(buf);
    // The drain point is the first HarnessTick QPC read of each frame, so it needs HarnessTick's range
    // (load-pause / Retail clock set the same range later; they only re-set it to the same values).
    if (!g_harnessTickLo && g_rvaHarnessTick && g_harnessTickSize) {
        uintptr_t exeBase = (uintptr_t)GetModuleHandleA(nullptr);
        g_harnessTickLo = exeBase + (uintptr_t)g_rvaHarnessTick;
        g_harnessTickHi = g_harnessTickLo + (uintptr_t)g_harnessTickSize;
    }
    if (g_nDrainRvas == 0 || !g_harnessTickLo) {
        ShimLog("drain: init enabled=0 (procs=%d harness_tick=0x%llX); needs thread_proc_* RVAs and harness_tick",
                g_nDrainRvas, (unsigned long long)g_harnessTickLo);
        return;
    }
    HMODULE nt = GetModuleHandleA("ntdll.dll");
    g_ntQuerySemaphore = (PFN_NtQueryObjState)GetProcAddress(nt, "NtQuerySemaphore");
    g_ntQueryEvent = (PFN_NtQueryObjState)GetProcAddress(nt, "NtQueryEvent");
    int ok = 0;
    bool okCreate = PatchExeIat("KERNEL32.dll", "CreateThread", (void*)DrHkCreateThread, (void**)&g_realCreateThread);
    ok += okCreate;
    ok += PatchExeIat("KERNEL32.dll", "WaitForSingleObject", (void*)DrHkWfso, (void**)&g_realWfso);
    ok += PatchExeIat("KERNEL32.dll", "WaitForSingleObjectEx", (void*)DrHkWfsoEx, (void**)&g_realWfsoEx);
    ok += PatchExeIat("KERNEL32.dll", "WaitForMultipleObjects", (void*)DrHkWfmo, (void**)&g_realWfmo);
    ok += PatchExeIat("KERNEL32.dll", "Sleep", (void*)DrHkSleep, (void**)&g_realSleep);
    ok += PatchExeIat("KERNEL32.dll", "SleepEx", (void*)DrHkSleepEx, (void**)&g_realSleepEx);
    ok += PatchExeIat("KERNEL32.dll", "SleepConditionVariableSRW", (void*)DrHkSleepCvSrw, (void**)&g_realSleepCvSrw);
    ok += PatchExeIat("KERNEL32.dll", "EnterCriticalSection", (void*)DrHkEnterCs, (void**)&g_realEnterCs);
    if (!g_realEnterCs) g_realEnterCs = EnterCriticalSection;
    int okSig = 0;
    okSig += PatchExeIat("KERNEL32.dll", "ReleaseSemaphore", (void*)DrHkReleaseSemaphore, (void**)&g_realReleaseSem);
    okSig += PatchExeIat("KERNEL32.dll", "SetEvent", (void*)DrHkSetEvent, (void**)&g_realSetEvent);
    okSig += PatchExeIat("KERNEL32.dll", "WakeConditionVariable", (void*)DrHkWakeCv, (void**)&g_realWakeCv);
    okSig += PatchExeIat("KERNEL32.dll", "WakeAllConditionVariable", (void*)DrHkWakeAllCv, (void**)&g_realWakeAllCv);
    if (!g_realReleaseSem) g_realReleaseSem = ReleaseSemaphore;
    if (!g_realSetEvent) g_realSetEvent = SetEvent;
    if (!g_realWakeCv) g_realWakeCv = WakeConditionVariable;
    if (!g_realWakeAllCv) g_realWakeAllCv = WakeAllConditionVariable;
    ShimLog("drain: signal hooks=%d/4", okSig);
    if (!g_realCreateThread) g_realCreateThread = CreateThread;
    if (!g_realWfso) g_realWfso = WaitForSingleObject;
    if (!g_realWfsoEx) g_realWfsoEx = WaitForSingleObjectEx;
    if (!g_realWfmo) g_realWfmo = WaitForMultipleObjects;
    if (!g_realSleep) g_realSleep = Sleep;
    if (!g_realSleepEx) g_realSleepEx = SleepEx;
    if (!g_realSleepCvSrw) g_realSleepCvSrw = SleepConditionVariableSRW;
    // Worker threads the game started before this (delay-loaded) shim: adopt them by start address.
    {
        typedef LONG (NTAPI *PFN_NtQIT)(HANDLE, int, PVOID, ULONG, PULONG);
        PFN_NtQIT qit = (PFN_NtQIT)GetProcAddress(nt, "NtQueryInformationThread");
        uintptr_t base = (uintptr_t)GetModuleHandleA(nullptr);
        HANDLE snap = CreateToolhelp32Snapshot(TH32CS_SNAPTHREAD, 0);
        if (snap != INVALID_HANDLE_VALUE && qit) {
            THREADENTRY32 te = {};
            te.dwSize = sizeof(te);
            DWORD pid = GetCurrentProcessId();
            for (BOOL more = Thread32First(snap, &te); more; more = Thread32Next(snap, &te)) {
                if (te.th32OwnerProcessID != pid)
                    continue;
                HANDLE th = OpenThread(THREAD_QUERY_INFORMATION, FALSE, te.th32ThreadID);
                if (!th)
                    continue;
                PVOID start = nullptr;
                qit(th, 9 /* ThreadQuerySetWin32StartAddress */, &start, sizeof(start), nullptr);
                CloseHandle(th);
                uint64_t rva = ((uintptr_t)start >= base) ? (uint64_t)((uintptr_t)start - base) : 0;
                int proc = -1;
                for (int i = 0; i < g_nDrainRvas; ++i)
                    if (g_drainRvas[i] == rva)
                        proc = i;
                ShimLog("drain: existing thread tid=%lu start=%p exe_rva=0x%llX%s", (unsigned long)te.th32ThreadID, start,
                        (unsigned long long)rva, proc >= 0 ? " ADOPTED" : "");
                if (proc >= 0 && g_ndw < 16) {
                    LONG slot = InterlockedIncrement(&g_ndw) - 1;
                    g_dw[slot].tid = te.th32ThreadID;
                    g_dw[slot].proc = proc;
                    g_dw[slot].alive = 1;
                    g_dw[slot].inWait = 1;   // assumed parked in its task wait (it entered that wait unhooked)
                }
            }
            CloseHandle(snap);
        }
    }
    g_drain = okCreate && g_nDrainRvas > 0;
    char rvas[160] = {};
    for (int i = 0; i < g_nDrainRvas; ++i) {
        char one[24];
        _snprintf_s(one, sizeof(one), _TRUNCATE, "%s0x%llX", i ? "," : "", (unsigned long long)g_drainRvas[i]);
        strncat_s(rvas, sizeof(rvas), one, _TRUNCATE);
    }
    ShimLog("drain: init enabled=%d hooks=%d/8 procs=%d (%s: %s) timeout_ms=%lu ntq=%d/%d adopted=%ld", (int)g_drain,
            ok, g_nDrainRvas, procSrc, rvas, (unsigned long)g_drainTimeoutMs, g_ntQuerySemaphore != nullptr,
            g_ntQueryEvent != nullptr, (long)g_ndw);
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
    g_realSdlShowWindow       = (PFN_SDL_WindowAction)GetProcAddress(g_hRealSdl, "SDL_ShowWindow");
    g_realSdlRaiseWindow      = (PFN_SDL_WindowAction)GetProcAddress(g_hRealSdl, "SDL_RaiseWindow");
    g_realSdlCreateWindow     = (PFN_SDL_CreateWindow)GetProcAddress(g_hRealSdl, "SDL_CreateWindow");
    g_realSdlHasClipboardText = (PFN_SDL_HasClipboardText)GetProcAddress(g_hRealSdl, "SDL_HasClipboardText");
    g_realSdlGetClipboardText = (PFN_SDL_GetClipboardText)GetProcAddress(g_hRealSdl, "SDL_GetClipboardText");
    g_realSdlSetClipboardText = (PFN_SDL_SetClipboardText)GetProcAddress(g_hRealSdl, "SDL_SetClipboardText");
    g_realSdlMalloc           = (PFN_SDL_malloc)GetProcAddress(g_hRealSdl, "SDL_malloc");
    return true;
}

// ---- Exported SDL2 wrappers ----
extern "C" {

void* Shim_SDL_CreateWindow(const char* title, int x, int y, int w, int h, Uint32 flags) {
    EnsureRealSdl();
    if (g_enabled)
        g_mainTid = GetCurrentThreadId();
    // Keep the real Vulkan surface and present clock, without mapping the SDL window.
    if (g_headless)
        flags = (flags & ~SDL_WINDOW_SHOWN) | SDL_WINDOW_HIDDEN;
    void* window = g_realSdlCreateWindow ? g_realSdlCreateWindow(title, x, y, w, h, flags) : nullptr;
    // Query SDL directly before the game-facing flag override below.
    if (g_enabled && window && g_realSdlGetWindowFlags)
        ShimLog("window: headless=%d", (g_realSdlGetWindowFlags(window) & SDL_WINDOW_HIDDEN) != 0);
    return window;
}

void Shim_SDL_ShowWindow(void* window) {
    EnsureRealSdl();
    if (!g_headless && g_realSdlShowWindow)
        g_realSdlShowWindow(window);
}

void Shim_SDL_RaiseWindow(void* window) {
    EnsureRealSdl();
    if (!g_headless && g_realSdlRaiseWindow)
        g_realSdlRaiseWindow(window);
}

int Shim_SDL_SetWindowFullscreen(void* window, Uint32 flags) {
    EnsureRealSdl();
    using SetFullscreen = int (*)(void*, Uint32);
    auto setFullscreen = (SetFullscreen)GetProcAddress(g_hRealSdl, "SDL_SetWindowFullscreen");
    if (!setFullscreen)
        return -1;

    // SDL defers desktop sizing until a hidden window is shown. Give Vulkan the
    // same drawable extent before entering borderless fullscreen. The game
    // reapplies its windowed bounds on exit.
    const Uint32 desktop = 0x00001001u; // SDL_WINDOW_FULLSCREEN_DESKTOP
    if (g_headless && (flags & desktop) == desktop) {
        struct SDL_Rect_Abi { int x, y, w, h; };
        using DisplayIndex = int (*)(void*);
        using DisplayBounds = int (*)(int, SDL_Rect_Abi*);
        using SetSize = void (*)(void*, int, int);
        auto displayIndex = (DisplayIndex)GetProcAddress(g_hRealSdl, "SDL_GetWindowDisplayIndex");
        auto displayBounds = (DisplayBounds)GetProcAddress(g_hRealSdl, "SDL_GetDisplayBounds");
        auto setSize = (SetSize)GetProcAddress(g_hRealSdl, "SDL_SetWindowSize");
        SDL_Rect_Abi bounds = {};
        if (displayIndex && displayBounds && setSize && displayBounds(displayIndex(window), &bounds) == 0)
            setSize(window, bounds.w, bounds.h);
    }
    return setFullscreen(window, flags);
}

void* Shim_SDL_Vulkan_GetVkGetInstanceProcAddr(void) {
    EnsureRealSdl();
    void* realFn = g_realSdlVkGetInstProc ? g_realSdlVkGetInstProc() : nullptr;
    if ((!g_enabled && vkcap::g_shotCount == 0) || !realFn)
        return realFn;
    g_realVkGetInstanceProcAddr = (PFN_vkGetInstanceProcAddr)realFn;
    ShimLog("vk: wrapped SDL_Vulkan_GetVkGetInstanceProcAddr");
    return (void*)HkVkGetInstanceProcAddr;
}

Uint64 Shim_SDL_GetPerformanceCounter(void) {
    EnsureRealSdl();
    if (g_enabled && IsSchedWorkerThread())
        return (Uint64)SchedWorkerQpc();
    if (g_enabled && GetCurrentThreadId() == g_mainTid) {
        if (g_turnNewGame && !g_turnEnteredWorld && g_realSdlGetPerfCounter)
            return g_realSdlGetPerfCounter();
        return (Uint64)GameQpcForFrame(g_frame);
    }
    return g_realSdlGetPerfCounter ? g_realSdlGetPerfCounter() : 0;
}

Uint64 Shim_SDL_GetPerformanceFrequency(void) {
    EnsureRealSdl();
    if (g_enabled && (GetCurrentThreadId() == g_mainTid || IsSchedWorkerThread())) {
        return (Uint64)g_realQpf;
    }
    return g_realSdlGetPerfFreq ? g_realSdlGetPerfFreq() : 10000000ULL;
}

void Shim_SDL_PumpEvents(void) {
    EnsureRealSdl();
    void* callers[2] = {};
    USHORT nCallers = 0;
    if (g_mtClock && GetCurrentThreadId() == g_mainTid)
        nCallers = RtlCaptureStackBackTrace(1, 2, callers, nullptr);
    if (g_realSdlPumpEvents)
        g_realSdlPumpEvents();
    if (g_enabled && GetCurrentThreadId() == g_mainTid) {
        // H-280: end the previous frame here, before this frame's input, as a main-thread present would have.
        if (nCallers && IsMainLoopPump(callers, nCallers))
            MainLoopPump();
        if (g_rtStream) {
            static LONG64 s_rtPumpFrame = -1;
            if (!g_harnessTickLo && s_rtPumpFrame != g_frame) {
                s_rtPumpFrame = g_frame;
                RtStreamOnHarnessTick();
            }
        }
        AdvanceInputScript();
        if (!g_sawVkPresent)
            EmitStateTelemetry();
        if (g_presentOffMain && SchedActive() && !g_rtMode) {
            // Present runs on another thread (RHI worker on): hand the baton over once per pumped frame.
            for (int r = 0; r < g_schedRounds; ++r) {
                InterlockedIncrement64(&g_schedPresentRounds);
                SchedRunWorkersOnce();
            }
        }
    }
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
        if (got <= 0) {
            g_allowRealAltF4Pump = false;
            break;
        }
        if (ev.type == SDL_KEYDOWN_EVENT || ev.type == SDL_KEYUP_EVENT) {
            if (!g_allowRealAltF4Pump)
                continue; // ignore real desktop input during deterministic replay
        } else if (ev.type == SDL_MOUSEMOTION_EVENT || ev.type == SDL_MOUSEBUTTONDOWN_EVENT ||
                   ev.type == SDL_MOUSEBUTTONUP_EVENT || ev.type == SDL_MOUSEWHEEL_EVENT) {
            continue; // ignore real desktop input during deterministic replay
        }
        if (ev.type == SDL_WINDOWEVENT_ID && ev.window.event == SDL_WINDOWEVENT_FOCUS_LOST) {
            continue; // never deactivate window during background QA run
        }
        if (g_allowRealAltF4Pump) {
            if (ev.type == SDL_KEYDOWN_EVENT || ev.type == SDL_KEYUP_EVENT) {
                ShimLog("alt_f4: real_ev type=0x%X sc=%d", (unsigned)ev.type, (int)ev.key.keysym.scancode);
            } else if (ev.type == SDL_WINDOWEVENT_ID) {
                ShimLog("alt_f4: real_ev type=0x%X win_ev=%u", (unsigned)ev.type, (unsigned)ev.window.event);
            } else {
                ShimLog("alt_f4: real_ev type=0x%X", (unsigned)ev.type);
            }
        }
        if (ev.type == SDL_QUIT_EVENT && !g_exitSent) {
            g_realQuitDelivered = true;
            g_quitDeliveredFrame = g_frame;
            ShimLog("alt_f4: real SDL_QUIT delivered at f=%lld rel=%lld",
                    (long long)g_frame,
                    (long long)(g_worldAnchored ? g_frame - g_worldAnchorFrame : -1));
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
    // A movie polls the controls and presents without HarnessTick, so frames shown since the last tick mean
    // that one plays. g_frame does not count them: since H-280 it stands still outside the main loop, and
    // the opening movie ran for two minutes (H-519). Offer Activate for a single poll, as a player taps it.
    // The logos before the title play on a thread of their own, so any thread may ask here.
    if ((g_turnNewGame && !g_turnEnteredWorld) || (g_rtStream && g_rtNewGame && !g_rtEnteredWorld)) {
        const LONG64 shown = vkcap::g_presentSeq, ticked = g_tickPresent, asked = g_skipPresent;
        const bool logos = ticked < 0 && shown >= MOVIE_FRAMES;
        const bool opening = ticked >= 0 && shown - ticked >= MOVIE_FRAMES &&
            (g_rtStream ? g_rtLastMenu == 1001 : g_turnStartMenu == 1001 && !g_turnStartCell);
        if ((logos || opening) && (asked < 0 || shown - asked >= MOVIE_FRAMES) &&
            InterlockedCompareExchange64(&g_skipPresent, shown, asked) == asked) {
            static thread_local Uint8 skip[SDL_NUM_SCANCODES_VAL];
            memcpy(skip, g_keyState, sizeof(skip));
            skip[g_dikToScancode[0x39]] = 1;
            if (opening && !g_rtStream)
                g_introSkipSeq = g_turnSeq;
            ShimLog("%s %s skip requested via Activate f=%lld present=%lld", g_rtStream ? "RTSTREAM" : "TURN",
                    opening ? "opening" : "startup", (long long)g_frame, (long long)shown);
            return skip;
        }
    }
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
        // The game skips drawable-size updates when SDL reports a hidden window.
        if (g_headless)
            flags = (flags & ~SDL_WINDOW_HIDDEN) | SDL_WINDOW_SHOWN;
    }
    return flags;
}

int Shim_SDL_HasClipboardText(void) {
    EnsureRealSdl();
    if (g_enabled && g_synthClipboard != nullptr) {
        return g_synthClipboard[0] != '\0' ? 1 : 0;
    }
    return g_realSdlHasClipboardText ? g_realSdlHasClipboardText() : 0;
}

char* Shim_SDL_GetClipboardText(void) {
    EnsureRealSdl();
    if (g_enabled && g_synthClipboard != nullptr) {
        size_t len = strlen(g_synthClipboard);
        char* out = g_realSdlMalloc ? (char*)g_realSdlMalloc(len + 1) : nullptr;
        if (out) {
            memcpy(out, g_synthClipboard, len + 1);
            return out;
        }
    }
    return g_realSdlGetClipboardText ? g_realSdlGetClipboardText() : nullptr;
}

int Shim_SDL_SetClipboardText(const char* text) {
    EnsureRealSdl();
    if (g_enabled) {
        free(g_synthClipboardOwned);
        g_synthClipboardOwned = nullptr;
        if (text) {
            size_t len = strlen(text);
            g_synthClipboardOwned = (char*)malloc(len + 1);
            if (g_synthClipboardOwned)
                memcpy(g_synthClipboardOwned, text, len + 1);
        }
        g_synthClipboard = g_synthClipboardOwned ? g_synthClipboardOwned : "";
        ShimLog("OUT f=%lld set_clipboard len=%zu text=[%s]",
                (long long)g_frame, strlen(g_synthClipboard), g_synthClipboard);
        return 0;
    }
    return g_realSdlSetClipboardText ? g_realSdlSetClipboardText(text) : -1;
}

} // extern "C"

// ---- Optional low-4GB VA stress reservation (VIBQA_FORCE_HIGH_VA=1) ----
static void ReserveLow4GbAddressSpace() {
    SYSTEM_INFO si = {};
    GetSystemInfo(&si);
    uintptr_t gran = si.dwAllocationGranularity ? (uintptr_t)si.dwAllocationGranularity : 0x10000ULL;
    uintptr_t addr = (uintptr_t)si.lpMinimumApplicationAddress;
    if (addr < 0x10000ULL)
        addr = 0x10000ULL;
    constexpr uintptr_t kFourGb = 0x100000000ULL;

    uint64_t reservedBytes = 0;
    int regions = 0;
    MEMORY_BASIC_INFORMATION mbi = {};
    for (int iter = 0; iter < 4096 && addr < kFourGb; ++iter) {
        if (VirtualQuery((LPCVOID)addr, &mbi, sizeof(mbi)) == 0)
            break;
        uintptr_t regBase = (uintptr_t)mbi.BaseAddress;
        uintptr_t regEnd = regBase + (uintptr_t)mbi.RegionSize;
        if (regEnd <= addr)
            break;
        if (mbi.State == MEM_FREE) {
            uintptr_t resStart = (addr + gran - 1) & ~(gran - 1);
            uintptr_t resEnd = (regEnd < kFourGb ? regEnd : kFourGb) & ~(gran - 1);
            if (resEnd > resStart) {
                SIZE_T sz = (SIZE_T)(resEnd - resStart);
                if (VirtualAlloc((LPVOID)resStart, sz, MEM_RESERVE, PAGE_NOACCESS) != nullptr) {
                    reservedBytes += (uint64_t)sz;
                    ++regions;
                }
            }
        }
        addr = regEnd;
    }
    ShimLog("high_va=1 reserved_mb=%.2f regions=%d",
            (double)reservedBytes / (1024.0 * 1024.0), regions);
}

// ---- DllMain ----
static void InitShim() {
    InitializeCriticalSection(&g_logCs);
    InitializeCriticalSection(&g_alCs);
    InitializeCriticalSection(&g_stateCs);
    InitializeCriticalSection(&g_frameEndCs);
    EnsureRealSdl();

    vkcap::InitFromEnv();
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
    char audioLogBuf[8] = {};
    if (GetEnvironmentVariableA("VIBQA_AUDIO_LOG", audioLogBuf, sizeof(audioLogBuf)) > 0 &&
        audioLogBuf[0] && audioLogBuf[0] != '0')
        g_audioLog = audioLogBuf[0] == '2' ? 2 : 1;
    g_logFile = CreateFileA(logPath, GENERIC_WRITE, FILE_SHARE_READ, nullptr,
                            CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, nullptr);

    char headless[16] = {};
    GetEnvironmentVariableA("VIBQA_HEADLESS", headless, sizeof(headless));
    g_headless = headless[0] != '0';

    char anchorMode[32] = {};
    if (GetEnvironmentVariableA("VIBQA_ANCHOR_MODE", anchorMode, sizeof(anchorMode)) > 0) {
        g_bootAnchor = (_stricmp(anchorMode, "boot") == 0);
    }

    char offBuf[32] = {};
    if (GetEnvironmentVariableA("VIBQA_RETAIL_WORLD_FRAME", offBuf, sizeof(offBuf)) > 0) {
        g_retailWorldOffset = _strtoi64(offBuf, nullptr, 10);
    }

    g_fileTimeWorldFrame = -1;
    char ftWorldBuf[32] = {};
    bool hasFtWorld = false;
    if (GetEnvironmentVariableA("VIBQA_FILETIME_WORLD_FRAME", ftWorldBuf, sizeof(ftWorldBuf)) > 0 && ftWorldBuf[0]) {
        char* endPtr = nullptr;
        LONG64 parsedFtWorld = _strtoi64(ftWorldBuf, &endPtr, 10);
        if (endPtr != ftWorldBuf && parsedFtWorld >= 0) {
            g_fileTimeWorldFrame = parsedFtWorld;
            hasFtWorld = true;
        }
    }

    if (hasFtWorld) {
        g_fileTimeFrameOffset = (g_fileTimeWorldFrame > 113) ? (g_fileTimeWorldFrame - 113LL) : 0LL;
    } else {
        g_fileTimeFrameOffset = (g_retailWorldOffset > 95 && !g_bootAnchor) ? (g_retailWorldOffset - 95LL) : 0LL;
    }
    char ftOffBuf[32] = {};
    if (GetEnvironmentVariableA("VIBQA_FILETIME_FRAME_OFFSET", ftOffBuf, sizeof(ftOffBuf)) > 0 && ftOffBuf[0]) {
        char* endPtr = nullptr;
        LONG64 parsedFtOff = _strtoi64(ftOffBuf, &endPtr, 10);
        if (endPtr != ftOffBuf) {
            g_fileTimeFrameOffset = parsedFtOff;
        }
    }

    char exitBuf[32] = {};
    if (GetEnvironmentVariableA("VIBQA_EXIT_FRAME", exitBuf, sizeof(exitBuf)) > 0) {
        g_exitFrame = _strtoi64(exitBuf, nullptr, 10);
    }

    {
        char cb[32] = {};
        if (GetEnvironmentVariableA("VIBQA_REAL_FRAME_US", cb, sizeof(cb)) > 0) g_capUs = _strtoi64(cb, nullptr, 10);
        if (GetEnvironmentVariableA("VIBQA_REAL_FRAME_FROM", cb, sizeof(cb)) > 0) g_capFrom = _strtoi64(cb, nullptr, 10);
        if (GetEnvironmentVariableA("VIBQA_REAL_FRAME_TO", cb, sizeof(cb)) > 0) g_capTo = _strtoi64(cb, nullptr, 10);
        if (g_capUs > 0)
            ShimLog("real_frame_floor: us=%lld from=%lld to=%lld", (long long)g_capUs, (long long)g_capFrom, (long long)g_capTo);
    }

    char fpsBuf[32] = {};
    if (GetEnvironmentVariableA("VIBQA_SHIM_FPS", fpsBuf, sizeof(fpsBuf)) > 0) {
        LONG64 parsedFps = _strtoi64(fpsBuf, nullptr, 10);
        if (parsedFps >= 1 && parsedFps <= 1000) {
            g_virtualFps = parsedFps;
        }
    }

    char jitBuf[256] = {};
    if (GetEnvironmentVariableA("VIBQA_SHIM_JITTER", jitBuf, sizeof(jitBuf)) > 0 && jitBuf[0] &&
        strcmp(jitBuf, "0") != 0 && _stricmp(jitBuf, "off") != 0 && _stricmp(jitBuf, "false") != 0) {
        const char* spec = (strcmp(jitBuf, "1") == 0 || _stricmp(jitBuf, "default") == 0)
            ? "60,144,240,90,120,200,75,165"
            : jitBuf;
        const char* p = spec;
        g_jitterCount = 0;
        g_jitterPrefixUs[0] = 0;
        while (*p && g_jitterCount < kMaxJitterRates) {
            while (*p == ',' || *p == ' ' || *p == '\t') ++p;
            if (!*p) break;
            char* e = nullptr;
            LONG64 r = _strtoi64(p, &e, 10);
            if (e == p) break;
            if (r >= 1 && r <= 1000) {
                int idx = g_jitterCount++;
                g_jitterRates[idx] = r;
                g_jitterStepUs[idx] = (1000000LL + r / 2) / r;
                g_jitterPrefixUs[idx + 1] = g_jitterPrefixUs[idx] + g_jitterStepUs[idx];
            }
            p = e;
        }
        g_jitterCycleUs = g_jitterPrefixUs[g_jitterCount];
        if (g_jitterCount > 0 && g_jitterCycleUs > 0) {
            ShimLog("jitter: enabled=1 count=%d cycle_us=%lld spec='%s'",
                    g_jitterCount, (long long)g_jitterCycleUs, spec);
        } else {
            g_jitterCount = 0;
        }
    }

    LARGE_INTEGER freq = {};
    QueryPerformanceFrequency(&freq);
    g_realQpf = freq.QuadPart > 0 ? freq.QuadPart : 10000000LL;
    g_baseQpc = 100LL * g_realQpf;
    // G-57: the virtual tick continues from the real tick count. The game reads GetTickCount before this shim
    // loads (BSTimer appTimer(GetTickCount()) is a static initializer), and appTimer.GetTime() is the virtual
    // tick minus that real start. A fixed base below the real uptime made it wrap to ~2^32 - uptime, so
    // AudioManager's PLAY_AFTER messages (SInt32 start times) read negative forever and no voice line played.
    g_baseTick = GetTickCount64();

    // Patch only Oblivion64.exe's IAT for main-thread virtual clock & deterministic system time
    bool okQpc = PatchExeIat("KERNEL32.dll", "QueryPerformanceCounter", (void*)HkQPC, (void**)&g_realQPC);
    bool okQpf = PatchExeIat("KERNEL32.dll", "QueryPerformanceFrequency", (void*)HkQPF, (void**)&g_realQPF);
    bool okGtc = PatchExeIat("KERNEL32.dll", "GetTickCount", (void*)HkGetTickCount, (void**)&g_realGetTickCount);
    bool okGtc64 = PatchExeIat("KERNEL32.dll", "GetTickCount64", (void*)HkGetTickCount64, (void**)&g_realGetTickCount64);
    bool okFt  = PatchExeIat("KERNEL32.dll", "GetSystemTimeAsFileTime", (void*)HkGetSystemTimeAsFileTime, (void**)&g_realGetSysTimeFT);
    bool okSt  = PatchExeIat("KERNEL32.dll", "GetSystemTime", (void*)HkGetSystemTime, (void**)&g_realGetSysTime);
    bool okLt  = PatchExeIat("KERNEL32.dll", "GetLocalTime", (void*)HkGetLocalTime, (void**)&g_realGetLocalTime);
    bool okGpa = PatchExeIat("KERNEL32.dll", "GetProcAddress", (void*)HkGetProcAddress, (void**)&g_realGetProcAddress);
    if (!g_realQPC) g_realQPC = QueryPerformanceCounter;
    if (!g_realQPF) g_realQPF = QueryPerformanceFrequency;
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

    ShimLog("init: enabled=1 fps=%lld mainTid=%lu qpf=%lld baseQpc=%lld baseTick=%llu ft_world=%lld ft_offset=%lld iat(QPC=%d QPF=%d GTC=%d GTC64=%d FT=%d ST=%d LT=%d GPA=%d) openal=%d/8",
            (long long)g_virtualFps, (unsigned long)g_mainTid, (long long)g_realQpf, (long long)g_baseQpc,
            (unsigned long long)g_baseTick, (long long)g_fileTimeWorldFrame, (long long)g_fileTimeFrameOffset,
            (int)okQpc, (int)okQpf, (int)okGtc, (int)okGtc64, (int)okFt, (int)okSt, (int)okLt, (int)okGpa, alHooks);

    char highVaBuf[16] = {};
    if (GetEnvironmentVariableA("VIBQA_FORCE_HIGH_VA", highVaBuf, sizeof(highVaBuf)) > 0 &&
        strcmp(highVaBuf, "1") == 0) {
        ReserveLow4GbAddressSpace();
    }

    InitStateTelemetry();
    InitHarnessShots();
    InstallThreadSched();
    InstallDrain();
    LoadInputScript();
    InitMainThreadClock();

    char lpBuf[16] = {};
    if (GetEnvironmentVariableA("VIBQA_LOAD_PAUSE", lpBuf, sizeof(lpBuf)) > 0 && strcmp(lpBuf, "1") == 0) {
        char capBuf[32] = {};
        if (GetEnvironmentVariableA("VIBQA_LOAD_PAUSE_CAP", capBuf, sizeof(capBuf)) > 0) {
            LONG64 cap = _strtoi64(capBuf, nullptr, 10);
            if (cap >= 1 && cap <= 100000)
                g_loadPauseCap = cap;
        }
        uintptr_t exeBase = (uintptr_t)GetModuleHandleA(nullptr);
        if (g_rvaHarnessTick && g_harnessTickSize) {
            g_harnessTickLo = exeBase + (uintptr_t)g_rvaHarnessTick;
            g_harnessTickHi = g_harnessTickLo + (uintptr_t)g_harnessTickSize;
        }
        // Without HarnessTick's range, shots and harness commands would stay on game time
        // while input pauses, so the pause is only enabled when both are available.
        g_loadPause = g_pdbHasRvas && g_harnessTickLo != 0;
        ShimLog("load_pause: enabled=%d cap=%lld harness_tick=0x%llX..0x%llX",
                (int)g_loadPause, (long long)g_loadPauseCap,
                (unsigned long long)g_harnessTickLo, (unsigned long long)g_harnessTickHi);
    }

    char rcBuf[16] = {};
    if (g_jitterCount == 0 && g_virtualFps == 60 &&
        GetEnvironmentVariableA("VIBQA_RETAIL_CLOCK", rcBuf, sizeof(rcBuf)) > 0 && strcmp(rcBuf, "1") == 0) {
        char phBuf[32] = {};
        if (GetEnvironmentVariableA("VIBQA_RETAIL_CLOCK_PHASE", phBuf, sizeof(phBuf)) > 0)
            g_rcPhase = _strtoi64(phBuf, nullptr, 10);
        if (!g_harnessTickLo && g_rvaHarnessTick && g_harnessTickSize) {
            uintptr_t exeBase = (uintptr_t)GetModuleHandleA(nullptr);
            g_harnessTickLo = exeBase + (uintptr_t)g_rvaHarnessTick;
            g_harnessTickHi = g_harnessTickLo + (uintptr_t)g_harnessTickSize;
        }
        // Without HarnessTick's range the shots and harness commands would move to the ms clock and
        // the runner's shot encoding would no longer hold, so the Retail clock needs it too.
        g_retailClock = g_harnessTickLo != 0 && g_fileTimeWorldFrame >= 0;
        ShimLog("retail_clock: enabled=%d phase=%lld world_frame=%lld offsets=%d harness_tick=0x%llX..0x%llX",
                (int)g_retailClock, (long long)g_rcPhase, (long long)g_fileTimeWorldFrame, g_rcNumOffsets,
                (unsigned long long)g_harnessTickLo, (unsigned long long)g_harnessTickHi);
        char pwBuf[96] = {};
        if (g_retailClock && GetEnvironmentVariableA("VIBQA_PREWORLD_SYNC", pwBuf, sizeof(pwBuf)) > 0) {
            long long a = 0, b = 0, c = 0, e = 0;
            if (sscanf_s(pwBuf, "%lld,%lld,%lld,%lld", &a, &b, &c, &e) == 4 && a > 2 && b > 2 && c >= 0) {
                g_pwSync = true;
                g_pwLoadG = a;
                g_pwMenuLast = b;
                g_pwClamps = c;
                g_pwPostOff = e;
            }
            ShimLog("preworld_sync: enabled=%d vib_load_g=%lld retail_menu_last=%lld clamps=%lld post_off=%lld",
                    (int)g_pwSync, (long long)g_pwLoadG, (long long)g_pwMenuLast, (long long)g_pwClamps,
                    (long long)g_pwPostOff);
        }
    }

    InitTurnGate();   // AI play; returns at once unless VIBQA_TURN_DIR is set
    rtstream::Init(); // Zero-pause RT stream; returns at once unless VIBQA_RT_STREAM=1
}

BOOL WINAPI DllMain(HINSTANCE hInst, DWORD reason, LPVOID) {
    if (reason == DLL_PROCESS_ATTACH) {
        g_hSelf = hInst;
        DisableThreadLibraryCalls(hInst);
        InitShim();
    } else if (reason == DLL_PROCESS_DETACH) {
        if (g_enabled) {
            ShimLog("exit: final_frame=%lld anchored=%d anchor_frame=%lld events_delivered=%d/%d post_quit_presents=%d",
                    (long long)g_frame, (int)g_worldAnchored, (long long)g_worldAnchorFrame,
                    g_evCursor, g_numEvents, g_postQuitPresents);
            if (g_loadPause)
                ShimLog("exit: load_pause paused_frames=%lld spans=%lld marks=%d snapped=%lld skipped=%lld jump_loads=%lld harness_qpc_calls=%lld",
                        (long long)g_pausedFrames, (long long)g_lpPauseSpans, g_numLoadMarks,
                        (long long)g_loadMarkSnaps, (long long)g_lpSkippedLoads, (long long)g_lpJumpLoads,
                        (long long)g_harnessQpcCalls);
            if (g_retailClock)
                ShimLog("exit: retail_clock vms=%lld frame=%lld last_L=%lld offsets=%d harness_qpc_calls=%lld",
                        (long long)g_rcVms, (long long)g_rcVmsFrame, (long long)g_rcLastL, g_rcNumOffsets,
                        (long long)g_harnessQpcCalls);
            if (g_schedRequested)
                ShimLog("exit: thread_sched enabled=%d free_run=%d workers=%ld handoffs=%lld present_rounds=%lld "
                        "wait_rounds=%lld worker_yields=%lld real_cs_enters=%lld",
                        (int)g_sched, (int)g_schedFree, (long)g_nsw, (long long)g_schedHandoffs,
                        (long long)g_schedPresentRounds, (long long)g_schedWaitRounds,
                        (long long)g_schedYields, (long long)g_schedRealEnters);
        }
        if (g_logFile != INVALID_HANDLE_VALUE) {
            CloseHandle(g_logFile);
            g_logFile = INVALID_HANDLE_VALUE;
        }
        if (g_stateFile != INVALID_HANDLE_VALUE) {
            CloseHandle(g_stateFile);
            g_stateFile = INVALID_HANDLE_VALUE;
        }
        if (g_turnVitalsFile != INVALID_HANDLE_VALUE) {
            CloseHandle(g_turnVitalsFile);
            g_turnVitalsFile = INVALID_HANDLE_VALUE;
        }
        rtstream::Shutdown();
        if (g_events) {
            free(g_events);
            g_events = nullptr;
        }
    }
    return TRUE;
}

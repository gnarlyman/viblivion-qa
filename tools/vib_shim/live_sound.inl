// ---- Live sound for AI play sessions: what the game plays, mixed for a listener in another process ----
// Included by vib_sdl2_shim.cpp before StepVirtualAudio. Reader: src/vibqa/live/frames.py (same layout).
//
// StepVirtualAudio takes every playing sound's samples from the game, frame by frame, and used to drop them: no
// sound device is involved, so there is none to record. While somebody listens they are mixed here as OpenAL
// would mix them. Volume, distance and position are read back from the game's own OpenAL sources.
// Nobody listening: one clock read per frame. The game's sounds advance the same way in either case.
#include <math.h>

namespace livesnd {
typedef void (*PFN_GetF)(ALuint id, ALenum param, float* values);
typedef void (*PFN_GetListenerF)(ALenum param, float* values);

// Offsets are part of the contract with frames.py. Samples follow at kRingOffset: stereo, 16 bit.
struct Header {
    uint32_t magic;                  // 0   'VQLS', written last
    uint32_t version;                // 4
    LONG64   qpcFreq;                // 8
    volatile LONG64 wantUntil;       // 16  reader: mix until this QPC time
    volatile LONG64 seq;             // 24  odd while the next two are being changed
    volatile LONG64 written;         // 32  samples so far; sample n is at n % ringLength
    volatile LONG64 writtenQpc;      // 40  when the newest frame's samples were made
    LONG     rate;                   // 48
    LONG     ringLength;             // 52
    volatile LONG64 frames;          // 56
    volatile LONG64 mixUsSum;        // 64
    volatile LONG64 mixUsMax;        // 72
};
static_assert(offsetof(Header, wantUntil) == 16 && offsetof(Header, written) == 32 &&
              offsetof(Header, ringLength) == 52 && offsetof(Header, mixUsMax) == 72, "shared layout");

static const int kRate = 48000, kRing = 65536, kMaxOut = 4800, kMaxIn = 32768;
static const size_t kRingOffset = 4096;

static Header*  g_head = nullptr;
static HANDLE   g_wake = nullptr;        // the reader's event
static int16_t* g_ring = nullptr;
static PFN_GetF g_getF = nullptr;
static PFN_GetListenerF g_getListener = nullptr;
static bool     g_on = false;
static int      g_out = 0;               // samples to make this frame
static uint64_t g_outRem = 0;
static float    g_mix[kMaxOut][2];
static float    g_tail[2];               // a sound that stops mid-wave fades instead of clicking
alignas(4) static uint8_t g_in[kMaxIn];
static uint32_t g_inBytes = 0;
static float    g_ear[3], g_right[3], g_volume;
static LARGE_INTEGER g_t0;

static void Init(SECURITY_ATTRIBUTES* sa, HANDLE wake) {
    char name[64];
    snprintf(name, sizeof(name), "Local\\vibqa_live_%lu_sound", (unsigned long)GetCurrentProcessId());
    const DWORD size = (DWORD)(kRingOffset + kRing * 4);
    HANDLE map = CreateFileMappingA(INVALID_HANDLE_VALUE, sa, PAGE_READWRITE, 0, size, name);
    Header* h = map ? (Header*)MapViewOfFile(map, FILE_MAP_ALL_ACCESS, 0, 0, size) : nullptr;
    if (!h) {
        ShimLog("livesnd: unavailable, error=%lu", (unsigned long)GetLastError());
        return;
    }
    LARGE_INTEGER f;
    QueryPerformanceFrequency(&f);
    h->version = 1;
    h->qpcFreq = f.QuadPart;
    h->rate = kRate;
    h->ringLength = kRing;
    MemoryBarrier();
    h->magic = 0x534C5156u;
    g_ring = (int16_t*)((uint8_t*)h + kRingOffset);
    g_wake = wake;
    g_head = h;
}

static bool LoadAl() {
    if (!g_getListener && EnsureRealOpenAL()) {
        g_getF = (PFN_GetF)GetProcAddress(g_hRealOpenAL, "alGetSourcefv");
        g_getListener = (PFN_GetListenerF)GetProcAddress(g_hRealOpenAL, "alGetListenerfv");
    }
    return g_getF && g_getListener && g_realAlGetSourcei;
}

// The rest runs under g_alCs, once per frame: Begin, then Put and Mix for each playing source, then End.
static void Begin(uint64_t fps) {
    g_on = false;
    if (!g_head)
        return;
    QueryPerformanceCounter(&g_t0);
    if (g_t0.QuadPart >= g_head->wantUntil || !LoadAl())
        return;
    const uint64_t n = kRate + g_outRem;
    g_out = (int)(n / fps);
    g_outRem = n % fps;
    if (g_out > kMaxOut)
        return;
    memset(g_mix, 0, sizeof(g_mix[0]) * g_out);
    g_inBytes = 0;
    float o[6] = {0, 0, -1, 0, 1, 0};
    g_volume = 1.0f;
    g_getListener(0x1004, g_ear);        // AL_POSITION
    g_getListener(0x100F, o);            // AL_ORIENTATION: at, up
    g_getListener(0x100A, &g_volume);    // AL_GAIN
    const float r[3] = {o[1] * o[5] - o[2] * o[4], o[2] * o[3] - o[0] * o[5], o[0] * o[4] - o[1] * o[3]};
    const float len = sqrtf(r[0] * r[0] + r[1] * r[1] + r[2] * r[2]);
    for (int i = 0; i < 3; ++i)
        g_right[i] = len > 1e-6f ? r[i] / len : (i == 0 ? 1.0f : 0.0f);
    g_on = true;
}

static void Put(const uint8_t* data, ALsizei bytes) {
    if (g_on && bytes > 0 && g_inBytes + (uint32_t)bytes <= sizeof(g_in)) {
        memcpy(g_in + g_inBytes, data, (size_t)bytes);
        g_inBytes += (uint32_t)bytes;
    }
}

// OpenAL's inverse distance model, clamped, and an equal-power pan. Stereo sounds have no place in the world.
static void Gains(ALuint source, bool stereo, float* gain) {
    float g = 0.0f;
    g_getF(source, 0x100A, &g);          // AL_GAIN
    g *= g_volume;
    gain[0] = gain[1] = g;
    if (stereo || g <= 0.0f)
        return;
    float at[3] = {}, ref = 1.0f, most = 0.0f, rolloff = 0.0f;
    ALint relative = 0;
    g_getF(source, 0x1004, at);          // AL_POSITION
    g_getF(source, 0x1020, &ref);        // AL_REFERENCE_DISTANCE
    g_getF(source, 0x1021, &rolloff);    // AL_ROLLOFF_FACTOR
    g_getF(source, 0x1023, &most);       // AL_MAX_DISTANCE
    g_realAlGetSourcei(source, 0x202, &relative);   // AL_SOURCE_RELATIVE
    if (!relative)
        for (int i = 0; i < 3; ++i)
            at[i] -= g_ear[i];
    const float d = sqrtf(at[0] * at[0] + at[1] * at[1] + at[2] * at[2]);
    if (ref > 0.0f && most >= ref) {
        const float c = d < ref ? ref : (d > most ? most : d);
        const float den = ref + rolloff * (c - ref);
        if (den > 0.0f)
            g *= ref / den;
    }
    float pan = 0.0f;
    if (d > 1e-3f)
        pan = (relative ? at[0] : at[0] * g_right[0] + at[1] * g_right[1] + at[2] * g_right[2]) / d * 0.85f;
    gain[0] = g * sqrtf((1.0f - pan) * 0.5f);
    gain[1] = g * sqrtf((1.0f + pan) * 0.5f);
}

// `samples` were due this frame. A sound that has ended gave fewer; silence follows it.
static void Mix(VirtualAlSource& s, const VirtualAlBuffer& b, uint64_t samples) {
    if (!g_on)
        return;
    const uint32_t got = g_inBytes / b.blockAlign;
    g_inBytes = 0;
    if (!samples)
        return;
    const bool stereo = b.format == SHIM_AL_FORMAT_STEREO8 || b.format == SHIM_AL_FORMAT_STEREO16;
    const bool wide = b.format == SHIM_AL_FORMAT_MONO16 || b.format == SHIM_AL_FORMAT_STEREO16;
    const int channels = stereo ? 2 : 1;
    auto in = [&](LONG64 i, int c) -> float {
        if (i < 0) return s.sndLast[c];
        if (i >= (LONG64)got) return 0.0f;
        const size_t k = (size_t)i * channels + (stereo ? c : 0);
        return wide ? (float)((const int16_t*)g_in)[k] : ((float)g_in[k] - 128.0f) * 256.0f;
    };
    float gain[2];
    Gains(s.source, stereo, gain);
    if (s.sndFrame != g_frame - 1) {     // it starts here
        s.sndGain[0] = gain[0];
        s.sndGain[1] = gain[1];
        s.sndLast[0] = s.sndLast[1] = 0.0f;
    }
    if (gain[0] + gain[1] + s.sndGain[0] + s.sndGain[1] > 1e-5f) {
        const float step = (float)samples / (float)g_out;
        const float ramp[2] = {(gain[0] - s.sndGain[0]) / g_out, (gain[1] - s.sndGain[1]) / g_out};
        for (int i = 0; i < g_out; ++i) {
            // Sample -1 is the last one of the frame before, so frames join without a step.
            const float pos = (float)(i + 1) * step;
            const LONG64 k = (LONG64)pos;
            const float f = pos - (float)k;
            for (int c = 0; c < 2; ++c)
                g_mix[i][c] += (in(k - 1, c) * (1.0f - f) + (f > 0.0f ? in(k, c) * f : 0.0f)) *
                               (s.sndGain[c] + ramp[c] * (float)(i + 1));
        }
    }
    for (int c = 0; c < 2; ++c) {
        s.sndLast[c] = in((LONG64)samples - 1, c);
        s.sndGain[c] = gain[c];
    }
    s.sndFrame = g_frame;
}

// A source that is not playing: if it was a frame ago, let its last sample fade out.
static void Ended(VirtualAlSource& s) {
    if (!g_on || s.sndFrame != g_frame - 1)
        return;
    g_tail[0] += s.sndLast[0] * s.sndGain[0];
    g_tail[1] += s.sndLast[1] * s.sndGain[1];
}

static void End() {
    if (!g_on)
        return;
    LONG64 at = g_head->written;
    for (int i = 0; i < g_out; ++i, ++at) {
        for (int c = 0; c < 2; ++c) {
            float v = (g_mix[i][c] + g_tail[c]) / 32768.0f;
            g_tail[c] *= 0.99f;          // 2 ms
            const float a = fabsf(v);
            if (a > 0.8f)                // many loud sounds together: bend instead of clipping
                v = copysignf(0.8f + 0.2f * tanhf((a - 0.8f) * 5.0f), v);
            g_ring[(at & (kRing - 1)) * 2 + c] = (int16_t)(v * 32767.0f);
        }
    }
    if (fabsf(g_tail[0]) + fabsf(g_tail[1]) < 1.0f)
        g_tail[0] = g_tail[1] = 0.0f;    // no denormals
    InterlockedIncrement64(&g_head->seq);
    g_head->written = at;
    g_head->writtenQpc = g_t0.QuadPart;
    InterlockedIncrement64(&g_head->seq);
    LARGE_INTEGER t;
    QueryPerformanceCounter(&t);
    const LONG64 us = (t.QuadPart - g_t0.QuadPart) * 1000000LL / g_head->qpcFreq;
    ++g_head->frames;
    g_head->mixUsSum += us;
    if (us > g_head->mixUsMax) g_head->mixUsMax = us;
    SetEvent(g_wake);
}
} // namespace livesnd

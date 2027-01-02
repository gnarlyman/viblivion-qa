// ---- Live video for AI play sessions: hand presented frames to another process, on request ----
// Included by vib_sdl2_shim.cpp after namespace vkcap. Reader: src/vibqa/live/frames.py (same layout).
//
// The game must not notice a viewer, so nothing here waits on the GPU in a game thread:
//   * Nobody watching: one clock read per present.
//   * Watched: the present hook submits a pre-recorded copy of the swapchain image (scaled down on the GPU
//     when it is taller than asked for) and goes on. The copy waits on the game's own present semaphores and
//     the present waits on the copy, as an overlay layer does. A separate thread waits for the fence and
//     moves the pixels into shared memory. With no free slot the frame is dropped, never waited for.
// A reader asks for frames by moving `wantUntil` forward. If it dies, capture ends by itself.
// Buffers exist only once somebody watched, and are made again when the resolution changes.
// VIBQA_LIVE_VIDEO=0 turns it off.
#pragma comment(lib, "advapi32.lib")
#include <sddl.h>

namespace livevid {
using namespace vkcap;

struct VkImageCreateInfo {
    uint32_t sType;
    const void* pNext;
    uint32_t flags;
    uint32_t imageType;
    uint32_t format;
    VkExtent3D extent;
    uint32_t mipLevels;
    uint32_t arrayLayers;
    uint32_t samples;
    uint32_t tiling;
    uint32_t usage;
    uint32_t sharingMode;
    uint32_t queueFamilyIndexCount;
    const uint32_t* pQueueFamilyIndices;
    uint32_t initialLayout;
};
struct VkImageBlit {
    VkImageSubresourceLayers srcSubresource;
    VkOffset3D srcOffsets[2];
    VkImageSubresourceLayers dstSubresource;
    VkOffset3D dstOffsets[2];
};
struct VkMemoryBarrier { uint32_t sType; const void* pNext; uint32_t srcAccessMask; uint32_t dstAccessMask; };
struct VkSimpleCreateInfo { uint32_t sType; const void* pNext; uint32_t flags; };   // fence, semaphore

typedef int32_t (__stdcall *PFN_CreateSimple)(void* dev, const VkSimpleCreateInfo* pCI, const void* pAlloc, uint64_t* pOut);
typedef void    (__stdcall *PFN_DestroyHandle)(void* dev, uint64_t h, const void* pAlloc);
typedef int32_t (__stdcall *PFN_WaitFences)(void* dev, uint32_t n, const uint64_t* pFences, uint32_t all, uint64_t timeoutNs);
typedef int32_t (__stdcall *PFN_ResetFences)(void* dev, uint32_t n, const uint64_t* pFences);
typedef int32_t (__stdcall *PFN_CreateImage)(void* dev, const VkImageCreateInfo* pCI, const void* pAlloc, uint64_t* pImg);
typedef void    (__stdcall *PFN_GetImageReq)(void* dev, uint64_t img, VkMemoryRequirements* pReq);
typedef int32_t (__stdcall *PFN_BindImage)(void* dev, uint64_t img, uint64_t mem, uint64_t offset);
typedef void    (__stdcall *PFN_CmdBlit)(void* cmd, uint64_t src, uint32_t srcLayout, uint64_t dst, uint32_t dstLayout,
                                         uint32_t n, const VkImageBlit* pRegions, uint32_t filter);

struct Fns {
    PFN_vkCreateCommandPool createPool;
    PFN_vkDestroyCommandPool destroyPool;
    PFN_vkAllocateCommandBuffers allocCmd;
    PFN_vkBeginCommandBuffer beginCmd;
    PFN_vkEndCommandBuffer endCmd;
    PFN_vkCmdPipelineBarrier barrier;
    PFN_vkCmdCopyImageToBuffer copyToBuffer;
    PFN_vkQueueSubmit submit;
    PFN_vkCreateBuffer createBuffer;
    PFN_vkDestroyBuffer destroyBuffer;
    PFN_vkGetBufferMemoryRequirements bufferReq;
    PFN_vkGetPhysicalDeviceMemoryProperties memProps;
    PFN_vkAllocateMemory allocMem;
    PFN_vkFreeMemory freeMem;
    PFN_vkBindBufferMemory bindBuffer;
    PFN_vkMapMemory map;
    PFN_CreateSimple createFence, createSemaphore;
    PFN_DestroyHandle destroyFence, destroySemaphore, destroyImage;
    PFN_WaitFences waitFences;
    PFN_ResetFences resetFences;
    PFN_CreateImage createImage;
    PFN_GetImageReq imageReq;
    PFN_BindImage bindImage;
    PFN_CmdBlit blit;
};

// Shared control page. Offsets are part of the contract with frames.py.
#pragma pack(push, 8)
struct Control {
    uint32_t magic;                  // 0   'VQLV', written last
    uint32_t version;                // 4
    uint32_t pid;                    // 8
    uint32_t pad0;                   // 12
    LONG64   qpcFreq;                // 16
    volatile LONG64 wantUntil;       // 24  reader: capture until this QPC time
    volatile LONG   wantFps;         // 32  reader: 0 = every present
    volatile LONG   wantMaxHeight;   // 36  reader: 0 = full size
    volatile LONG   dataGen;         // 40  shim: suffix of the current data section, 0 = none yet
    volatile LONG   slotCount;       // 44
    volatile LONG64 slotStride;      // 48
    volatile LONG64 published;       // 56  frames handed over; frame n is in slot (n - 1) % slotCount
    volatile LONG64 captured;        // 64
    volatile LONG64 dropped;         // 72  no free slot
    volatile LONG64 submitUsSum;     // 80  time spent in the game's present thread
    volatile LONG64 submitUsMax;     // 88
    volatile LONG64 copyUsSum;       // 96  time spent in the copy thread
    volatile LONG   swapWidth;       // 104
    volatile LONG   swapHeight;      // 108
    volatile LONG   failed;          // 112 capture gave up (see shim.log)
};
struct SlotHeader {                  // 64 bytes, then the pixels
    volatile LONG64 seq;             // 0   0 while the slot is being written
    LONG64   qpc;                    // 8   when the game presented it
    LONG64   frame;                  // 16
    uint32_t width, height, stride, format;   // 24..39
};
#pragma pack(pop)
static_assert(offsetof(Control, wantUntil) == 24 && offsetof(Control, published) == 56 &&
              offsetof(Control, failed) == 112 && offsetof(SlotHeader, width) == 24, "shared layout");

static const uint32_t kMagic = 0x564C5156u, kVersion = 1;
static const int kSlots = 4;         // GPU copies in flight
static const int kShared = 3;        // frames kept in shared memory
static const int32_t kVkTimeout = 2;
static const size_t kPixelOffset = 64;
static const uint32_t kAllCommands = 0x00010000u, kTransfer = 0x00001000u, kHost = 0x00004000u;

struct Slot {
    uint64_t buffer, bufferMem, image, imageMem, fence;
    void* mapped;
    void* cmds[16];                  // one per swapchain image
    LONG64 qpc, frame;
    volatile LONG busy;
};

static SECURITY_ATTRIBUTES g_sa = {};
static SECURITY_ATTRIBUTES* g_pSa = nullptr;
static Control* g_ctl = nullptr;
static HANDLE   g_ready = nullptr;   // auto-reset: a picture or sound was published
static HANDLE   g_kick = nullptr;    // semaphore: a copy was submitted
static HANDLE   g_dataMap = nullptr;
static uint8_t* g_data = nullptr;
static size_t   g_stride = 0;
static Fns      g_fn = {};
static bool     g_haveFns = false, g_built = false;
static Slot     g_slots[kSlots] = {};
static uint64_t g_sems[16] = {};
static uint64_t g_pool = 0, g_builtFor = 0;
static uint32_t g_outW = 0, g_outH = 0, g_images = 0;
static LONG64   g_last = 0;
static volatile LONG g_queue[kSlots] = {};
static LONG     g_queueIn = 0, g_queueOut = 0;   // present thread / copy thread

// The WebUI's server may run without elevation while a game was started from an elevated shell. Name the user
// and a medium label, or the server could not open what the game made.
static void InitSecurity() {
    HANDLE token = nullptr;
    if (!OpenProcessToken(GetCurrentProcess(), TOKEN_QUERY, &token))
        return;
    alignas(8) uint8_t buf[256];
    DWORD n = 0;
    char* sid = nullptr;
    if (GetTokenInformation(token, TokenUser, buf, sizeof(buf), &n) &&
        ConvertSidToStringSidA(((TOKEN_USER*)buf)->User.Sid, &sid)) {
        char sddl[256];
        snprintf(sddl, sizeof(sddl), "D:(A;;GA;;;SY)(A;;GA;;;BA)(A;;GA;;;%s)S:(ML;;NW;;;ME)", sid);
        if (ConvertStringSecurityDescriptorToSecurityDescriptorA(sddl, SDDL_REVISION_1, &g_sa.lpSecurityDescriptor, nullptr)) {
            g_sa.nLength = sizeof(g_sa);
            g_pSa = &g_sa;
        }
        LocalFree(sid);
    }
    CloseHandle(token);
}

static void Init() {
    char off[8] = {};
    if (GetEnvironmentVariableA("VIBQA_LIVE_VIDEO", off, sizeof(off)) > 0 && off[0] == '0')
        return;
    InitSecurity();
    char name[64];
    snprintf(name, sizeof(name), "Local\\vibqa_live_%lu", (unsigned long)GetCurrentProcessId());
    HANDLE map = CreateFileMappingA(INVALID_HANDLE_VALUE, g_pSa, PAGE_READWRITE, 0, 4096, name);
    Control* ctl = map ? (Control*)MapViewOfFile(map, FILE_MAP_ALL_ACCESS, 0, 0, 4096) : nullptr;
    snprintf(name, sizeof(name), "Local\\vibqa_live_%lu_ready", (unsigned long)GetCurrentProcessId());
    g_ready = CreateEventA(g_pSa, FALSE, FALSE, name);
    g_kick = CreateSemaphoreA(nullptr, 0, kSlots, nullptr);
    if (!ctl || !g_ready || !g_kick) {
        ShimLog("livevid: unavailable, error=%lu", (unsigned long)GetLastError());
        return;
    }
    LARGE_INTEGER f;
    QueryPerformanceFrequency(&f);
    ctl->version = kVersion;
    ctl->pid = GetCurrentProcessId();
    ctl->qpcFreq = f.QuadPart;
    MemoryBarrier();
    ctl->magic = kMagic;
    g_ctl = ctl;
    livesnd::Init(g_pSa, g_ready);
    ShimLog("livevid: ready");
}

static void Fail(const char* what) {
    g_ctl->failed = 1;
    ShimLog("livevid: off, %s", what);
}

static LONG64 MicrosSince(LONG64 t0) {
    LARGE_INTEGER n;
    QueryPerformanceCounter(&n);
    return (n.QuadPart - t0) * 1000000LL / g_ctl->qpcFreq;
}

static DWORD WINAPI CopyThread(LPVOID) {
    for (;;) {
        WaitForSingleObject(g_kick, INFINITE);
        Slot& s = g_slots[g_queue[g_queueOut++ % kSlots]];
        int32_t r = kVkTimeout;
        for (int tries = 0; r == kVkTimeout && tries < 30; ++tries) {
            r = g_fn.waitFences(g_device, 1, &s.fence, 1, 2000000000ULL);
            if (r == kVkTimeout && tries == 0)
                ShimLog("livevid: copy fence slow (>2 s), continuing to wait");
        }
        if (r != 0) {
            // The slot stays busy: its command buffer may still run.
            Fail(r == kVkTimeout ? "a copy did not finish in 60 s" : "vkWaitForFences failed");
            continue;
        }
        LARGE_INTEGER t0;
        QueryPerformanceCounter(&t0);
        LONG64 n = g_ctl->published + 1;
        uint8_t* dst = g_data + (size_t)((n - 1) % kShared) * g_stride;
        SlotHeader* h = (SlotHeader*)dst;
        h->seq = 0;
        MemoryBarrier();
        h->qpc = s.qpc;
        h->frame = s.frame;
        h->width = g_outW;
        h->height = g_outH;
        h->stride = g_outW * 4;
        h->format = g_swapFmt;
        memcpy(dst + kPixelOffset, s.mapped, (size_t)g_outW * g_outH * 4);
        MemoryBarrier();
        h->seq = n;
        g_ctl->published = n;
        g_ctl->copyUsSum += MicrosSince(t0.QuadPart);
        InterlockedExchange(&s.busy, 0);
        SetEvent(g_ready);
    }
}

static bool Idle() {
    for (const Slot& s : g_slots)
        if (s.busy)
            return false;
    return true;
}

static bool LoadFns() {
    bool ok = true;
    auto dev = [&](const char* name) {
        PFN_vkVoidFunction f = g_realVkGetDeviceProcAddr(g_device, name);
        ok = ok && f;
        return f;
    };
#define LIVEVID_FN(field, name) *(PFN_vkVoidFunction*)&g_fn.field = dev(name)
    LIVEVID_FN(createPool, "vkCreateCommandPool");
    LIVEVID_FN(destroyPool, "vkDestroyCommandPool");
    LIVEVID_FN(allocCmd, "vkAllocateCommandBuffers");
    LIVEVID_FN(beginCmd, "vkBeginCommandBuffer");
    LIVEVID_FN(endCmd, "vkEndCommandBuffer");
    LIVEVID_FN(barrier, "vkCmdPipelineBarrier");
    LIVEVID_FN(copyToBuffer, "vkCmdCopyImageToBuffer");
    LIVEVID_FN(submit, "vkQueueSubmit");
    LIVEVID_FN(createBuffer, "vkCreateBuffer");
    LIVEVID_FN(destroyBuffer, "vkDestroyBuffer");
    LIVEVID_FN(bufferReq, "vkGetBufferMemoryRequirements");
    LIVEVID_FN(allocMem, "vkAllocateMemory");
    LIVEVID_FN(freeMem, "vkFreeMemory");
    LIVEVID_FN(bindBuffer, "vkBindBufferMemory");
    LIVEVID_FN(map, "vkMapMemory");
    LIVEVID_FN(createFence, "vkCreateFence");
    LIVEVID_FN(destroyFence, "vkDestroyFence");
    LIVEVID_FN(createSemaphore, "vkCreateSemaphore");
    LIVEVID_FN(destroySemaphore, "vkDestroySemaphore");
    LIVEVID_FN(waitFences, "vkWaitForFences");
    LIVEVID_FN(resetFences, "vkResetFences");
    LIVEVID_FN(createImage, "vkCreateImage");
    LIVEVID_FN(destroyImage, "vkDestroyImage");
    LIVEVID_FN(imageReq, "vkGetImageMemoryRequirements");
    LIVEVID_FN(bindImage, "vkBindImageMemory");
    LIVEVID_FN(blit, "vkCmdBlitImage");
#undef LIVEVID_FN
    g_fn.memProps = (PFN_vkGetPhysicalDeviceMemoryProperties)g_realVkGetInstanceProcAddr(
        g_instance, "vkGetPhysicalDeviceMemoryProperties");
    return ok && g_fn.memProps;
}

static uint64_t AllocMemory(const VkMemoryRequirements& req, uint32_t want, uint32_t fallback) {
    VkPhysicalDeviceMemoryProperties mp = {};
    g_fn.memProps(g_physDev, &mp);
    const uint32_t tries[2] = {want, fallback};
    for (uint32_t flags : tries)
        for (uint32_t i = 0; i < mp.memoryTypeCount; ++i)
            if ((req.memoryTypeBits & (1u << i)) && (mp.memoryTypes[i].propertyFlags & flags) == flags) {
                VkMemoryAllocateInfo ai = {};
                ai.sType = 5;
                ai.allocationSize = req.size;
                ai.memoryTypeIndex = i;
                uint64_t mem = 0;
                if (g_fn.allocMem(g_device, &ai, nullptr, &mem) == 0)
                    return mem;
            }
    return 0;
}

// Only while no copy is in flight and the game is done with the old swapchain.
static void Destroy() {
    for (Slot& s : g_slots) {
        if (s.fence) g_fn.destroyFence(g_device, s.fence, nullptr);
        if (s.buffer) g_fn.destroyBuffer(g_device, s.buffer, nullptr);
        if (s.bufferMem) g_fn.freeMem(g_device, s.bufferMem, nullptr);   // also unmaps
        if (s.image) g_fn.destroyImage(g_device, s.image, nullptr);
        if (s.imageMem) g_fn.freeMem(g_device, s.imageMem, nullptr);
        s = {};
    }
    for (uint64_t& sem : g_sems) {
        if (sem) g_fn.destroySemaphore(g_device, sem, nullptr);
        sem = 0;
    }
    if (g_pool) g_fn.destroyPool(g_device, g_pool, nullptr);
    g_pool = 0;
    g_built = false;
}

static VkImageMemoryBarrier Barrier(uint64_t image, uint32_t srcAccess, uint32_t dstAccess, uint32_t from, uint32_t to) {
    VkImageMemoryBarrier b = {};
    b.sType = 45;
    b.srcAccessMask = srcAccess;
    b.dstAccessMask = dstAccess;
    b.oldLayout = from;
    b.newLayout = to;
    b.srcQueueFamilyIndex = b.dstQueueFamilyIndex = ~0u;
    b.image = image;
    b.subresourceRange = {1u, 0u, 1u, 0u, 1u};
    return b;
}

static void Record(void* cmd, const Slot& s, uint64_t swapImage) {
    const uint32_t kPresent = 1000001002u, kSrc = 6u, kDst = 7u, kRead = 0x800u, kWrite = 0x1000u;
    VkCommandBufferBeginInfo bi = {};
    bi.sType = 42;
    g_fn.beginCmd(cmd, &bi);
    VkImageMemoryBarrier toSrc = Barrier(swapImage, 0x8000u, kRead, kPresent, kSrc);
    g_fn.barrier(cmd, kAllCommands, kTransfer, 0, 0, nullptr, 0, nullptr, 1, &toSrc);
    uint64_t from = swapImage;
    if (s.image) {
        VkImageMemoryBarrier toDst = Barrier(s.image, 0, kWrite, 0u, kDst);
        g_fn.barrier(cmd, kTransfer, kTransfer, 0, 0, nullptr, 0, nullptr, 1, &toDst);
        VkImageBlit r = {};
        r.srcSubresource = r.dstSubresource = {1u, 0u, 0u, 1u};
        r.srcOffsets[1] = {(int32_t)g_swapW, (int32_t)g_swapH, 1};
        r.dstOffsets[1] = {(int32_t)g_outW, (int32_t)g_outH, 1};
        g_fn.blit(cmd, swapImage, kSrc, s.image, kDst, 1, &r, 1u);   // linear
        VkImageMemoryBarrier back = Barrier(s.image, kWrite, kRead, kDst, kSrc);
        g_fn.barrier(cmd, kTransfer, kTransfer, 0, 0, nullptr, 0, nullptr, 1, &back);
        from = s.image;
    }
    VkBufferImageCopy c = {};
    c.imageSubresource = {1u, 0u, 0u, 1u};
    c.imageExtent = {g_outW, g_outH, 1u};
    g_fn.copyToBuffer(cmd, from, kSrc, s.buffer, 1, &c);
    VkImageMemoryBarrier toPresent = Barrier(swapImage, kRead, 0x8000u, kSrc, kPresent);
    g_fn.barrier(cmd, kTransfer, kAllCommands, 0, 0, nullptr, 0, nullptr, 1, &toPresent);
    VkMemoryBarrier host = {46, nullptr, kWrite, 0x2000u};
    g_fn.barrier(cmd, kTransfer, kHost, 0, 1, &host, 0, nullptr, 0, nullptr);
    g_fn.endCmd(cmd);
}

static bool MapData(size_t stride) {
    LONG gen = g_ctl->dataGen + 1;
    char name[64];
    snprintf(name, sizeof(name), "Local\\vibqa_live_%lu_%ld", (unsigned long)GetCurrentProcessId(), (long)gen);
    ULONGLONG size = (ULONGLONG)stride * kShared;
    HANDLE map = CreateFileMappingA(INVALID_HANDLE_VALUE, g_pSa, PAGE_READWRITE, (DWORD)(size >> 32), (DWORD)size, name);
    uint8_t* view = map ? (uint8_t*)MapViewOfFile(map, FILE_MAP_ALL_ACCESS, 0, 0, 0) : nullptr;
    if (!view) {
        if (map) CloseHandle(map);
        return false;
    }
    if (g_data) UnmapViewOfFile(g_data);
    if (g_dataMap) CloseHandle(g_dataMap);
    g_dataMap = map;
    g_data = view;
    g_stride = stride;
    g_ctl->slotCount = kShared;
    g_ctl->slotStride = (LONG64)stride;
    MemoryBarrier();
    g_ctl->dataGen = gen;            // the reader opens the new section when this changes
    return true;
}

static bool Build(uint32_t w, uint32_t h) {
    LARGE_INTEGER t0;
    QueryPerformanceCounter(&t0);
    g_outW = w;
    g_outH = h;
    g_images = g_swapImageCount;
    const uint64_t bytes = (uint64_t)w * h * 4;
    VkCommandPoolCreateInfo pi = {};
    pi.sType = 39;
    pi.queueFamilyIndex = g_queueFamily;
    if (g_fn.createPool(g_device, &pi, nullptr, &g_pool) != 0)
        return false;
    for (Slot& s : g_slots) {
        VkBufferCreateInfo bi = {};
        bi.sType = 12;
        bi.size = bytes;
        bi.usage = 2u;               // TRANSFER_DST
        VkMemoryRequirements req = {};
        if (g_fn.createBuffer(g_device, &bi, nullptr, &s.buffer) != 0)
            return false;
        g_fn.bufferReq(g_device, s.buffer, &req);
        s.bufferMem = AllocMemory(req, 0xEu, 0x6u);   // cached and coherent: the CPU reads it back
        if (!s.bufferMem || g_fn.bindBuffer(g_device, s.buffer, s.bufferMem, 0) != 0 ||
            g_fn.map(g_device, s.bufferMem, 0, bytes, 0, &s.mapped) != 0)
            return false;
        if (w != g_swapW || h != g_swapH) {
            VkImageCreateInfo ii = {};
            ii.sType = 14;
            ii.imageType = 1;        // 2D
            ii.format = g_swapFmt;
            ii.extent = {w, h, 1u};
            ii.mipLevels = ii.arrayLayers = ii.samples = 1;
            ii.usage = 3u;           // TRANSFER_SRC | TRANSFER_DST
            if (g_fn.createImage(g_device, &ii, nullptr, &s.image) != 0)
                return false;
            g_fn.imageReq(g_device, s.image, &req);
            s.imageMem = AllocMemory(req, 0x1u, 0u);
            if (!s.imageMem || g_fn.bindImage(g_device, s.image, s.imageMem, 0) != 0)
                return false;
        }
        VkSimpleCreateInfo fi = {8, nullptr, 0};
        if (g_fn.createFence(g_device, &fi, nullptr, &s.fence) != 0)
            return false;
        VkCommandBufferAllocateInfo ai = {};
        ai.sType = 40;
        ai.commandPool = g_pool;
        ai.commandBufferCount = g_images;
        if (g_fn.allocCmd(g_device, &ai, s.cmds) != 0)
            return false;
        for (uint32_t i = 0; i < g_images; ++i)
            Record(s.cmds[i], s, g_swapImages[i]);
    }
    for (uint32_t i = 0; i < g_images; ++i) {
        VkSimpleCreateInfo si = {9, nullptr, 0};
        if (g_fn.createSemaphore(g_device, &si, nullptr, &g_sems[i]) != 0)
            return false;
    }
    if (!MapData((kPixelOffset + (size_t)bytes + 4095) & ~(size_t)4095))
        return false;
    g_ctl->swapWidth = (LONG)g_swapW;
    g_ctl->swapHeight = (LONG)g_swapH;
    g_builtFor = g_swapchain;
    g_built = true;
    ShimLog("livevid: %ux%u -> %ux%u fmt=%u images=%u gen=%ld in %lld us", g_swapW, g_swapH, w, h, g_swapFmt,
            g_images, (long)g_ctl->dataGen, (long long)MicrosSince(t0.QuadPart));
    return true;
}

// Before the game's swapchain goes away.
static void Release() {
    if (!g_built)
        return;
    for (int i = 0; i < 15000 && !Idle(); ++i)
        Sleep(1);
    if (Idle())
        Destroy();
    else
        Fail("copies still in flight at a swapchain change");
}

// In vkQueuePresentKHR, on the presenting thread, which may use the queue. Returns the present info to use.
static const void* BeforePresent(void* queue, const void* info, VkPresentInfoKHR* patched) {
    if (!g_ctl || g_ctl->failed)
        return info;
    LARGE_INTEGER now;
    QueryPerformanceCounter(&now);
    if (now.QuadPart >= g_ctl->wantUntil)
        return info;
    const LONG fps = g_ctl->wantFps;
    if (fps > 0 && now.QuadPart - g_last < g_ctl->qpcFreq * 3 / (4 * (LONG64)fps))
        return info;
    const VkPresentInfoKHR* pi = (const VkPresentInfoKHR*)info;
    if (!pi || pi->swapchainCount != 1 || pi->pSwapchains[0] != g_swapchain || !g_swapImageCount ||
        pi->pImageIndices[0] >= g_swapImageCount || pi->waitSemaphoreCount > 8 || !g_swapW || !g_swapH)
        return info;

    uint32_t w = g_swapW, h = g_swapH;
    const LONG maxH = g_ctl->wantMaxHeight;
    if (maxH >= 16 && h > (uint32_t)maxH) {
        h = (uint32_t)maxH & ~1u;
        w = (uint32_t)(((uint64_t)g_swapW * h + g_swapH / 2) / g_swapH) & ~1u;
    }
    if (g_built && (w != g_outW || h != g_outH || g_builtFor != g_swapchain)) {
        if (!Idle())
            return info;
        Destroy();
    }
    if (!g_built) {
        if (!g_haveFns) {
            if (!LoadFns()) { Fail("missing Vulkan functions"); return info; }
            HANDLE t = CreateThread(nullptr, 0, CopyThread, nullptr, 0, nullptr);
            if (!t) { Fail("no copy thread"); return info; }
            CloseHandle(t);
            g_haveFns = true;
        }
        if (!Build(w, h)) {
            Destroy();
            Fail("could not create the copy buffers");
            return info;
        }
    }

    int free = -1;
    for (int i = 0; i < kSlots && free < 0; ++i)
        if (!g_slots[i].busy)
            free = i;
    if (free < 0) {
        ++g_ctl->dropped;
        return info;
    }
    Slot& s = g_slots[free];
    const uint32_t img = pi->pImageIndices[0];
    static const uint32_t stages[8] = {kAllCommands, kAllCommands, kAllCommands, kAllCommands,
                                       kAllCommands, kAllCommands, kAllCommands, kAllCommands};
    VkSubmitInfo si = {};
    si.sType = 4;
    si.waitSemaphoreCount = pi->waitSemaphoreCount;
    si.pWaitSemaphores = pi->pWaitSemaphores;
    si.pWaitDstStageMask = stages;
    si.commandBufferCount = 1;
    si.pCommandBuffers = &s.cmds[img];
    si.signalSemaphoreCount = 1;
    si.pSignalSemaphores = &g_sems[img];
    s.qpc = now.QuadPart;
    s.frame = g_frame;
    g_fn.resetFences(g_device, 1, &s.fence);
    if (g_fn.submit(queue, 1, &si, s.fence) != 0) {
        Fail("vkQueueSubmit failed");
        return info;
    }
    s.busy = 1;
    g_queue[g_queueIn++ % kSlots] = free;
    ReleaseSemaphore(g_kick, 1, nullptr);
    // Keep the pace even when presents do not fall on it exactly.
    const LONG64 period = fps > 0 ? g_ctl->qpcFreq / fps : 0;
    g_last = now.QuadPart - g_last < 2 * period ? g_last + period : now.QuadPart;
    ++g_ctl->captured;
    const LONG64 us = MicrosSince(now.QuadPart);
    g_ctl->submitUsSum += us;
    if (us > g_ctl->submitUsMax) g_ctl->submitUsMax = us;

    *patched = *pi;
    patched->waitSemaphoreCount = 1;
    patched->pWaitSemaphores = &g_sems[img];
    return patched;
}
} // namespace livevid

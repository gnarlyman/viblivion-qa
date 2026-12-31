# (Original Oblivion Bug) BSTPersistentList: ~BSTPersistentList() orphans pNextFreeItem nodes from NiTAbstractPoolAllocator<unsigned int>

**Classification:** Game Issue (`viblivion`) — Vanilla Oblivion 1.2 Memory Leak (`BSShader`).

## Live Soak Evidence (Build `#408`, `qa-live-rc9`, `~9.85h` continuous runtime)
Read-only `ReadProcessMemory` audit against `NiTAbstractPoolAllocator<unsigned int>` (`ms_pkBlockHeader` RVA `+0x10f1700`, `ms_pkFreeMem` RVA `+0x10f1708`):
- **`batch1_neutral` (Veyra, `PID 19352`, spectral/ghost alpha combat at Vitharn Keep):** `4,585` pool blocks (`9,390,080` 24-byte `AllocNode`s = **`214.92 MiB`** committed), with only **`85` nodes** on `ms_pkFreeMem` (`~9.38M` leaked nodes; grew `+3` blocks / `+144 KiB` in 2 min inside a single interior cell).
- **`batch1_good` (Elara, `PID 25408`):** `356` blocks (`729,088` nodes = **`16.69 MiB`**).

## Root Cause
- In Oblivion 1.2 (`OBLIVION_VERSION >= OBLIVION_1_2_0214`), `BSTPersistentList::RemoveAll()` (`src/BSShared/BSTPersistentList.h:135-140`) calls `CleanUnusedNodes()` and parks `pHead` in the per-list cache `pNextFreeItem` instead of returning nodes to `NiTPointerAllocator<unsigned int>::ms_pkFreeMem`.
- `virtual ~BSTPersistentList() {}` (`src/BSShared/BSTPersistentList.h:51`) is an empty no-op.
- Dynamically `delete`d `BSFadeGroup`s (`kFadeGroups` in `BSShaderAccumulator::RenderAlphaGeometry()` `src/BSShader/BSShaderAccumulator.cpp:1201-1203`, plus `ClearRenderPasses()` `1127-1155`, `~BSShaderAccumulator()` `1333-1376`, `kMorphGroups` `2072-2081`, and `2192-2199`) call `RemoveAll()` once and then invoke the no-op destructor + `operator delete()`, permanently orphaning `pNextFreeItem`.

## Fix & Rollout Note
Under `#elif defined(VIBLIVION)` in `BSTPersistentList::~BSTPersistentList()` (`src/BSShared/BSTPersistentList.h`), drain both `pHead` and `pNextFreeItem` back to `ms_pkFreeMem` when `NiTPointerAllocator<unsigned int>::ms_pkBlockHeader` is still non-null (guarded against post-`NiMainSDM::Shutdown()` static teardown). Rollout to `integration/qa-live` and live soak careers is intentionally deferred so Build `#408` careers keep accumulating uninterrupted uptime.

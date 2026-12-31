# hkNiTriStripsShape::operator new leaves m_memSizeAndFlags uninitialized, leaking ~410 MiB (+ ~385 MiB heap pinning) over 30h

- **Classification:** Game Issue (`viblivion`) — Havok / x64 Memory Leak (vanilla + x64-amplified)
- **Severity:** **HIGH** (`409.90 MiB` direct + `~385 MiB` NT heap segment pinning at 30h; `13.66 MiB/h` / `~0.062 MiB/cell_load` continuous leak)
- **Affected Builds:** ALL builds observed (`#408`, `#410`, `#411`, `#413`, and `new-coke/viblivion:main`)
- **Audit Evidence:** `E:\ViblivionQA\reviews\pid25408-health\report.md` (live read-only `PID 25408` `batch1_good` @ 30.02h + offline 29.28h `#408` dump `F:\ViblivionQA\dumps\kept\batch1_neutral_202\Oblivion64.exe.19352.dmp`)

## Root Cause
`hkNiTriStripsShape::operator new` (`src/BSHavok/hkNiTriStripsShape.h:180-187`) allocates from `g_formHeap` instead of `hkMemory::allocateChunk`, without initializing `hkReferencedObject::m_memSizeAndFlags` (`+0x08`).

On x64, `99.92%` (`147,780 / 147,897`) of allocations land on `m_memSizeAndFlags == 0` (fresh zeroed pages or recycled `NiRefObject` LFH slots where `m_uiRefCount == 0` sits at `+0x08`). When the owning `bhkNiTriStripsShape` releases its reference, `hkReferencedObject::removeReference()` (`src/Havok/sdk/include/common/hkbase/baseobject/hkReferencedObject.inl:17-23`) treats `m_memSizeAndFlags == 0` as a permanent no-op and never invokes `~hkNiTriStripsShape()` or `operator delete`.

## Live & Offline Dump Proof
| Process / Dump | Build & Uptime | Live `bhkNiTriStripsShape::iCount` | Leaked `hkNiTriStripsShape` (`msf == 0`) | Direct Pinned Memory |
| :--- | :--- | ---: | ---: | ---: |
| `PID 25408` (`batch1_good`) | `#408` / `30.02 h` | `1,508` | **`147,780`** | **`409.90 MiB`** (`18.04` shapes + `4.64` `pShapesA` + `4.70` `NiTriStripsData` + **`382.52` vertex/normal/UV/strip arrays**) |
| `Oblivion64.exe.19352.dmp` (`batch1_neutral`) | `#408` / `29.28 h` | `715` | **`76,588`** | Fleet-wide confirmation |

Of `33,882` live `NiTriStripsData` objects in `PID 25408`, **`32,401` (`95.6%`)** are permanently pinned by leaked `hkNiTriStripsShape` instances (while only `12,980` `NiTriStrips` remain alive). Interleaving these `180,181` permanent allocations across `200 × 16 MiB` Windows NT `__acrt_heap` segments also pins `>2.1M` already-freed LFH slots open.

## Fix
Under `#ifdef VIBLIVION` in `hkNiTriStripsShape::operator new` (`src/BSHavok/hkNiTripsShape.h:180-187`), initialize `m_memSizeAndFlags` before returning `pRaw` (safe because `hkNiTriStripsShape::operator delete` uses the `pRaw[-1]` pad offset back into `g_formHeap`, never `hkMemory::deallocateChunk`):

```cpp
((hkReferencedObject*)pRaw)->m_memSizeAndFlags = static_cast<hkUint16>(uiSize);
```

Verify in `hkNiTriStripsShape` constructor and `hkReferencedObject::removeReference()` that `m_memSizeAndFlags` is not overwritten or asserted against `hkMemory`, and add a standalone cell-load/unload soak check confirming `hkNiTriStripsShape` counts return near `bhkNiTriStripsShape::iCount`.

## Standalone Reproduction (`Oblivion64.exe` only)
Load any save and cycle cell loads (`coc` between exterior/interior cells with triangle-strip Havok collision, e.g., caves/dungeons/Bruma/Chorrol) while inspecting `hkNiTriStripsShape` heap count vs `bhkNiTriStripsShape::iCount` (`+0x12cbeb0` on `#408`). Without the fix, `hkNiTriStripsShape` grows monotonically (`~22` shapes / cell load) while `bhkNiTriStripsShape::iCount` stays bounded near `~700–1,500`.

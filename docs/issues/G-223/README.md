# G-223 · Model::iRefCount underflow on invisibility.nif prevents TryAndRemoveModel eviction

- **Classification:** **Game Issue (`viblivion`)** — Low-priority Minor Memory Leak / Refcount Underflow
- **Affected Builds:** `#408`, `#410`, `#411`, `#413`, and `new-coke/viblivion:main`
- **Impact:** `< 0.05 MiB` over 30.0h (`1` stuck `Model` out of `1,596` in `pModelMap` on `PID 25408`, `batch1_good` / Elara). Logged for complete audit coverage; deferred behind `G-221` (`409.90 MiB`) and `G-222` (`4,469` leaked messages) to avoid conflicting with `stack:threading-render` (`ModelLoader.cpp`).

## Root Cause
During the 30-hour read-only memory audit (`E:\ViblivionQA\reviews\pid25408-health\report.md`), `ModelLoader::pModelMap` held `magiceffects\invisibility.nif` with `Model::iRefCount == -2` (`SInt32`).
- `src/TESShared/ModelLoader.h:591` — `UInt16 GetRefCount() { return this->iRefCount; }` wraps `-2` to `0xFFFE` (`65534`).
- `src/TESShared/ModelLoader.h:602` — `DecRefCount()` executes `InterlockedDecrement((volatile LONG*)&iRefCount)` without clamping at `0`.
- `src/TESShared/ModelLoader.cpp:544` — `TryAndRemoveModel` checks `GetRefCount() != 0`, so the underflowed model is never evicted.
- Also noted as cosmetic-only in the same audit: `bhkCapsuleShape::iCount == -24,130` (diagnostic counter underflow only, zero leaked memory).

## Recommended Fix (Deferred — `stack:threading-render` overlap)
Under `#ifdef VIBLIVION`, prevent `Model::DecRefCount()` / `ModRefCount()` from decrementing below `0` (or check `apModel->iRefCount <= 0` in `TryAndRemoveModel`), and audit the unbalanced decrement caller for `magiceffects\invisibility.nif`.

## Evidence
- Full 30h audit report: `E:\ViblivionQA\reviews\pid25408-health\report.md`
- Raw attribution data: `E:\ViblivionQA\reviews\pid25408-health\deep_leak_attribution_25408.json`

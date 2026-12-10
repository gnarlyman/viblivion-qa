# ~~G-09 (`P1`): `LockFreeMap<Actor*, NiPointer<LipTask>>::IsKeyGreaterOrEqual` 64-Bit Pointer Truncation~~

| Field | Value |
|---|---|
| **ID** | `G-09` |
| **Domain** | Game Issue |
| **Category / Title** | 64-bit / x64 Pointer Truncation (`LockFreeMap`) |
| **Status** | ~~**MERGED ON `main` (PR #50 (`18997ed`))**~~ |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Replaced 32-bit `UInt32` pointer casts in `LipSyncBackgroundManager.cpp` & `ModelLoader.cpp` with full 64-bit `uintptr_t` key/bucket math under `TES4_PTR64`

## Evidence & References

[PR #50](https://github.com/new-coke/viblivion/pull/50) (`fix/x64-pointer-truncations`) / `--high-va` + `audit-x64` clean

## Detailed Notes (Section B — Open Game Issues (PRs `#40..#57` Opened Upstream))

### G-09 (`P1`): `LockFreeMap<Actor*, NiPointer<LipTask>>::IsKeyGreaterOrEqual` 64-Bit Pointer Truncation
- **Domain & Classification:** **Game Issue** (`viblivion`) — *64-bit / x64 Pointer Truncation (`LockFreeMap` Key Ordering)*
- **Status:** **OPEN UPSTREAM — [PR #50](https://github.com/new-coke/viblivion/pull/50) (`fix/x64-pointer-truncations`, `b27`/`b28` Verified)**
- **Root Cause (`file:line`):**
  - In [LipSyncBackgroundManager.cpp:407-410](https://github.com/new-coke/viblivion/blob/main/src/Oblivion/AI/LipSyncBackgroundManager.cpp#L407-L410), `LockFreeMap<Actor*,NiPointer<LipTask> >::IsKeyGreaterOrEqual(Actor* aKey1, Actor* aKey2)` truncates both 64-bit `Actor*` pointers to 32-bit `UInt32` (`return (UInt32)(uintptr_t)aKey1 >= (UInt32)(uintptr_t)aKey2;`) instead of `return aKey1 >= aKey2;` (unlike `IsKeyEqual` at `L450-453` and the sibling specializations at `L510-520`). When `Actor*` heap objects reside above `4 GiB` across distinct high-32-bit regions, sorted bucket traversal in `LipMap.SetAt` / `GetAt` / `RemoveAt` (`L340-360`) mis-orders keys and fails to match or cancel queued `LipTask` entries.
- **Standalone In-Game Reproduction / Verification (`Oblivion64.exe` only):**
  - Verified directly at [LipSyncBackgroundManager.cpp:407-410](https://github.com/new-coke/viblivion/blob/main/src/Oblivion/AI/LipSyncBackgroundManager.cpp#L407-L410) (`vibqa audit-x64` `PTR_TRUNC_CAST`). Reproduces in `Oblivion64.exe` when dialogue triggers `LipSyncBackgroundManager::BuildLipSynicFile` / `CancelLipFile` for `Actor*` instances allocated above `0x100000000` whose low 32 bits invert their 64-bit order.
- **Local Fix & Verification (`d36da11`, No PR Opened):** Restored full `uintptr_t` key/bucket hashing in `LipSyncBackgroundManager.cpp:395-417` and sibling `ModelLoader.cpp:4113-4117` under `#ifdef TES4_PTR64`, clearing all `LockFreeMap` `PTR_TRUNC_CAST` findings ([08_g09_g12_g17_g18_g25_memory_x64.png](<artifacts_root>/artifacts/resolution_evidence/08_g09_g12_g17_g18_g25_memory_x64.png)).

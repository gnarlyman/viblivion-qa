# ~~G-25 (`P1`): `TESRegionPointList` 64-Bit List-Head Layout Aliasing & UAF~~

| Field | Value |
|---|---|
| **ID** | `G-25` |
| **Domain** | Hidden Game Issue |
| **Category / Title** | 64-bit / x64 List-Head Aliasing (`TESRegionPointList`) |
| **Status** | ~~**MERGED ON `main` (PR #50 (`18997ed`))**~~ |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Surfaced by `audit-x64` v2: replaced `UInt32 uiHeadPoint/uiHeadNext` aliasing `BSSimpleList::m_pkNext` at `+0x08` with `uintptr_t` under `TES4_PTR64`

## Evidence & References

[PR #50](https://github.com/new-coke/viblivion/pull/50) (`fix/x64-pointer-truncations`) / `audit-x64` v2

## Detailed Notes (Section B2 — Newly Surfaced Hidden Bugs (`G-25`..`G-27`, Found by Upgraded `vibqa audit-x64` v2 — PRs Opened Upstream))

### G-25 (`P1`): `TESRegionPointList` 64-Bit List-Head Layout Aliasing & UAF
- **Domain & Classification:** **Hidden Game Issue** (`viblivion`) — *64-bit / x64 Memory Layout & Pointer Truncation*
- **Status:** **OPEN UPSTREAM — [PR #50](https://github.com/new-coke/viblivion/pull/50) (`fix/x64-pointer-truncations`, `b27`/`b28` Verified)**
- **Root Cause & Fix:** `TESRegionPointList.h` stored `UInt32 uiHeadPoint` / `UInt32 uiHeadNext` aliasing 64-bit `BSSimpleList<TESRegionPoint*>::m_pkNext` (`+0x08`). Fixed to `uintptr_t` under `#ifdef TES4_PTR64` in `TESRegionPointList.h:79-85` and `TESRegionPointList.cpp:332-338` ([08_g09_g12_g17_g18_g25_memory_x64.png](<artifacts_root>/artifacts/resolution_evidence/08_g09_g12_g17_g18_g25_memory_x64.png), [11_hidden_bug_detection_methods.png](<artifacts_root>/artifacts/resolution_evidence/11_hidden_bug_detection_methods.png)).
- **Standalone In-Game Reproduction (`Oblivion64.exe` on `main` `f3128e1`):** Generate or edit region polygon vertices whose `TESRegionPoint*` node list occupies addresses `>= 4 GiB` -> 32-bit `uiHeadPoint`/`uiHeadNext` corrupts upper pointer bits and crashes/mis-traverses points in `TESRegionPointList::Add`.

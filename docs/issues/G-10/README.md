# ~~G-10 (`P1`): `PackageLocation::Compare` 64-Bit Pointer Truncation~~

| Field | Value |
|---|---|
| **ID** | `G-10` |
| **Domain** | Game Issue |
| **Category / Title** | 64-bit / x64 Pointer Truncation (`PackageLocation`) |
| **Status** | ~~**MERGED ON `main` (PR #50 (`18997ed`))**~~ |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Restored full 64-bit pointer equality in `PackageLocation.cpp:218-232` under `TES4_PTR64`

## Evidence & References

[PR #50](https://github.com/new-coke/viblivion/pull/50) (`fix/x64-pointer-truncations`) / `audit-x64` clean

## Detailed Notes (Section B — Open Game Issues (PRs `#40..#57` Opened Upstream))

### G-10 (`P1`): `PackageLocation::Compare` 64-Bit Pointer Truncation
- **Domain & Classification:** **Game Issue** (`viblivion`) — *64-bit / x64 Pointer Truncation (AI Package Location Comparison)*
- **Status:** **OPEN UPSTREAM — [PR #50](https://github.com/new-coke/viblivion/pull/50) (`fix/x64-pointer-truncations`, `b27`/`b28` Verified)**
- **Root Cause (`file:line`):**
  - In [PackageLocation.cpp:210-227](https://github.com/new-coke/viblivion/blob/main/src/TESShared/PackageLocation.cpp#L210-L227), `PackageLocation::Compare(PackageLocation* apCompare)` compares `GetLocReference()`, `GetLocCell()`, and `GetLocObject()` using `(UInt32)(uintptr_t)` casts (`L218`, `L220`, `L222`). Truncating live `TESObjectREFR*`, `TESObjectCELL*`, and `TESForm*` pointers to 32 bits causes distinct targets sharing the same low 32 address bits above `4 GiB` to falsely report `false` (equal).
- **Standalone In-Game Reproduction / Verification (`Oblivion64.exe` only):**
  - Verified directly at [PackageLocation.cpp:218-223](https://github.com/new-coke/viblivion/blob/main/src/TESShared/PackageLocation.cpp#L218-L223) (`vibqa audit-x64` `PTR_TRUNC_CAST`). Triggered in `Oblivion64.exe` whenever `PackageLocation::Compare` evaluates two distinct `TESObjectREFR*` / `TESObjectCELL*` / `TESForm*` heap allocations above `4 GiB` whose low 32 bits match.
- **Local Fix & Verification (`f7dee83`, No PR Opened):** Compared full 64-bit pointers directly under `#ifdef TES4_PTR64` (`PackageLocation.cpp:218-232`); verified clean in `audit-x64` v2 and 63-scenario `b28` sweep ([08_g09_g12_g17_g18_g25_memory_x64.png](<artifacts_root>/artifacts/resolution_evidence/08_g09_g12_g17_g18_g25_memory_x64.png)).

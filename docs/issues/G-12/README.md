# ~~G-12 (`P0`): `OBSE/common/ISingleton.h:24` `(int)this` Pointer Truncation Hidden by `obse_prefix.h:3` (`C4311`/`C4312`)~~

| Field | Value |
|---|---|
| **ID** | `G-12` |
| **Domain** | Game Issue |
| **Category / Title** | 64-bit / x64 Pointer Truncation & Warnings (`OBSE`) |
| **Status** | ~~**MERGED ON `main` (PR #51 (`a477d9f`))**~~ |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Replaced `(int)this` in `ISingleton.h` with `ptrdiff_t` + re-enabled `C4311/C4312` across `obse_prefix.h` (`WARNING_SUPPRESSED_PTR_TRUNC = 0`), fixed `ArrayVar.cpp`/`Commands_Script.cpp`/`EventManager.cpp`/`FunctionScripts.cpp` (`V#849` `--high-va` pass)

## Evidence & References

[PR #51](https://github.com/new-coke/viblivion/pull/51) (`fix/obse-isingleton-x64`) / `V#849`, `audit-x64` `0` left

## Detailed Notes (Section B — Open Game Issues (PRs `#40..#57` Opened Upstream))

### G-12 (`P0`): `OBSE/common/ISingleton.h:24` `(int)this` Pointer Truncation Hidden by `obse_prefix.h:3` (`C4311`/`C4312`)
- **Domain & Classification:** **Game Issue** (`viblivion`) — *64-bit / x64 Pointer Truncation & Compiler Warning Suppression (`OBSE`)*
- **Status:** **OPEN UPSTREAM — [PR #51](https://github.com/new-coke/viblivion/pull/51) (`fix/obse-isingleton-x64`, `b27`/`b28` Verified)**
- **Root Cause (`file:line`):**
  - In [OBSE/common/ISingleton.h:20-25](https://github.com/new-coke/viblivion/blob/main/src/OBSE/common/ISingleton.h#L20-L25), `ISingleton<T>::ISingleton()` computes `int offset = (int)(T *)1 - (int)(ISingleton <T> *)(T *)1;` (`L23`) and `ms_Singleton = (T *)((int)this + offset);` (`L24`), truncating `this` to signed 32-bit `int` (losing upper 32 bits and sign-extending bit 31). MSVC pointer-truncation diagnostics (`C4311`/`C4312`) are suppressed locally in [ISingleton.h:6](https://github.com/new-coke/viblivion/blob/main/src/OBSE/common/ISingleton.h#L6) and globally across OBSE in [OBSE/obse_prefix.h:3](https://github.com/new-coke/viblivion/blob/main/src/OBSE/obse_prefix.h#L3) (`#pragma warning(disable: 4018 4244 4267 4305 4288 4312 4311 4996)`).
- **Standalone In-Game Reproduction / Verification (`Oblivion64.exe` only):**
  - Verified directly at [ISingleton.h:24](https://github.com/new-coke/viblivion/blob/main/src/OBSE/common/ISingleton.h#L24) and [obse_prefix.h:3](https://github.com/new-coke/viblivion/blob/main/src/OBSE/obse_prefix.h#L3) (`vibqa audit-x64`). Instantiating any `ISingleton<T>` object at a heap VA `>= 0x80000000` corrupts `ms_Singleton`, causing an immediate `0xC0000005` dereference crash on `GetSingleton()`.
- **Local Fix & Verification (`498f59a`, No PR Opened):** Replaced `(int)` arithmetic with `ptrdiff_t`/`uintptr_t` (`ISingleton.h`), re-enabled `C4311`/`C4312` across `obse_prefix.h` & `ISingleton.h` (`WARNING_SUPPRESSED_PTR_TRUNC = 0`), fixed surfaced sites in `ArrayVar.cpp`, `Commands_Script.cpp`, `EventManager.cpp`, and `FunctionScripts.cpp`, and verified `63/63` OBSE TUs cleanly + `s_obse_core_runtime` `--high-va` (`V#849` `exit=0`).

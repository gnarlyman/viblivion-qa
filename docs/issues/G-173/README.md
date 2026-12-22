# G-173: `MemoryHeap::GetAvailablePhysicalMemory` & `GetStats` Truncate 64-Bit `SIZE_T` Physical RAM Counts Modulo 4 GiB

| Field | Value |
| --- | --- |
| **ID** | `G-173` (promoted from [`S-27`](../S-27/README.md)) |
| **Domain** | Game Issue (`viblivion`) / 64-bit / x64 |
| **PR Relation** | `NONE` |
| **Status** | **OPEN — Runtime-confirmed on `origin/main` @ `81c0ecd` (Build `#355`)** |
| **Root Cause** | `src/SDK/BSMemory/MemoryHeap.cpp:419-424, 434-438, 608-616` (ripple: `src/Oblivion/Misc/Main.cpp:1389, 2499, 6600`) |

## Evidence

- **Run:** `vib_run_13823` (Build `#355` `static-audit-81c0ecd`, `--guard-heap 0`, exit `0`)
- **Host Physical RAM Before Launch:** `Total = 66,935,400 KB (~63.8 GiB)`, `Free = 34,943,180 KB (34,124.20 MB; mod 4096 = 1,356.199 MB)`
- **`Harness.log` Output:**
  ```
  103.049 con: > wm 0
  103.049 con: Free memory [is]: 422.137 MB
  103.249 con: > wm 512
  103.249 con: Free memory [was]: 418.102 MB
  103.249 con: Free memory [is]: 418.102 MB
  103.849 con: > wm 512
  103.849 con: Free memory [is]: 415.516 MB
  ```
- **Analysis:** `kStatus.dwAvailPhys` (~33 GiB free minus ~934 MB startup footprint) is truncated from 64-bit `SIZE_T` to 32-bit `UInt32` (`dwAvailPhys % 4096 MiB`), printing `422.137 MB` on a 64 GiB system. Additionally, `MemoryHeap::InitHeap` (`MemoryHeap.cpp:434-438`) zeroes `uiMinFreePhys = 0` and returns early under `#ifdef VIBLIVION` (skipping `:531`), so `GetStats` (`:608-616`) leaves `uiMinFreePhys == 0` and wraps `uiTotalPhys`, `uiUsedPhys`, and `uiPeakUsedPhys` modulo 4 GiB.

## Standalone Reproduction (`Oblivion64.exe` only, any save or new game)

1. Launch `Oblivion64.exe` on any 64-bit Windows PC with `> 4 GiB` of free physical RAM.
2. From any loaded save (or new game), open the console (`` ` ``) and execute:
   ```
   wm 0
   ```
3. **Actual result:** Console prints `Free memory [is]: <X> MB` strictly `< 4096.000 MB`, matching `(OS_avail_phys_bytes % 4294967296) / 1048576.0f`.

## Proposed Fix

Widen `MemoryHeap::GetAvailablePhysicalMemory()` (and standalone `Main.cpp:1389` plus `MemoryHeap::Stats` physical-memory fields) to `size_t` (or saturate `UInt32` callers at `0xFFFFFFFFu`), and initialize `uiMinFreePhys` inside the `#ifdef VIBLIVION` early-return branch of `MemoryHeap::InitHeap`.

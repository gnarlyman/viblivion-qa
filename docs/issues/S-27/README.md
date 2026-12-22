# S-27: `MemoryHeap::GetAvailablePhysicalMemory` & `GetStats` Truncate 64-Bit `SIZE_T` Physical RAM Counts Modulo 4 GiB

| Field | Value |
|---|---|
| **ID** | `S-27` |
| **Domain** | Game Issue (`viblivion`) / `64-bit / x64` |
| **Rule / Axes** | `PB-005` (`X64_PORT_ABI`, `BUFFER_ARITHMETIC`) |
| **Severity** | `MEDIUM` |
| **PR Relation** | `NONE` |
| **Status** | **PROMOTED -> [`G-173`](../G-173/README.md)** (confirmed modulo-4-GiB wrap `422.137 MB` on `34,124.20 MB` free host in `vib_run_13823`, Build `#355`) |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
On 64-bit Windows, `MEMORYSTATUS::dwTotalPhys` and `MEMORYSTATUS::dwAvailPhys` are 64-bit `SIZE_T` values populated with full >4 GiB physical byte counts by x64 `GlobalMemoryStatus`. `MemoryHeap::GetAvailablePhysicalMemory` (`src/SDK/BSMemory/MemoryHeap.cpp:419-424`) returns `kStatus.dwAvailPhys` as `UInt32`, silently discarding bits `63..32` (`dwAvailPhys % 4 GiB`) rather than returning `size_t` or saturating. In addition, `MemoryHeap::InitHeap` (`MemoryHeap.cpp:434-438`) zeroes `uiMinFreePhys` to `0` and returns early under `#ifdef VIBLIVION` (skipping `MemoryHeap.cpp:531`), so `MemoryHeap::GetStats` (`MemoryHeap.cpp:608-616`) evaluates `if (status.dwAvailPhys < uiMinFreePhys)` (`SIZE_T < 0`, permanently false) and truncates `dwTotalPhys`, `dwTotalPhys - dwAvailPhys`, and `dwTotalPhys - uiMinFreePhys` modulo 4 GiB into `Stats::{uiTotalPhys, uiUsedPhys, uiPeakUsedPhys}`.

## Chronological Witness (`T0..Tk`)
- **T0 (`src/SDK/BSMemory/MemoryHeap.cpp:1451 -> 434-438`):** `g_formHeap` initializes under `#ifdef VIBLIVION`, zeroing `uiMinFreePhys = 0` and returning early.
- **T1 (`src/TESShared/TESScriptFunctions.cpp:7685,7688`):** Console command `WasteMemory` (`wm`) calls `g_formHeap.GetAvailablePhysicalMemory()`.
- **T2 (`src/SDK/BSMemory/MemoryHeap.cpp:419-424`):** 64-bit `kStatus.dwAvailPhys` truncates to `UInt32`, reporting `availPhys % 4096 MB` (and jumping upward when allocations cross a 4 GiB boundary).
- **T3 (`src/SDK/BSMemory/MemoryHeap.cpp:608-616`):** `GetStats` leaves `uiMinFreePhys == 0` and wraps `uiTotalPhys`, `uiUsedPhys`, and `uiPeakUsedPhys` modulo 4 GiB.

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
1. Launch `Oblivion64.exe` on any Windows x64 system with `> 4 GiB` available RAM.
2. Open the console (`~`) and run `wm 0` (followed by `wm 64` steps across a 4 GiB boundary).
3. **Confirming oracle:** Console prints `Free memory [is]: <X> MB` strictly `< 4096.000` matching `(OS_avail_phys % 4 GiB) / 1 MiB` and wrapping upward across 4 GiB boundaries.
4. **Falsifying oracle:** Console prints true `> 4096 MB` free RAM or a non-wrapping saturated ceiling.

## Proposed Fix & Ripple Surface
- Widen `GetAvailablePhysicalMemory()` (or saturate `UInt32` callers at `0xFFFFFFFFu` if preserving 32-bit `Stats` layout, or widen `uiMinFreePhys` / `Stats` physical fields to `size_t` under `#ifdef VIBLIVION`) and initialize `uiMinFreePhys` in the `#ifdef VIBLIVION` branch of `InitHeap`.
- **Ripple checks:** `src/Oblivion/Misc/Main.cpp:1389` (`GetAvailablePhysicalMemory`), `src/TESShared/TESScriptFunctions.cpp:7684-7688` (`Script::WasteMemory`), and `src/Oblivion/Misc/Main.cpp:2499,6600` (`GetStats` callers).

- **Audit Unit / Packet:** `AU-0-3-3` / `PKT-AU-0-3-3-01` (`origin/main` @ `81c0ecd`, Tier-0 direct `Gemini Carbon (High)`)

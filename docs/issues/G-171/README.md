# G-171: `ArrayVarMap::Load` unbounded `std::set` `arrayID` gap-fill allocates multi-GB RAM and stalls/hangs load

| Field | Value |
| --- | --- |
| **ID** | `G-171` (promoted from [`S-18`](../S-18/README.md)) |
| **Domain** | Game Issue (`viblivion`) / Save & Serialization (OBSE) |
| **PR Relation** | **`OVERLAPS_OPEN_PR(#71)_STILL_PRESENT`** — PR `#71` bounds `numRefs` resize but leaves the `while (lastIndexRead < arrayID)` gap-fill loop intact |
| **Status** | **OPEN — Runtime-confirmed hang & +3.28 GB commit spike on `origin/main` @ `81c0ecd` (Build `#355`)** |
| **Root Cause** | `src/OBSE/ArrayVar.cpp:1265-1323`; `src/OBSE/VarMap.h:14-15, 158-163`; `src/OBSE/Serialization.cpp:582-591` |

## Evidence

| Run | Guard Heap | Result | Frame / Stall | Peak Private Commit (`RHI.log`) |
| --- | ---: | --- | --- | ---: |
| `vib_run_13810` (baseline `weye.ess`) | `0` | `ok` | `0.30 s` load | `696 MB` |
| `vib_run_13814` (`s18_arvr`) | `1` | `timeout` (solid hang) | Frame `181`, `0.0` FPS `24.2 s..57.3 s` (0 lines after `> load s18_arvr`) | (hung in `Core_PreloadCallback`) |
| `vib_run_13820` (`s18_arvr`) | `0` | `timeout` (~7 s stall pushed past 45 s cap) | Frame `182` stalled ~7 s (`13.1 s..23.1 s`) before `Game Loaded` | **`3,972 MB` (`+3,281 MB` vs `691 MB` pre-load, ~51.3 B/node for `67,108,864` `std::set` nodes)** |

## Standalone Reproduction (`Oblivion64.exe` only)

1. Generate the paired test save + co-save using [`repro/build_s18_obse.py`](repro/build_s18_obse.py) from any existing `.ess` + `.obse` pair containing an `ARVS` chunk (inserts a single 16-byte `ARVR` v1 record with `arrayID = 0x04000000`, `numRefs = 1`, `numElements = 0`):
   ```
   python build_s18_obse.py <base.obse> <base.ess> <Saves_dir>
   ```
2. Copy `s18_arvr.ess` and `s18_arvr.obse` into `Documents\My Games\Oblivion\Saves\` and launch `Oblivion64.exe`.
3. Load any save (or start a new game), open the console (`` ` ``), and run:
   ```
   load s18_arvr
   ```
4. **Actual result:** A 358-byte `.obse` file triggers a `~3.28 GB` private memory jump and ~7 s main-thread freeze on the default heap (larger `arrayID` such as `0x10000000` hits `~12.8 GB` / `std::bad_alloc` OOM; under page heap `TES4_GUARD_HEAP=1` it hangs immediately inside `Core_PreloadCallback`).

## Proposed Fix

Replace per-ID `std::set<UInt32>` gap materialization in `VarMap` with free `[low, high)` intervals or a high-water cursor plus bounded freelist, and reject implausible `arrayID` jumps during load. Reset `g_ArrayMap` cleanly on preload exceptions.

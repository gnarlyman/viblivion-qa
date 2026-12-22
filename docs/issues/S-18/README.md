# S-18: ArrayVarMap::Load unbounded std::set arrayID gap-fill loop (and unchecked numRefs resize) OOM hang

| Field | Value |
| --- | --- |
| **ID** | `S-18` |
| **Domain** | Game Issue (`viblivion`) / Save / Serialization (OBSE) |
| **Rule / Severity** | `PB-004` / **`HIGH`** |
| **Audit Unit / Packet** | `AU-1D-1` / `PKT-cosave_serialization-03` (`origin/main` @ `81c0ecd`) |
| **PR Relation** | `OVERLAPS_OPEN_PR(#71)_STILL_PRESENT` |
| **Status** | **PROMOTED -> [`G-171`](../G-171/README.md)** (`OVERLAPS_OPEN_PR(#71)_STILL_PRESENT`; confirmed hang in `vib_run_13814` `--guard-heap 1` and `+3,281 MB` / ~7 s stall in `vib_run_13820` `--guard-heap 0`, Build `#355`) |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof

- **Locations:** `src/OBSE/ArrayVar.cpp:1265-1323; src/OBSE/VarMap.h:14-15,158-163; src/OBSE/Serialization.cpp:582-591`
- ArrayVarMap::Load passes unchecked numRefs to refs.resize(numRefs) (fixed in PR #71) and runs uncapped while (lastIndexRead < arrayID) SetIDAvailable(lastIndexRead++) (still present in PR #71), allocating one std::set<UInt32> node per gap ID. HandleLoadGame catch(...) skips HandleNewGame() during s_preloading == true, leaking multi-GB allocations.

## Chronological Witness (`T0..Tk`)

- T0 (InternalSerialization.cpp:256): Core_PreloadCallback calls g_ArrayMap.Load(intfc) with s_preloading = true.
- T1 (ArrayVar.cpp:1268-1271): Unchecked numRefs passed to refs.resize(numRefs) on origin/main.
- T2 (ArrayVar.cpp:1314-1317, VarMap.h:158-163): Uncapped gap-fill inserts O(arrayID) red-black tree nodes into std::set<UInt32> availableVars.
- T3 (Serialization.cpp:582-591): OOM std::bad_alloc caught during preload without resetting g_ArrayMap.

## Stage-4 Runtime Proof Plan (Zero Game Code Edits)

Place paired arvr_gap.ess + arvr_gap.obse (single ARVR v1 chunk with arrayID = 0x10000000, numRefs = 1, numElements = 0) and run `load arvr_gap` -> multi-GB hang / std::bad_alloc.

## Proposed Fix Direction & Ripple Surface

- **Fix:** Replace per-ID std::set<UInt32> gap materialization in VarMap with free [low, high) intervals or high-water cursor + bounded freelist, rejecting implausible arrayID jumps.
- `HORIZONTAL_SIBLING` `src/OBSE/StringVar.cpp:StringVarMap::Load` — Inherits same VarMap std::set<UInt32> availableVars.
- `SINK_CALLSITE_SIBLING` `src/OBSE/Serialization.cpp:HandleLoadGame (582-591)` — Skips state reset on preload exception.

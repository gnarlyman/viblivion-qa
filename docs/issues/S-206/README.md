# S-206: OBSEHooks::PreLoadGame/LoadGame/NewGame omit InventoryReference::Clean(), leaving dangling world pointers across LoadGame/NewGame

| Field | Value |
|---|---|
| **ID** | `S-206` |
| **Domain** | Game Issue (`viblivion`) / `Save / Serialization` |
| **Rule / Axes** | `PB-011` (`OBSE_RUNTIME`, `RAW_PTR_LIFETIME`, `TEARDOWN_ORDER`) |
| **Severity** | `HIGH` |
| **PR Relation** | `OVERLAPS_OPEN_PR(#144)_STILL_PRESENT` |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
`OBSEHooks::OnFrame()` (`src/OBSE/obse.cpp:66-67`) is the sole caller of `InventoryReference::Clean()` in `Oblivion64.exe`. `OBSEHooks::PreLoadGame`, `LoadGame`, `PostLoadGame`, and `NewGame` (`src/OBSE/obse.cpp:112-156`) and `Core_PreloadCallback`/`Core_NewGameCallback` (`src/OBSE/InternalSerialization.cpp:203-262`) reset `g_ArrayMap` and `g_StringMap` but leave `InventoryReference::s_refmap` populated across world teardown. Any intra-frame save load (QuickLoad `F9`, console `load`, or `MenuMode` script + `LoadMenu`/`NewGame`) occurring after an OBSE script creates/modifies an `InventoryReference` destroys the pre-load `m_containerRef` and `ExtraContainerChanges` data while `s_refmap` retains raw pointers, arming a `0xC0000005` UAF on the next frame's `OBSEHooks::OnFrame()` -> `InventoryReference::Clean()`.

## Chronological Witness (`T0..T4`)
- **T0 (`src/Oblivion/Misc/Main.cpp:2762`):** `OBSEHooks::OnFrame()` runs at the top of Frame `N` with `s_refmap` empty.
- **T1 (`src/OBSE/InventoryReference.cpp:299`):** Later in Frame `N`, an OBSE script populates `s_refmap` with raw `m_containerRef` / `m_data` pointers (and optional deferred actions such as `RemoveMeIR`/`CopyIR`).
- **T2 (`src/OBSE/obse.cpp:112-115`):** `TESSaveLoadGame::LoadGame` invokes `OBSEHooks::PreLoadGame()`, which does not call `InventoryReference::Clean()`.
- **T3 (`src/OBSE/obse.cpp:119-132`):** World revert frees the pre-load references and `ExtraDataList` allocations while `s_refmap` stays non-empty across `kMessage_LoadGame` / `kMessage_PostLoadGame`.
- **T4 (`src/OBSE/obse.cpp:66-67` -> `src/OBSE/InventoryReference.cpp:304`):** Frame `N+1` calls `InventoryReference::Clean()` -> `delete ir`, dereferencing freed pre-load heap pointers.

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
1. Launch `Oblivion64.exe --guard-heap 1` with a minimal `.esp` running a per-frame OBSE `foreach iter <- tempCont` + `iter.RemoveMeIR` loop (or a console `bat` file executing an OBSE `InventoryReference` mutation followed immediately by `load quicksave`).
2. Trigger QuickLoad (`F9`) or `load quicksave` in the same frame.
3. **Confirming Oracle:** `0xC0000005` AV on the first post-load frame inside `InventoryReference::Clean()` / `~InventoryReference()`.

## Proposed Fix & Ripple Surface
- Flush `if (InventoryReference::HasData()) InventoryReference::Clean();` (and clear/discard `s_deferredDelete` for `DoDeferredDelete()`) in `OBSEHooks::PreLoadGame` and `OBSEHooks::NewGame` (coordinating with open PR `#144` and `S-48`).

- **Audit Unit / Packet:** `AU-1D-2-2` / `PKT-w81d22-01` (`origin/main` @ `81c0ecd`, Wave 8 `Helium -> Neon -> Carbon`, Playbook `v1.5`)

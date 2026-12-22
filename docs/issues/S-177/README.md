# S-177: `ProcessLists::ReferDestructorNullOut` Misses `pPlayer` `pCurrentFurniture` and All Actors' `RefListChairBed` on Furniture Destruction

| Field | Value |
|---|---|
| **ID** | `S-177` |
| **Domain** | Game Issue (`viblivion`) / `AI / Ownership` |
| **Rule / Axes** | `PB-002` (`RAW_PTR_LIFETIME`, `TEARDOWN_ORDER`, `SAVELOAD_SYMMETRY`) |
| **Severity** | `CRITICAL` |
| **PR Relation** | `NONE` (sibling `ReferDestructorNullOut` gap to `S-108` and `S-126`) |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
`MiddleHighProcess` caches raw non-refcounted furniture pointers in `TESObjectREFR* pCurrentFurniture` (`MiddleHighProcess.h:650`) and `BSSimpleList<TESObjectREFR*> RefListChairBed` (`:605`). During `~TESObjectREFR`, `ProcessLists::ReferDestructorNullOut` (`ProcessLists.cpp:3492-3625`) scrubs `pCurrentFurniture` only across NPC process lists `0..4` (`:3616-3622`), skipping:
1. `pPlayer` (absent from lists `0..4`, and the `pPlayer` block at `:3494-3507` is gated on `apActor->IsActor()`—false for `TESFurniture`—and never touches `pCurrentFurniture`),
2. disabled/unlisted actors holding a `MiddleHighProcess`, and
3. `RefListChairBed` on every actor in the game.

## Chronological Witness (`T0..Tk`)
- **T0 (`HighProcess.cpp:2477` / `Character.cpp:897`):** A dynamic `0xFFxxxxxx` chair/bed is stored in an NPC's `RefListChairBed` or `pPlayer->pCurrentProcess->pCurrentFurniture`.
- **T1 (`ProcessLists.cpp:3494,3616`):** The `0xFFxxxxxx` furniture ref is disabled and purged via `pcb` / `UnLoadAllTempData` or integrated x64 OBSE `DeleteReference`; `ReferDestructorNullOut` fails to clear `pPlayer`'s `pCurrentFurniture` and NPCs' `RefListChairBed`.
- **T2 (`HighProcess.cpp:2478` / `MiddleHighProcess.cpp:1916,5905`):** Next Sit/Sleep tick (`HasFreeMarker()`), stand-up (`ProcessGetUp`), or `.ess` save (`pCurrentFurniture->GetFormID()`) reads freed memory (`0xC0000005` under `--guard-heap 1`).

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
1. Launch `Oblivion64.exe --guard-heap 1`, spawn dynamic chairs (`player.PlaceAtMe 00024F6A 1`) near a Sit/Sleep NPC to populate `RefListChairBed` (or sit as `pPlayer`), disable the `0xFFxxxxxx` chair, purge it via cell transition + `pcb` (or OBSE `DeleteReference`), and tick Sit/Sleep or run `save`.
2. Oracle: Deterministic `0xC0000005` AV at `HighProcess.cpp:2478` or `MiddleHighProcess.cpp:1916,5905`.

## Proposed Fix & Ripple Surface
- In `ProcessLists::ReferDestructorNullOut`, scrub `pCurrentFurniture` and `RefListChairBed.Remove(apActor)` on `pPlayer->GetCurrentAIProcess()` unconditionally (outside `if (apActor->IsActor())`) as well as across all process lists `0..4` (and clear `RefListChairBed` on process teardown/revert).

- **Audit Unit / Packet:** `AU-1C-5-2` / `PKT-w81c5mh-05` (`origin/main` @ `81c0ecd`, Wave 8 `Helium -> Neon -> Carbon`, Playbook `v1.5`)

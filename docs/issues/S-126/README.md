### Summary
`Actor::SaveGame` (`src/Oblivion/AI/Actor.cpp:3481-3511`) dereferences raw pointers `pMyKiller`, `pTemplateActorBase`, and `pDialogueItemTarget` via `->GetFormID()`, but two lifetime gaps leave them dangling:
1. `ProcessLists::ReferDestructorNullOut` (`ProcessLists.cpp:3509-3583`) walks only `HIGH..TempShouldMoveList` (missing disabled persistent actors removed from `ProcessLists`), explicitly skips `!pproc` before scrubbing `pMyKiller`, and never scrubs `pTemplateActorBase`.
2. `Actor::Revert` (`Actor.cpp:3530-3614`) never clears `pMyKiller`, `pDialogueItemTarget`, or `pTemplateActorBase`.

Distinct from `S-108` (`ExtraPackage`/`ExtraFollower`); `Actor::GetSaveSize` `UInt16` wrap is tracked under `S-1`/`S-59`/`S-85`.

### Classification
- **Domain:** Game Issue (Raw Pointer Lifetime / Save-Load Symmetry — `PB-001`, `RAW_PTR_LIFETIME`, `SAVELOAD_SYMMETRY`)
- **Severity:** HIGH

### Standalone Repro (`Oblivion64.exe --guard-heap 1`)
1. Near any persistent NPC `A`, spawn a dynamic `0xFF` actor `B` (`player.placeatme <ActorBaseID> 1`).
2. Have `B` kill `A` (in combat or `<RefA>.kill <RefB>`).
3. Run `<RefA>.disable`, `<RefB>.disable`, `coc TestingHall`, `pcb`.
4. Run `save uaf_test` -> `0xC0000005` UAF at `Actor.cpp:3484` (`this->pMyKiller->GetFormID()`).

### Fix & Ripple Scope
Zero `pMyKiller`, `pDialogueItemTarget`, and `pTemplateActorBase` in `Actor::Revert`, and ensure `Actor` / `TESObjectREFR` / `TESActorBase` destruction scrubs all three pointers even on disabled/processless persistent actors outside `ProcessLists`.

- **Audit Unit / Packet:** `AU-1C-2-1` / `PKT-w71c2a-06` (`origin/main` @ `81c0ecd`, Wave 7 `Helium -> Neon -> Carbon`, Playbook `v1.5`)
- **PR Relation:** `NONE`

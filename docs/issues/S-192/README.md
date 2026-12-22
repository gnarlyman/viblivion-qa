# S-192: Character::InitiateMountHorsePackage dereferences null GetCharController() and unguarded pCurrentProcess

| Field | Value |
|---|---|
| **ID** | `S-192` |
| **Domain** | Game Issue (`viblivion`) / `AI / Ownership` |
| **Rule / Axes** | `PB-012` (`RAW_PTR_LIFETIME`) |
| **Severity** | `MEDIUM` |
| **PR Relation** | `NONE` |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
`Character::InitiateMountHorsePackage` (`src/Oblivion/AI/Character.cpp:1977-2028`) exhibits two unguarded pointer dereferences:
1. Line `1988` explicitly guards `if (pCurrentProcess && pCurrentProcess->GetAnimAction() == ANIM_ACTION_BLOCK)`, but lines `2007` (`this->pCurrentProcess->GetProcessLevel()`), `2011` (`pCurrentProcess->GetFurnitureMarker()`), and `2027` (`pCurrentProcess->AddToProcedureIndexRunning(this, 1)`) unconditionally invoke virtual methods on `pCurrentProcess` (while `TESCreature::Activate` at `src/TESShared/TESCreature.cpp:1029-1038` checks `GetCurrentAIProcess()` on `pactionActor->GetRider()` but not on `pactor`).
2. When `this != pPlayer && GetSitSleepState() == SIT_SLEEP_WAITING_FOR_SIT_ANIM` and `apHorse->GetAnimAction() == ANIM_ACTION_WAIT_FOR_SPECIAL_IDLE`, line `2021` safely uses null-guarded `apHorse->GetCollisionFilter().GetGroup()`, whereas lines `2023-2024` fetch `bhkCharacterController* pcon = GetCharController();` and unconditionally call `pcon->SetCollisionGroup(igroup)` without `if (pcon)` (contrasting with `MobileObject.cpp:632, 1191, 1201, 1212` and sibling `S-128`). None of the callers (`HighProcess.cpp:8039`, `LowProcess.cpp:2322, 2340`, `TESCreature.cpp:1038`) guards `GetCharController() != nullptr`.

## Chronological Witness (`T0..Tk`)
- **T0 (`src/Oblivion/AI/HighProcess.cpp:8036-8039` / `src/Oblivion/AI/LowProcess.cpp:2330-2344` / `src/TESShared/TESCreature.cpp:1038`):** Caller dispatches `InitiateMountHorsePackage` on a non-player `Character` whose `bhkCharacterController` is detached/null (or whose `pCurrentProcess` is null on scripted/console `Activate`).
- **T1 (`src/Oblivion/AI/Character.cpp:2007`):** If `pCurrentProcess == nullptr`, virtual `GetProcessLevel()` faults immediately at `[0]`.
- **T2 (`src/Oblivion/AI/Character.cpp:2017-2023`):** If `pCurrentProcess != nullptr` with `SIT_SLEEP_WAITING_FOR_SIT_ANIM` and horse in `ANIM_ACTION_WAIT_FOR_SPECIAL_IDLE`, `GetCharController()` returns `nullptr`.
- **T3 (`src/Oblivion/AI/Character.cpp:2024`):** `pcon->SetCollisionGroup(igroup)` faults with `0xC0000005`.

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
- Launch `Oblivion64.exe --guard-heap 1` in a cell with a horse and NPC. Test (A) `<npcRef>.Disable` followed by `<horseRef>.Activate <npcRef> 1`, and (B) `<horseRef>.Activate <npcRef> 1` until `SIT_SLEEP_WAITING_FOR_SIT_ANIM` / `ANIM_ACTION_WAIT_FOR_SPECIAL_IDLE` is reached, then trigger `<npcRef>.Update3D` or `save` + `load` so `HighProcess.cpp:8039` re-enters `InitiateMountHorsePackage` while `GetCharController()` is null.
- **Confirming Oracle:** `0xC0000005` AV at `Character.cpp:2007` or `bhkCharacterController::SetCollisionGroup` (`Character.cpp:2024`).
- **Falsifying Oracle:** Disabled activator is filtered upstream and `GetCharController()` is non-null (or `SetCollisionGroup` guards null `this` in binary) across 10/10 runs.

## Proposed Fix & Ripple Surface
- Guard `if (!pCurrentProcess) return;` (or guard lines `2007-2013, 2027`) in `Character::InitiateMountHorsePackage`, and guard `if (pcon) pcon->SetCollisionGroup(igroup);` (and `if (pav)` before `bhkWorld::SetGroup`) at `Character.cpp:2022-2025`; audit `Character::InitiateDisMountHorsePackage` for matching `pCurrentProcess` / `GetCharController()` guards.

- **Audit Unit / Packet:** `AU-1C-6-1` / `PKT-w81c6a-03` (`origin/main` @ `81c0ecd`, Wave 8 `Helium -> Neon -> Carbon`, Playbook `v1.5`)

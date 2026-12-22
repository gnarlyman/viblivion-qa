# S-155: CombatController::pTakeCoverTarget raw Actor* never scrubbed on pursuer destruction, causing SaveGame UAF

| Field | Value |
|---|---|
| **ID** | `S-155` |
| **Domain** | Game Issue (`viblivion`) / `AI / Ownership` |
| **Rule / Axes** | `PB-001` (`RAW_PTR_LIFETIME`, `SAVELOAD_SYMMETRY`, `TEARDOWN_ORDER`) |
| **Severity** | `CRITICAL` |
| **PR Relation** | `NONE` |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
`CombatController::StartTakeCover` (`src/Oblivion/AI/CombatController.cpp:3755`) stores raw `Actor* apPursuer` in `CombatController::pTakeCoverTarget` (`CombatController.h:908`). Neither `ProcessLists::ReferDestructorNullOut` (`ProcessLists.cpp:3590-3598`) nor `CombatController::RemoveTarget` (`CombatController.cpp:2970-2997`) ever clears `pTakeCoverTarget`. When a dynamic `0xFFxxxxxx` pursuer `S` (e.g. a summoned creature) is destroyed while a second target `T` (e.g. the player) keeps the `CombatController` and `FleePackage` alive during `TAKE_COVER`, `pTakeCoverTarget` dangles and `CombatController::SaveGame` (`:990`) reads `pTakeCoverTarget->GetFormID()` from freed memory (`0xC0000005` under `--guard-heap 1` or corrupt FormID bytes in `.ess`).

## Chronological Witness (`T0..Tk`)
- `T0` (`CombatController.cpp:3750-3759`): Combatant `A` (fighting player `T` + summon `S`) runs `StartTakeCover(S, ...)`, setting `pTakeCoverTarget = S`.
- `T1` (`ProcessLists.cpp:3595-3596`): Summon `S` expires/dispels; `ReferDestructorNullOut(S)` calls `RemoveTarget(S)` and `CheckRemoveAlly(S)`.
- `T2` (`CombatController.cpp:2970-2997`): `RemoveTarget` keeps `T` in combat without zeroing `pTakeCoverTarget`; `S` is freed.
- `T3` (`CombatController.cpp:990`): `SaveGame` dereferences `pTakeCoverTarget->GetFormID()` on freed `S` (`0xC0000005`).

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
- Under `Oblivion64.exe --guard-heap 1`, put an NPC into `TAKE_COVER` from a summoned ranged creature while also fighting the player, replace/dispel the summon before `ManeuverTimer` expires, and run `save cover_target_uaf`.
- **Confirming Oracle:** `0xC0000005` AV at `CombatController::SaveGame` (`CombatController.cpp:990`).

## Proposed Fix & Ripple Surface
- Clear `if (pTakeCoverTarget == apActor) pTakeCoverTarget = 0;` inside `CombatController::RemoveTarget` and ensure `ProcessLists::ReferDestructorNullOut` scrubs `CombatController` actor pointers even when `!IsInCombat(true)` or process state transitions.

- **Audit Unit / Packet:** `AU-1C-4-2` / `PKT-w81c4cc-04` (`origin/main` @ `81c0ecd`, Wave 8 `Helium -> Neon -> Carbon`, Playbook `v1.5`)

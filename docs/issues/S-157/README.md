# S-157: Null `CombatTarget*` Dereference in `CombatController::RecalculateTargetPriority` After `AddTarget` Early Return

| Field | Value |
|---|---|
| **ID** | `S-157` |
| **Domain** | Game Issue (`viblivion`) / `AI / Ownership` |
| **Rule / Axes** | `PB-012` (`RAW_PTR_LIFETIME`) |
| **Severity** | `HIGH` |
| **PR Relation** | `NONE` |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
`CombatController::RecalculateTargetPriority` (`src/Oblivion/AI/CombatController.cpp:5059-5152`) looks up `apActor` in `pTargetList`, leaving `ptarg == nullptr` if absent. While the same-process-level branch guards `if (ptarg && !ptarg->bHighPriority)` (`:5079`), the differing-process-level `else` branch (`:5143`) and null-`pTargetProcess` `else` branch (`:5148`) unconditionally dereference `ptarg->SetPriority(...)`. `Actor::StartCombat` (`src/Oblivion/AI/Actor.cpp:5359-5360`) calls `AddTarget(apTarget, ...)` and then unconditionally calls `RecalculateTargetPriority(apTarget)` even when `AddTarget` (`CombatController.cpp:7604-7613`) returns early (e.g., attacker `Speed == 0` with target beyond melee reach, or target commanded by attacker).

## Chronological Witness (`T0..Tk`)
- **T0** (`src/Oblivion/AI/Actor.cpp:5352-5359`): Actor `A` (already in combat with `player`, `Speed == 0`) runs `StartCombat(B)` against distant `LOW`/`MIDDLE_HIGH`-process actor `B` (or disabled `B`).
- **T1** (`src/Oblivion/AI/CombatController.cpp:7607-7613`): `AddTarget(B, ...)` returns early without adding `B` to `pTargetList`.
- **T2** (`src/Oblivion/AI/Actor.cpp:5360` -> `CombatController.cpp:5061-5069,5143,5148`): `RecalculateTargetPriority(B)` finds `ptarg == nullptr` and faults at `ptarg->SetPriority(...)` (`0xC0000005`).

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
1. From any save with nearby NPC `A` (`HIGH` process) and distant unloaded-cell NPC `B` (`LOW` process), run in console: `prid <A>`, `startcombat player`, `setav speed 0`, `startcombat <B>`.
2. Confirm `0xC0000005` AV at `CombatController::RecalculateTargetPriority` (`:5143` or `:5148`).

## Proposed Fix & Ripple Surface
- Guard `if (!ptarg) return;` immediately after the `pTargetList` lookup loop in `CombatController::RecalculateTargetPriority` (`CombatController.cpp:5070`) — or guard `if (ptarg)` at `:5143` and `:5148` — and verify `Actor::StartCombat` (`Actor.cpp:5359-5360`).

- **Audit Unit / Packet:** `AU-1C-4-1` / `PKT-w81c4cc-06` (`origin/main` @ `81c0ecd`, Wave 8 `Helium -> Neon -> Carbon`, Playbook `v1.5`)

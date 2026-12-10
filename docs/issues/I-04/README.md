# ~~I-04 (`P2`): Post-PR `#18` Summon AI / `QUST 0x000224EB` & Spell Visual Deltas (**NON-ISSUE IN `viblivion` -> RECLASSIFIED TO HARNESS / QA `H-10`**)~~

| Field | Value |
|---|---|
| **ID** | `I-04` |
| **Domain** | ~~Needs Triage~~ -> **Harness / QA** |
| **Category / Title** | Scenario Design (AoE Crossfire & Cramped Combat) |
| **Status** | **RECLASSIFIED -> `H-10` (RESOLVED)** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

`prid 00185fe1` + `disable` in `s_wave4` + `tcai` in `s_spells` -> `Quest 274/274 (100%)` in `V#415` (`99.96%` state) & `V#416` (`99.99%` state)

## Evidence & References

[Triage `bef02d22`](conversation://bef02d22-1c95-4a70-9e8d-5056b31f7f65) -> `H-10`

## Detailed Notes (Section C — Triage Results (`I-01`..`I-05`: All `0` Engine Bugs — Crossed Out as `viblivion` Non-Issues))

### ~~I-04 (`P2`): Post-PR `#18` Summon AI / `QUST 0x000224EB` & Spell Visual Deltas~~ (**NON-ISSUE IN `viblivion` -> RECLASSIFIED TO HARNESS / QA `H-10`**)
- **Domain & PR Overlap:** **Harness / QA Issue** — *Scenario Design (Civilian NPC in AoE Crossfire & Uncontrolled Melee Staggers)*. Persists on `build_id = 11` (`V#314`, `V#315`); NOT caused by PRs `#18..#25` or fixed by `#9`.
- **Root Cause (`file:line`):** In `s_wave4_bound_summon_fog_saveload` (`V#288`, `V#314`), exterior AoE casts near `WeyeExterior` `PGRD 0x0018BC1D` kill patrolling `AelwinMerowaldRef` (`0x00185FE1`), triggering vanilla `Character::MurderAlarm` ([Character.cpp:1103-1204](https://github.com/new-coke/viblivion/blob/main/src/Oblivion/AI/Character.cpp#L1103-L1204)) -> `QUST Dark01Knife` (`0x000224EB`), `LucienLachanceMurderRef` (`0x000177D2`), and all `9` ESS flag diffs; brighter `f06296` is just summoned `Skeleton` standing at the doorway. In `s_spells_ranged_summon` (`V#280`, `V#315`), active `MudCrab` + `SpiderDaedra` inside cramped `Weye` interior already diverge at `f01731` **before any cast**, causing `122f` staggers and melee shoving (`pc_pos Δ=323u`/`275u`) that interrupt overlapping spell casts.
- **Visual Evidence:** [i04_s_wave4_aelwin_firestorm.png](<local_artifact>), [i04_s_spells_ranged_summon.png](<local_artifact>).

# S-189: ProcessLists::SendActorsYellAlarm Check-After-Dereference Null Crash on Unresolved Crime::pcriminal

| Field | Value |
|---|---|
| **ID** | `S-189` |
| **Domain** | Game Issue (`viblivion`) / `AI / Ownership` |
| **Rule / Axes** | `PB-012` (`RAW_PTR_LIFETIME`, `SAVELOAD_SYMMETRY`) |
| **Severity** | `HIGH` |
| **PR Relation** | `NONE` |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
`ProcessLists::SendActorsYellAlarm` (`src/Oblivion/AI/ProcessLists.cpp:3145-3150`) guards its loop with `if (apCriminal)` at line 3150, but unconditionally dereferences `apCriminal->GetParentCell()` and `apCriminal->GetWorldSpace()` four lines earlier at lines 3146-3147. When a save contains an active `Crime` committed by a mod-added NPC whose `.esp` is subsequently removed, `Crime::InitLoadGame` (`src/Oblivion/AI/AlarmPackage.cpp:423-425`) resolves `pcriminal` to `nullptr` while leaving the `Crime` attached to the witness's `AlarmPackage::pCrimeList`. On the first post-load AI tick, `HighProcess` (`src/Oblivion/AI/HighProcess.cpp:4031-4032` -> `HighProcess::CallforHelp` at `:3937`) invokes `SendActorsYellAlarm`, crashing immediately (`0xC0000005`), bricking the save.

## Chronological Witness (`T0..Tk`)
- **T0 (Save):** Mod NPC `M` commits a crime witnessed by non-guard NPC `W` (`bguardrespond == false`), queuing a `Crime` (`pcriminal = M`) on `W`'s `AlarmPackage`; player saves.
- **T1 (`AlarmPackage.cpp:423-425`):** Player removes `M`'s `.esp` and loads the save; `Crime::InitLoadGame` sets `pcrime->pcriminal = nullptr`.
- **T2 (`HighProcess.cpp:4031-4032` -> `:3937`):** `W`'s `AlarmPackage` tick sees `!pcrime->GetGuardResponding()` and calls `CallforHelp` -> `g_processManager.SendActorsYellAlarm(pcrime, &DoorRefListCrime)`.
- **T3 (`ProcessLists.cpp:3145-3150`):** `SendActorsYellAlarm` calls `apCriminal->GetParentCell()` on `nullptr` four lines ahead of `if (apCriminal)` (`0xC0000005`).

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
- **Flags / Fixture:** `--guard-heap 1` + minimal `TempCriminal.esp` placing a mod NPC (`01000ED5`) and a civilian witness (no guards nearby) in an isolated cell.
- **Steps:** In `Oblivion64.exe`, `coc` to the cell, run `prid 01000ED5` and `StartCombat <WitnessRefID>` to trigger `W`'s `AlarmPackage`, run `save TempCrimeAlarm` and `qqq`, disable `TempCriminal.esp`, and reload `TempCrimeAlarm`.
- **Oracle:** Deterministic `0xC0000005` at `ProcessLists::SendActorsYellAlarm` (`ProcessLists.cpp:3146-3147`) on load; falsified if 300+ post-load AI frames execute cleanly.

## Proposed Fix & Ripple Surface
- Move `apCriminal->GetParentCell()` and `apCriminal->GetWorldSpace()` inside `if (apCriminal)` at `ProcessLists.cpp:3150`.
- Repair the identical inverted null check in horizontal sibling `ProcessLists::SendResistArresttoGuards` (`ProcessLists.cpp:1974-1977`), null-check `pTel->GetLinkedDoor()` at `ProcessLists.cpp:2022` and `3186`, and audit `Character.cpp:1821` / `HighProcess.cpp:3937,4032`.

- **Audit Unit / Packet:** `AU-1C-5-3` / `PKT-w81c5pl-11` (`origin/main` @ `81c0ecd`, Wave 8 `Helium -> Neon -> Carbon`, Playbook `v1.5`)

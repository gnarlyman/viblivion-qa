# S-158: Null `wornShield`, `target`, and `target->GetCurrentAIProcess()` Dereferences in `HighProcess::ProcessVampireFeed`

| Field | Value |
|---|---|
| **ID** | `S-158` |
| **Domain** | Game Issue (`viblivion`) / `AI / Ownership` |
| **Rule / Axes** | `PB-012` (`RAW_PTR_LIFETIME`) |
| **Severity** | `HIGH` |
| **PR Relation** | `NONE` |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
In `HighProcess::ProcessVampireFeed` (`src/Oblivion/AI/HighProcess.cpp:3464-3557`), arriving within `40.0f` of the victim's bed (`:3474`) strips `EXTRA_WORN` from the vampire's shield via `shield->SetWorn(0, 0, 0)` (`:3505`) while leaving `MiddleHighProcess::pShield` cached non-null, then exits via `if (SitOrSleep(apActor)) return;` (`:3536`). When `GetSitSleepState()` subsequently reaches `SIT_SLEEP_IS_SITTING` / `SIT_SLEEP_IS_SLEEPING` (`:3515`), `changes->GetWornItem(BO_SHIELD, false)` (`:3499`) returns `nullptr`, yet lines `3522-3525` (and `3542-3545`) omit `if (wornShield && wornShield->GetExtraDataList())` (unlike `if (wornTorch && ...)` at `:3531, :3551`) and fault on `wornShield->GetExtraDataList()->m_item` whenever `pShield->GetExtraDataList()` remains non-null. Lines `3478`, `3488`, `3519`, `3521`, `3539`, and `3541` also dereference `pTarget`, `pCurrentFurniture`, `target`, and `target->GetCurrentAIProcess()` without null guards, and leak heap-allocated `wornShield`/`wornTorch` (`InventoryChanges.cpp:4540`).

## Chronological Witness (`T0..Tk`)
- **T0** (`HighProcess.cpp:3503-3507,3536`): Arrival tick clears `EXTRA_WORN` on `pShield` and enters `SitOrSleep(apActor)`.
- **T1** (`HighProcess.cpp:3499,3515`): Completion tick sets `wornShield = 0` (`GetWornItem(BO_SHIELD, false)`).
- **T2** (`HighProcess.cpp:3522-3525`): `wornShield->GetExtraDataList()->m_item` dereferences `nullptr` (`0xC0000005`); disabling/deleting the victim mid-feed likewise faults at `:3519`/`:3478`.

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
1. Run `Oblivion64.exe --guard-heap 1` with a vampire NPC wearing a damaged/enchanted shield executing `PTYPE_VAMPIRE_FEED` on a sleeping NPC -> confirm `0xC0000005` at `HighProcess.cpp:3525`.
2. Repeat without shield and run `<victim>.disable` mid-feed -> confirm `0xC0000005` at `HighProcess.cpp:3519`.

## Proposed Fix & Ripple Surface
- Guard `if (wornShield && wornShield->GetExtraDataList())` at `HighProcess.cpp:3524,3544` and `delete wornShield; delete wornTorch;` before every exit after `:3500`.
- Null-guard `pTarget` (`:3478`), `pCurrentFurniture` (`:3488`), `target`, and `target->GetCurrentAIProcess()` (`:3519-3521, :3539-3541`), and verify `LowProcess::ProcessVampireFeed` (`LowProcess.cpp:3942`).

- **Audit Unit / Packet:** `AU-1C-4-3` / `PKT-w81c4hpa-01` (`origin/main` @ `81c0ecd`, Wave 8 `Helium -> Neon -> Carbon`, Playbook `v1.5`)

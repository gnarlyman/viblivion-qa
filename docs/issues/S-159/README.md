# S-159: Un-scrubbed `HighProcess` Raw Pointers (`pGreetActor`, `plastDetected`, `pTeleportFadeRef`) Cause `SaveGame` & `FadeUpdate` UAF

| Field | Value |
|---|---|
| **ID** | `S-159` |
| **Domain** | Game Issue (`viblivion`) / `AI / Ownership` |
| **Rule / Axes** | `PB-001`, `PB-003` (`RAW_PTR_LIFETIME`, `SAVELOAD_SYMMETRY`) |
| **Severity** | `CRITICAL` |
| **PR Relation** | `NONE` |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
`HighProcess` stores non-owning raw `TESObjectREFR*` members `pGreetActor` (`src/Oblivion/AI/HighProcess.h:806`), `plastDetected` (`:765`), and `pTeleportFadeRef` (`:876`) and dereferences them in `HighProcess::SaveGame` (`HighProcess.cpp:4510-4520`, calling `((TESForm*)ptr)->GetFormID()`) and `HighProcess::FadeUpdate` (`:11365-11368`, calling virtual `ptempref->Activate(...)`). Neither `ProcessLists::ReferDestructorNullOut` (`src/Oblivion/AI/ProcessLists.cpp:3495-3630`) nor `HighProcess::Revert` (`HighProcess.cpp:2024-2096`) ever scrubs these three pointers. Notably, when any dynamic `0xFFxxxxxx` NPC greets `pPlayer` (`HighProcess.cpp:4369`), `pPlayer`'s permanent `HighProcess` caches `pGreetActor = apActor`; if that NPC dies/interrupts mid-greet and is purged by `pcb` / cell eviction, the next `save` deterministically faults on freed memory (`0xC0000005` under `--guard-heap 1` or `.ess` FormID corruption). `HighProcess::Revert` also omits clearing `pDialogTarget`, `pDetectedActorList`, and `TempDetectList` (and leaks `pgreettopic`, `pLipSynicAnim`, and `pLeveledSpellList`), while `HighProcess::InitLoadGame` (`:2004-2009`) leaves `HeadTrackingTargetFlags[i] == true` when `HeadTrackingTargets[i]` resolves to `nullptr`.

## Chronological Witness (`T0..Tk`)
- **T0** (`HighProcess.cpp:4368-4369`): Dynamic `0xFFxxxxxx` NPC greets `pPlayer`, setting `pPlayer->GetCurrentAIProcess()->pGreetActor`.
- **T1** (`ProcessLists.cpp:3495-3630`): NPC is killed/disabled mid-greet and destroyed by `coc` + `pcb`; `ReferDestructorNullOut` omits `pGreetActor` (and skips `pPlayer`).
- **T2** (`HighProcess.cpp:4510-4511`): `save` calls `((TESForm*)this->pGreetActor)->GetFormID()` on freed memory (`0xC0000005`).

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
1. Launch `Oblivion64.exe --guard-heap 1`, load any save, spawn a talking NPC (`player.placeatme 00023F2A 1`), wait for greeting start.
2. Mid-greeting, `kill` + `disable` the spawned ref, run `coc TestingHall`, `pcb`, and `save uaf_highprocess_greet` -> confirm `0xC0000005` at `HighProcess.cpp:4511`.

## Proposed Fix & Ripple Surface
- Scrub `pGreetActor`, `plastDetected`, `pTeleportFadeRef`, `TempDetectList`, and `pArraylastFourObjects` in `ProcessLists::ReferDestructorNullOut` across all `HighProcess` actors **including `pPlayer`**.
- Clear `pGreetActor`, `plastDetected`, `pTeleportFadeRef`, `pDialogTarget`, `pDetectedActorList`, and `TempDetectList` (and `delete` `pgreettopic`, `pLipSynicAnim`, `pLeveledSpellList`) in `HighProcess::Revert`, and clear `HeadTrackingTargetFlags[i] = false` when `HeadTrackingTargets[i] == nullptr` in `HighProcess::InitLoadGame`.

- **Audit Unit / Packet:** `AU-1C-4-4` / `PKT-w81c4hpa-02` (`origin/main` @ `81c0ecd`, Wave 8 `Helium -> Neon -> Carbon`, Playbook `v1.5`)
- **Cross-Reference:** Consolidated with `PKT-w81c4hpb-03` (`HighProcess::pTeleportFadeRef` raw door pointer UAF in `FadeUpdate:11368` and `SaveGame:4519`).

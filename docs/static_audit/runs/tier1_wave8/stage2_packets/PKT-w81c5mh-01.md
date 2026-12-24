## EVIDENCE_PACKET: PKT-w81c5mh-01

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81c5mh-01`
- **Merged Stage-1 Leads:** `["w8_1c5_mh-L02"]`
- **Playbook Rule & Axes:** `PB-001` (`RAW_PTR_LIFETIME`, `TEARDOWN_ORDER`)
- **Primary Location & Symbol:** `src/Oblivion/AI/MiddleHighProcess.cpp:2388-2401`, `6200-6215` (`MiddleHighProcess::ProcessEscort`, `MiddleHighProcess::ProcessEscortOneHour`)
- **Impact Class:** `UAF_CRASH` (plus double-free & `pCurrentPackage` leak)
- **`pr_relation`:** `NONE` *(Untouched by open PRs `#115`, `fork#16`, or any `G-*`/`S-*` issue.)*

### Block 2: Defect Claim & Violated Engine Invariant
`MiddleHighProcess::GetPackageThatIsRunning()` returns `pRunOncePackage` whenever `pRunOncePackage != nullptr`, otherwise `pCurrentPackage`. In `MiddleHighProcess::ProcessEscort`, `MiddleHighProcess::ProcessEscortOneHour` (and horizontal sibling `HighProcess.cpp:6628-6636`), escort completion calls `delete pact->GetCurrentAIProcess()->GetPackageThatIsRunning()` and then zeroes `pact->GetCurrentAIProcess()->pCurrentPackage = 0` without clearing `pRunOncePackage`. Whenever the escorted actor is executing a created `pRunOncePackage` at escort arrival, `pRunOncePackage` is freed while remaining non-null, causing a deterministic UAF / double-free on the next AI tick, `SaveGame`, `SetRunOncePackage(0)`, `Revert`, or `~MiddleHighProcess` (and also leaking `pCurrentPackage` if created).

### Block 3: Verbatim Primary & Multi-Hop Code Slices

`src/Oblivion/AI/MiddleHighProcess.h:608`
```cpp
    TESPackage* pRunOncePackage;                  // C0. Name src: OR PDB
```

`src/Oblivion/AI/MiddleHighProcess.cpp:567-572`
```cpp
TESPackage* MiddleHighProcess::GetPackageThatIsRunning()
{
    if (pRunOncePackage)
        return this->pRunOncePackage;
    return pCurrentPackage;
}
```

`src/Oblivion/AI/MiddleHighProcess.cpp:2385-2402`
```cpp
            else if (diff.Length() <= fwaitdistance)
            {
                AddToProcedureIndexRunning(apActor, 1);
                Actor* pact = (Actor*)pTarget;
                if (pact->GetCurrentAIProcess()->GetPackageThatIsRunning())
                {
                    pact->GetCurrentAIProcess()->AddToProcedureIndexRunning(apActor, 1);
                    if (pact->GetCurrentAIProcess()->GetPackageThatIsRunning()->GetIsCreated())
                    {
                        delete pact->GetCurrentAIProcess()->GetPackageThatIsRunning();
                        pact->GetCurrentAIProcess()->pCurrentPackage = 0;
                        pact->RemoveChange(CHANGE_ACTOR_NONSAVED_PACKAGE | CHANGE_ACTOR_INTERRUPT_PACKAGE);
                        if (pact->IsMoving())
                            pact->EndMovement();
                        CheckforNewPackage(apActor, false);
                        return;
                    }
                }
            }
```

`src/Oblivion/AI/MiddleHighProcess.cpp:6195-6219`
```cpp
            if (!(!(distance.Length() <= fwaitdistance)))
            {
                double dActor = kActorToPath.Length();
                if (dActor <= kTargetToPath.Length())
                {
                    AddToProcedureIndexRunning(apActor, 1);
                    Actor* ptargetAsActor = (Actor*)pTarget;
                    if (ptargetAsActor->GetCurrentAIProcess()->GetPackageThatIsRunning())
                    {
                        ptargetAsActor->GetCurrentAIProcess()->AddToProcedureIndexRunning(apActor, 1);
                        if (!(!ptargetAsActor->GetCurrentAIProcess()->GetPackageThatIsRunning()->GetIsCreated()))
                        {
                            if (TESPackage* pfollow = ptargetAsActor->GetCurrentAIProcess()->GetPackageThatIsRunning())
                                delete pfollow;
                            ptargetAsActor->GetCurrentAIProcess()->pCurrentPackage = 0;
                            ptargetAsActor->RemoveChange(CHANGE_ACTOR_NONSAVED_PACKAGE | CHANGE_ACTOR_INTERRUPT_PACKAGE);
                            if (ptargetAsActor->IsMoving())
                                ptargetAsActor->EndMovement();
                            SetCurrentActionComplete(1);
                            CheckforNewPackage(apActor, false);
                            return false;
                        }
                    }
                }
            }
```

`src/Oblivion/AI/MiddleHighProcess.cpp:5401-5408` (double-free sink in destructor; also `Update:5171`, `SaveGame:1891`, `SetRunOncePackage:1108`)
```cpp
    if (this->pRunOncePackage)
    {
        if (pSaveLoadGame->GetLoading())
            pSaveLoadGame->DeleteForm(this->pRunOncePackage);
        else if (this->pRunOncePackage)
            delete this->pRunOncePackage;
    }
```

`src/Oblivion/AI/HighProcess.cpp:6627-6638` (horizontal sibling)
```cpp
        AddToProcedureIndexRunning(apActor, 1);
        Actor* pTargetActor = (Actor*)pTarget;
        if (pTargetActor->GetCurrentAIProcess()->GetPackageThatIsRunning())
        {
            pTargetActor->GetCurrentAIProcess()->AddToProcedureIndexRunning(apActor, 1);
            if (pTargetActor->GetCurrentAIProcess()->GetPackageThatIsRunning()->GetIsCreated())
            {
                delete pTargetActor->GetCurrentAIProcess()->GetPackageThatIsRunning();
                pTargetActor->GetCurrentAIProcess()->pCurrentPackage = 0;
                pTargetActor->RemoveChange(CHANGE_ACTOR_NONSAVED_PACKAGE | CHANGE_ACTOR_INTERRUPT_PACKAGE);
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Getter | `MiddleHighProcess::GetPackageThatIsRunning` (`MiddleHighProcess.cpp:567-572`) | `NO` | Returns `pRunOncePackage` whenever non-null, shadowing `pCurrentPackage`. |
| Faulty Delete | `MiddleHighProcess::ProcessEscort` (`MiddleHighProcess.cpp:2392-2395`) | `NO` | Deletes `GetPackageThatIsRunning()`, clears only `pCurrentPackage = 0`; also omits `GetCurrentAIProcess()` null check. |
| Faulty Delete | `MiddleHighProcess::ProcessEscortOneHour` (`MiddleHighProcess.cpp:6205-6209`) | `NO` | Same: deletes `GetPackageThatIsRunning()`, clears only `pCurrentPackage = 0`. |
| Creation Site | `Actor::PutCreatedPackage` -> `SetRunOncePackage` (`Actor.cpp:1619`) | `NO` | Assigns created `TESPackage*` (`GetIsCreated() == true`) to `pRunOncePackage` (e.g., `InitiateGetUpPackage`, `InitiateMountHorsePackage`, `InitiateCastTargetSpellPackage`). |
| Deref / Double-Free | `MiddleHighProcess::Update:5171`, `SaveGame:1891`, `SetRunOncePackage:1108`, `~MiddleHighProcess:5405` | `NO` | Dereferences or `delete`s dangling `pRunOncePackage`. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** Escort NPC `E` runs an Escort-Actor package targeting NPC `T` (`LowProcess::CreateFollowforEscort`, `LowProcess.cpp:1819-1855`, puts a created `PTYPE_FOLLOW` package into `T->pCurrentPackage`).
- **T1:** While approaching the destination (in `HighProcess` or `MiddleHighProcess`), `T` triggers any created run-once package (e.g. `InitiateGetUpPackage()`, `InitiateMountHorsePackage()`, `InitiateDismountHorsePackage()`, or a script/AI `PutCreatedPackage(pack, true, ...)` setting `T->pRunOncePackage` with `GetIsCreated() == true`).
- **T2:** `E` reaches the escort destination with `diff.Length() <= fwaitdistance` in `MiddleHighProcess::ProcessEscort` (`:2385-2395`), `ProcessEscortOneHour` (`:6195-6209`), or `HighProcess` (`:6628-6636`).
- **T3:** `T->GetCurrentAIProcess()->GetPackageThatIsRunning()` returns `T->pRunOncePackage`. Line `:2394` / `:6208` / `:6634` executes `delete T->pRunOncePackage`, then line `:2395` / `:6209` / `:6635` writes `T->pCurrentPackage = 0` (leaving `T->pRunOncePackage` dangling and leaking `T->pCurrentPackage`).
- **T4:** On the next frame tick (`Update:5171` -> `pPack->ePROCEDURE_TYPE`), or `save` (`SaveGame:1891`), or `SetRunOncePackage(0)` (`:1108`), `Oblivion64.exe` dereferences or double-frees `T->pRunOncePackage` -> deterministic `0xC0000005` under `--guard-heap 1`.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `HighProcess.cpp:6628-6636` (same bug confirmed verbatim above; check `HighProcess.cpp:7745+` escort-one-hour too). `LowProcess` has no `pRunOncePackage` (`GetPackageThatIsRunning()` returns `pCurrentPackage`), so only `MiddleHighProcess`+ targets are vulnerable.
- **Sink Call-Site Siblings:** Escort completion also skips `pact->EndInterruptPackage()`, failing to restore `ExtraPackage` saved by `CreateFollowforEscort` (`LowProcess.cpp:1849-1853`).

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- Most escort targets only have `pCurrentPackage` (from `CreateFollowforEscort`) and `pRunOncePackage == nullptr`. Stage-3 should verify how easily an escorted actor acquires a created `pRunOncePackage` (e.g., sitting/getting up, mounting/dismounting a horse, casting a package spell, or fleeing) right before escort arrival; when `pRunOncePackage` is present, the UAF is 100% deterministic.

---

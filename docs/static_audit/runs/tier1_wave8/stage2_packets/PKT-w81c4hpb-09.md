## EVIDENCE_PACKET: PKT-w81c4hpb-09

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81c4hpb-09`
- **Merged Stage-1 Leads:** `["w8_1c4_hpb-L12"]`
- **Playbook Rule & Axes:** `PB-012` (`RAW_PTR_LIFETIME`)
- **Primary Location & Symbol:** `src/Oblivion/AI/HighProcess.cpp:5935-5936` (`HighProcess::ProcessFollow`), `HighProcess.cpp:6069` (`HighProcess::Update(MobileObject*, float)`), `HighProcess.cpp:6640-6641` (`HighProcess::ProcessEscort`)
- **Impact Class:** `NULL_DEREF_CRASH`
- **`pr_relation`:** `NONE` *(Untouched by open PRs or tracked `G-*`/`S-*` issues.)*

### Block 2: Defect Claim & Violated Engine Invariant
All three mounted-actor dismount checks (`HighProcess.cpp:5936`, `6069`, `6641`) call `!this->pCurrentPackage->GetHorseFlag()` immediately after `CheckforNewPackage(apActor, ...)` without checking `this->pCurrentPackage != nullptr`. In `ProcessFollow:5932-5936`, `pCurrentPackage` is explicitly zeroed before `CheckforNewPackage(apActor, false)` (ignoring its return value); in `ProcessEscort:6640-6641`, `CheckforNewPackage`'s return value is also ignored; and in `Update:6069`, `LowProcess::CheckforNewPackage` (`LowProcess.cpp:2690-2707`) returns `true` even when `SetCurrentPackage(apActor)` transitions a non-null finished `ppack` to `this->pCurrentPackage = 0`! Whenever a mounted actor (`apActor->GetHorse() != nullptr`) finishes a package with no next valid package, all three sites crash with `0xC0000005` dereferencing `nullptr` `pCurrentPackage`.

### Block 3: Verbatim Primary & Multi-Hop Code Slices
```cpp
// src/Oblivion/AI/HighProcess.cpp:5927-5945 (ProcessFollow)
        if (pPack->GetIsCreated())
        {
            if (pRunOncePackage)
                this->pRunOncePackage = 0;
            else
                this->pCurrentPackage = 0;
            delete pPack;
            apActor->RemoveChange(CHANGE_ACTOR_NONSAVED_PACKAGE | CHANGE_ACTOR_INTERRUPT_PACKAGE);
            CheckforNewPackage(apActor, false);
            if (apActor->GetHorse() && !this->pCurrentPackage->GetHorseFlag())
            {
                if (!apActor->GetHorse()->IsMountPointClear())
                {
                    apActor->GetHorse()->InitiateClearMountPositionPackage();
                    fTalkTimer = 0.0f;
                }
                apActor->InitiateDisMountHorsePackage();
            }
            return;
        }
```
```cpp
// src/Oblivion/AI/HighProcess.cpp:6069-6078 (Update)
    if (CheckforNewPackage(apActor, ended) && apActor->GetHorse() && !this->pCurrentPackage->GetHorseFlag())
    {
        if (!apActor->GetHorse()->IsMountPointClear())
        {
            apActor->GetHorse()->InitiateClearMountPositionPackage();
            fTalkTimer = 0.0f;
        }
        apActor->InitiateDisMountHorsePackage();
        return;
    }
```
```cpp
// src/Oblivion/AI/HighProcess.cpp:6640-6650 (ProcessEscort)
                CheckforNewPackage(apActor, false);
                if (apActor->GetHorse() && !this->pCurrentPackage->GetHorseFlag())
                {
                    if (!apActor->GetHorse()->IsMountPointClear())
                    {
                        apActor->GetHorse()->InitiateClearMountPositionPackage();
                        fTalkTimer = 0.0f;
                    }
                    apActor->InitiateDisMountHorsePackage();
                }
                return;
```
```cpp
// src/Oblivion/AI/LowProcess.cpp:2690-2707, 3765-3774
        SetCurrentPackage(apActor);
        if (!ppack || ppack == this->pCurrentPackage)
        {
            bflag = false;
            return bflag;
        }
        if (ppack->GetPCContinue() && pPlayer->GetParentCell() == apActor->GetParentCell())
        {
            if (this->iCurrentProcedureIndex)
                SetContinuingPackage(1);
            this->pCurrentPackage = ppack;
            return false;
        }
        this->fPackageStartTime = fHour;
        this->iCurrentProcedureIndex = 0;
        if (!bflag)
            return bflag;
    }
// ...
void LowProcess::SetCurrentPackage(Actor* apActor)
{
    UInt32 uiFormID;
    TESPackage* pnewPackage = apActor->GetPackage();
    if (pCurrentPackage && pnewPackage != pCurrentPackage && (!pnewPackage || !(uiFormID = pnewPackage->GetFormID(), pDataHandler->IsFormIDCreated(uiFormID))))
        apActor->RemoveChange(CHANGE_ACTOR_NONSAVED_PACKAGE | CHANGE_ACTOR_INTERRUPT_PACKAGE);
    this->pCurrentPackage = pnewPackage;
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Package Selector | `LowProcess::SetCurrentPackage` (`LowProcess.cpp:3765-3771`) | Can set `0` | Assigns `this->pCurrentPackage = apActor->GetPackage()`, which is `nullptr` when no package in the actor's list passes schedule/conditions. |
| Package Eval | `LowProcess::CheckforNewPackage` (`LowProcess.cpp:2617-2630`, `2690-2707`) | Returns `true` with `pCurrentPackage == 0` | When transitioning from non-null `ppack` to `pCurrentPackage == nullptr`, `2691` (`!ppack || ppack == pCurrentPackage`) is false and `CheckforNewPackage` returns `true` (`bflag == true`) with `this->pCurrentPackage == nullptr`. |
| Crash Site 1 | `HighProcess::ProcessFollow` (`HighProcess.cpp:5935-5936`) | `NO` | Ignores `CheckforNewPackage` return value and dereferences `this->pCurrentPackage->GetHorseFlag()`. |
| Crash Site 2 | `HighProcess::Update` (`HighProcess.cpp:6069`) | `NO` | `CheckforNewPackage` can return `true` with `pCurrentPackage == nullptr`; dereferences `this->pCurrentPackage->GetHorseFlag()`. |
| Crash Site 3 | `HighProcess::ProcessEscort` (`HighProcess.cpp:6640-6641`) | `NO` | Ignores `CheckforNewPackage` return value and dereferences `this->pCurrentPackage->GetHorseFlag()`. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** A mounted NPC (`apActor->GetHorse() != nullptr`, e.g., a mounted guard/legion forester or mod companion) runs a created Follow/Escort package or a scheduled package whose duration expires, with no other qualifying package in its package list (`apActor->GetPackage() == nullptr`).
- **T1:** Either `ProcessFollow` (`5932-5935`), `ProcessEscort` (`6640`), or `Update` (`6069`) invokes `CheckforNewPackage(apActor, ...)`.
- **T2:** `LowProcess::SetCurrentPackage` (`3771`) sets `this->pCurrentPackage = nullptr` (and on `Update:6069`, `LowProcess::CheckforNewPackage:2691-2707` returns `true` because old `ppack != nullptr`).
- **T3:** Lines `5936`, `6069`, or `6641` evaluate `!this->pCurrentPackage->GetHorseFlag()` with `this->pCurrentPackage == nullptr` -> immediate `0xC0000005` read AV.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** All three sites in `HighProcess.cpp` (`5936`, `6069`, `6641`) share the exact same missing `this->pCurrentPackage &&` check (compare `HighProcess.cpp:8501` which properly checks `if (pCurrentPackage && ...)`).
- **Sink Call-Site Siblings:** Check `HighProcess.cpp:1680-1750` and `MiddleHighProcess.cpp` for any other `GetHorseFlag()` calls after `CheckforNewPackage`.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- Most vanilla mounted NPCs (e.g., Imperial Legion Foresters) have a fallback wander/patrol package in their package list so `apActor->GetPackage()` returns non-null. However, any mounted NPC whose fallback packages have unmet conditions, or any mounted NPC with only a single timed/created package (e.g., `AddScriptPackage` Follow/Escort or scripted mount), hits `this->pCurrentPackage == nullptr` deterministically.

---

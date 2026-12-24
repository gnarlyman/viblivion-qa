## EVIDENCE_PACKET: PKT-w81c5bl-02

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81c5bl-02`
- **Merged Stage-1 Leads:** `["w8_1c5_bl-L04"]`
- **Playbook Rule & Axes:** `PB-012` (`RAW_PTR_LIFETIME`)
- **Primary Location & Symbol:** `src/Oblivion/AI/LowProcess.cpp:3652-3667` (`LowProcess::Update`)
- **Impact Class:** `NULL_DEREF_CRASH`
- **pr_relation:** `NONE` *(Checked `open_prs.json` and `dedup_snapshot.md`; distinct from `S-116`/`RIP-394`, which is OOB `PackageTypeNames` indexing on corrupt `cPackType`.)*

### Block 2: Defect Claim & Violated Engine Invariant
In `LowProcess::Update` (`LowProcess.cpp:3660-3666`) and its identical horizontal sibling `MiddleLowProcess::Update` (`MiddleLowProcess.cpp:458-464`), when an actor completes a created interrupt package (`pCurrentPackage->GetIsCreated()`), `apActor->EndInterruptPackage()` is called *before* printing the selected-target debug message. When the actor has no saved `ExtraPackage` and no eligible base AI package (`apActor->GetPackage() == nullptr`), `Actor::EndInterruptPackage()` sets `pCurrentProcess->pCurrentPackage = 0` and deletes the old package; line `:3664` (`MiddleLowProcess.cpp:462`) then unconditionally dereferences `pCurrentPackage->GetPackType()` when `Interface::GetTargetREFR() == apActor`, causing a deterministic `0xC0000005` null pointer dereference.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

1. **Primary crash site — `src/Oblivion/AI/LowProcess.cpp:3652-3667`:**
```cpp
            if (apActor->GetCurrentProccesType() == PROCESS_TYPE_LOW && pCurrentPackage && Procedure_Action[pCurrentPackage->ePROCEDURE_TYPE][this->iCurrentProcedureIndex] == 0x2C)
            {
                SetIsAggressor(0);
                if (pCurrentPackage && !pCurrentPackage->ePROCEDURE_TYPE && !pCurrentPackage->IsActorAtLocation(apActor, false, -1.0f))
                {
                    AddToProcedureIndexRunning(apActor, -1);
                    return;
                }
                Script::SetActionFlag(pCurrentPackage, apActor->GetExtra(), 0x400);
                if (pCurrentPackage && pCurrentPackage->GetOncePerDay())
                    apActor->GetExtra()->SetRunOnceExtraPackage(pCurrentPackage, appCalendar.GetDay());
                if (pCurrentPackage && pCurrentPackage->GetIsCreated())
                    apActor->EndInterruptPackage();
                if (Interface::GetTargetREFR() == apActor)
                {
                    const char* packageName = PackageTypeNames[(SInt8)pCurrentPackage->GetPackType()];
                    sprintf(string, "%s is done with %s", apActor->GetFullName(), packageName);
                    Interface::PrintLine(string);
                }
```

2. **Multi-hop nulling sink — `src/Oblivion/AI/Actor.cpp:7954-8009` (`Actor::EndInterruptPackage`):**
```cpp
void Actor::EndInterruptPackage()
{
    if (!pCurrentProcess)
        return;
    EndDialogue();
    TESPackage* ppack = pCurrentProcess->pCurrentPackage;
    if (pCurrentProcess->GetRunOncePackage() && ((TESPackage*)pCurrentProcess->GetRunOncePackage())->GetPackType() == 0x16 && !GetSitSleepState())
    {
        if (GetHorse())
            GetHorse()->SetRider(0);
        SetHorse(0);
    }
    pCurrentProcess->SetRunOncePackage(0);
    if (ppack && ppack->IsInterruptPackage())
    {
        RemoveChange(CHANGE_ACTOR_NONSAVED_PACKAGE | CHANGE_ACTOR_INTERRUPT_PACKAGE);
        if (m_Extra.GetPackageExtra())
        {
            pCurrentProcess->pCurrentPackage = this->m_Extra.GetPackageExtra();
            ...
            m_Extra.RemovePackageExtra();
        }
        else
        {
            pCurrentProcess->pCurrentPackage = 0;
            pCurrentProcess->iCurrentProcedureIndex = 0;
            SetActionComplete(0);
            pCurrentProcess->SetTargetActivated(0);
            pCurrentProcess->SetTarget(0);
            if (!pDataHandler->GetClearingData())
                pCurrentProcess->CheckforNewPackage(this, false);
        }
        if (ppack->GetIsCreated())
        {
            if (pSaveLoadGame->GetLoading())
                pSaveLoadGame->DeleteForm(ppack);
            else
                delete ppack;
        }
    }
```

3. **Interrupt package classification — `src/TESShared/Package.cpp:1143-1154`:**
```cpp
bool TESPackage::IsInterruptPackage()
{
    bool bflag = false;
    switch ((SInt8)PackData.cPackType)
    {
    case 12: case 13: case 14: case 15: case 16: case 17: case 18: case 19: case 20:
    case 22: case 23: case 24: case 27: case 28: case 30: case 32:
        bflag = true;
        break;
    }
    return bflag;
}
```

4. **Identical horizontal sibling — `src/Oblivion/AI/MiddleLowProcess.cpp:447-466`:**
```cpp
            if (apActor->GetCurrentProccesType() == PROCESS_TYPE_MIDDLE_LOW && pCurrentPackage
                && Procedure_Action[pCurrentPackage->ePROCEDURE_TYPE][this->iCurrentProcedureIndex] == 0x2C)
            {
                SetIsAggressor(0);
                if (pCurrentPackage && !pCurrentPackage->ePROCEDURE_TYPE && !pCurrentPackage->IsActorAtLocation(apActor, false, -1.0f))
                {
                    AddToProcedureIndexRunning(apActor, -1);
                    return;
                }
                Script::SetActionFlag(pCurrentPackage, apActor->GetExtra(), 0x400);
                if (pCurrentPackage && pCurrentPackage->GetOncePerDay())
                    apActor->GetExtra()->SetRunOnceExtraPackage(pCurrentPackage, appCalendar.GetDay());
                if (pCurrentPackage && pCurrentPackage->GetIsCreated())
                    apActor->EndInterruptPackage();
                if (Interface::GetTargetREFR() == apActor)
                {
                    const char* packageName = PackageTypeNames[(SInt8)pCurrentPackage->GetPackType()];
                    sprintf(string, "%s is done with %s", apActor->GetFullName(), packageName);
                    Interface::PrintLine(string);
                }
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Caller / Crash site | `LowProcess::Update` (`LowProcess.cpp:3660-3666`) | `NO` | Calls `EndInterruptPackage()` at `:3661`, then dereferences `pCurrentPackage->GetPackType()` at `:3664` without null check; notice `:3680` right below (`TESPackage* old = pCurrentPackage; if (old && ...)`) explicitly null-checks `pCurrentPackage`. |
| Sibling crash site | `MiddleLowProcess::Update` (`MiddleLowProcess.cpp:458-464`) | `NO` | Exact copy of `LowProcess::Update` logic; prints after `EndInterruptPackage()` with no null check. |
| Nulling sink | `Actor::EndInterruptPackage` (`Actor.cpp:7991-8006`) | Sets `pCurrentPackage = 0` | When `!m_Extra.GetPackageExtra()` and `CheckforNewPackage(this, false)` finds no eligible base package (`GetPackage() == nullptr`), returns with `pCurrentPackage == nullptr`. |
| Safe siblings | `MiddleHighProcess::Update` (`MiddleHighProcess.cpp:5335-5352`), `HighProcess::Update` (`HighProcess.cpp:8453-8471`) | `YES` | Both print `"%s is done with %s"` *before* freeing/nulling `pCurrentPackage`. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** Any packageless NPC or Creature (no base AI packages, or none matching current schedule/conditions, so `GetPackage() == nullptr` and `m_Extra.GetPackageExtra() == nullptr`) is in `LowProcess` or `MiddleLowProcess` and receives a created interrupt package (e.g., `PTYPE_COMBAT_LOW` (13) via `LowProcess::EnterCombat` or `PTYPE_FLEE` (16) or `PTYPE_ALARM` (15)).
- **T1:** The player selects this actor as the console target (`prid <refID>` -> `Interface::GetTargetREFR() == apActor`).
- **T2:** The created interrupt package advances to `PROCEDURE_DONE` (`0x2C`), entering `LowProcess::Update` (`LowProcess.cpp:3652`) or `MiddleLowProcess::Update` (`MiddleLowProcess.cpp:447`).
- **T3:** Line `3660-3661` sees `pCurrentPackage->GetIsCreated() == true` and calls `apActor->EndInterruptPackage()`. Because `IsInterruptPackage()` is `true`, `m_Extra.GetPackageExtra()` is `nullptr`, and `CheckforNewPackage(this, false)` leaves `pCurrentPackage == nullptr` (`LowProcess.cpp:2620-2629`), `EndInterruptPackage()` deletes `ppack` and returns with `this->pCurrentPackage == nullptr`.
- **T4:** Line `3662` (`if (Interface::GetTargetREFR() == apActor)`) evaluates `true`, and line `3664` executes `pCurrentPackage->GetPackType()` on `nullptr` -> deterministic `0xC0000005` crash.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:**
  - `src/Oblivion/AI/MiddleLowProcess.cpp:458-464` (`MiddleLowProcess::Update`) — **IDENTICAL BUG**.
  - `src/Oblivion/AI/MiddleHighProcess.cpp:5335-5352` (`MiddleHighProcess::Update`) — SAFE (prints before `delete pCurrentPackage; pCurrentPackage = 0;`).
  - `src/Oblivion/AI/HighProcess.cpp:8453-8471` (`HighProcess::Update`) — SAFE (prints before clearing/deleting `pCurrentPackage`).
- **Sink Call-Site Siblings:** None; `EndInterruptPackage()` is not followed by an unguarded `pCurrentPackage->` read at other `LowProcess` call sites (`LowProcess.cpp:1327, 1591, 2685, 3321, 3386, 3555`).

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- Requires `Interface::GetTargetREFR() == apActor` (console-selected reference, standard via `prid` or console click). Note also that `EndInterruptPackage()` requires `pCurrentPackage->IsInterruptPackage() == true`, which holds for all `EnterCombat` (`13`), `Alarm` (`15`), `Flee` (`16`), `Trespass` (`17`), `MovementBlocked` (`32`), etc. created packages.

---

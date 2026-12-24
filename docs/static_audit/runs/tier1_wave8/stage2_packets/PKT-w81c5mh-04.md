## EVIDENCE_PACKET: PKT-w81c5mh-04

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81c5mh-04`
- **Merged Stage-1 Leads:** `["w8_1c5_mh-L08"]`
- **Playbook Rule & Axes:** `PB-012`, `PB-004` (`RAW_PTR_LIFETIME`, `BUFFER_ARITHMETIC`)
- **Primary Location & Symbol:** `src/Oblivion/AI/MiddleLowProcess.cpp:390-405, 458-466` (`MiddleLowProcess::Update`) & `src/Oblivion/AI/MiddleHighProcess.cpp:5154-5155, 5290-5349` (`MiddleHighProcess::Update`)
- **Impact Class:** `NULL_DEREF_CRASH` & `HEAP_STACK_OVERFLOW`
- **`pr_relation`:** `NONE` *(Explicitly deduplicated from `S-116` / `RIP-394`, which covers OOB `PackageTypeNames[cPackType]`. This packet covers 3 distinct bugs in the same debug-print blocks: post-`EndInterruptPackage` null `pCurrentPackage` deref in `MiddleLowProcess::Update`, `pRunOncePackage`-active null `pCurrentPackage` deref in `MiddleHighProcess::Update`, and 5 unbounded `sprintf` overflows into `char[300]` stack buffers via `apActor->GetFullName()`.)*

### Block 2: Defect Claim & Violated Engine Invariant
1. **Guaranteed post-clear null deref (`MiddleLowProcess::Update:458-463`):** When a MiddleLow actor finishes a created interrupt package, line `459` calls `apActor->EndInterruptPackage()`, which sets `pCurrentProcess->pCurrentPackage = 0` (`Actor.cpp:7994`) whenever no `ExtraPackage` was saved. Line `462` immediately dereferences `pCurrentPackage->GetPackType()` without re-testing `if (pCurrentPackage)`.
2. **Wrong-pointer null deref (`MiddleHighProcess::Update:5293, 5337`):** The procedure switch runs on `pPack = GetPackageThatIsRunning()` (which can be `pRunOncePackage` while `pCurrentPackage == nullptr`, explicitly handled at line `5345`), yet lines `5293` and `5337` dereference `this->pCurrentPackage->GetPackType()` instead of `pPack->GetPackType()` (and `:5293` drops the second `%s`).
3. **Stack buffer overflow (`char[300]`):** All 5 `sprintf` calls format unbounded `apActor->GetFullName()` into fixed 300-byte stack buffers (`string[300]` / `stringBuffer[300]`), smashing the stack (`/GS` `0xC0000409`) whenever an actor's name exceeds ~280 chars (e.g., via `SetActorFullName` or modded `FULL` string, matching `G-188`).

### Block 3: Verbatim Primary & Multi-Hop Code Slices

`src/Oblivion/AI/MiddleLowProcess.cpp:390-405, 456-466`
```cpp
            case 4:
                if (Interface::GetTargetREFR() == apActor)
                {
                    const char* packageName = PackageTypeNames[(SInt8)pCurrentPackage->GetPackType()];
                    sprintf(string, "%s is sleeping with %s", apActor->GetFullName(), packageName);
                    Interface::PrintLine(string);
                }
                break;
            case 5:
                if (Interface::GetTargetREFR() == apActor)
                {
                    const char* packageName = PackageTypeNames[(SInt8)pCurrentPackage->GetPackType()];
                    sprintf(string, "%s is eating with %s", apActor->GetFullName(), packageName);
                    Interface::PrintLine(string);
                }
                break;
```
```cpp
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

`src/Oblivion/AI/Actor.cpp:7967-7996` (`EndInterruptPackage` zeroes `pCurrentPackage`)
```cpp
    if (ppack && ppack->IsInterruptPackage())
    {
        RemoveChange(CHANGE_ACTOR_NONSAVED_PACKAGE | CHANGE_ACTOR_INTERRUPT_PACKAGE);
        if (m_Extra.GetPackageExtra())
        {
            ...
        }
        else
        {
            pCurrentProcess->pCurrentPackage = 0;
            pCurrentProcess->iCurrentProcedureIndex = 0;
```

`src/Oblivion/AI/MiddleHighProcess.cpp:5152-5187, 5290-5297, 5334-5350`
```cpp
void MiddleHighProcess::Update(MobileObject* apRef)
{
    char string[300];
    char stringBuffer[300];
...
        TESPackage* pPack = GetPackageThatIsRunning();
        if (bNewPackage || (!pPack && !bCompleteMovement))
            ClearCurrentDataforProcess(apActor);
        pPack = GetPackageThatIsRunning();
        ...
        if (pPack && pPack->ePROCEDURE_TYPE != -1
            && (!((pPlayer->GetisInJail() || pPlayer->bEscapedfromJail) && (pPack->GetWaiting()))))
        {
        ...
        SInt32 index = pPack->ePROCEDURE_TYPE;
        switch (Procedure_Action[index][GetProcedureIndexPackingRunning()])
```
```cpp
        case 4:
            if (Interface::GetTargetREFR() == apActor)
            {
                sprintf(string, "%s is sleeping ", apActor->GetFullName(), PackageTypeNames[(SInt8)this->pCurrentPackage->GetPackType()]);
                if (!pText || _mbsicmp((unsigned char*)string, (unsigned char*)pText))
                    Interface::PrintLine(string);
            }
            break;
```
```cpp
            if (Interface::GetTargetREFR() == apActor)
            {
                sprintf(stringBuffer, "%s is done with %s", apActor->GetFullName(), PackageTypeNames[(SInt8)pCurrentPackage->GetPackType()]);
                if (!pText || _mbsicmp((unsigned char*)stringBuffer, (unsigned char*)pText))
                    Interface::PrintLine(stringBuffer);
            }
            if (pPack->packSched.GetDuration())
                break;
            pTarget = 0;
            if (pRunOncePackage)
            {
                delete this->pRunOncePackage;
                this->pRunOncePackage = 0;
            }
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Null Clear | `Actor::EndInterruptPackage` (`Actor.cpp:7994`) | Sets `pCurrentPackage = 0` | Nulls `pCurrentPackage` when `!m_Extra.GetPackageExtra()`. |
| Null Deref 1 | `MiddleLowProcess::Update` (`MiddleLowProcess.cpp:458-463`) | `NO` | Calls `EndInterruptPackage()` at `:459` then derefs `pCurrentPackage->GetPackType()` at `:462`. |
| Null Deref 2 | `MiddleHighProcess::Update` (`MiddleHighProcess.cpp:5293,5337`) | `NO` | Switch uses `pPack` (`pRunOncePackage`), but `:5293` & `:5337` deref `this->pCurrentPackage`. |
| Stack Overflow | `MiddleHighProcess::Update:5293,5337`; `MiddleLowProcess::Update:393,401,463` | `NO` | Unbounded `sprintf` of `apActor->GetFullName()` into `char[300]` stack buffers. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **Path A (Zero-mod null deref in `MiddleLowProcess::Update:462`):**
  - **T0:** Select an actor in a MiddleLow cell (or `prid <actorID>`) with no base package (`m_Extra.GetPackageExtra() == nullptr`) that enters an interrupt package (e.g., flee/alarm/combat).
  - **T1:** The interrupt package reaches `PROCEDURE_DONE` (`0x2C`) in `MiddleLowProcess::Update`. Line `:459` calls `apActor->EndInterruptPackage()`, setting `pCurrentPackage = 0` (`Actor.cpp:7994`).
  - **T2:** Line `:460` (`Interface::GetTargetREFR() == apActor`) is true; line `:462` reads `pCurrentPackage->GetPackType()` -> `0xC0000005` null read AV.
- **Path B (Zero-mod null deref in `MiddleHighProcess::Update:5337`):**
  - **T0:** Target a packageless actor (`pCurrentPackage == nullptr`) in a MiddleHigh cell via `prid <actorID>` while it executes a `pRunOncePackage` (e.g., `InitiateGetUpPackage` or `InitiateDismountHorsePackage`).
  - **T1:** `pRunOncePackage` completes (`case 44`). Line `:5337` dereferences `pCurrentPackage->GetPackType()` -> `0xC0000005`.
- **Path C (Zero-mod stack smash via `SetActorFullName`):**
  - **T0:** Target any MiddleHigh/MiddleLow actor with a >= 300-char `FULL` name (`SetActorFullName`) as it sleeps/eats/completes a package -> `sprintf` overruns `char[300]` -> `0xC0000409` `/GS` stack smash.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `LowProcess.cpp:3579,3587,3664` and `HighProcess.cpp:8455` (also format into fixed stack buffers — check `LowProcess.cpp:3664` for the same post-`EndInterruptPackage` null deref!).
- **Sink Call-Site Siblings:** `S-116` (`RIP-394`) covers OOB `PackageTypeNames[cPackType]`; `G-188` (`S-130`) proved `SetActorFullName` stack overflow in `PrintActorInfo` (`char[200]`).

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- All three triggers require `Interface::GetTargetREFR() == apActor` (console target selected via click or `prid`, which stays active even after closing the console — same precondition used in `G-188` and `S-116`). In Path A, `pCurrentPackage->GetIsCreated()` and `pCurrentPackage->IsInterruptPackage()` both hold for created interrupt packages (`CombatController`, `AlarmPackage`, `FleePackage`, `TrespassPackage`, `DialoguePackage`); non-interrupt created packages skip `if (ppack->IsInterruptPackage())`, so Path A specifically triggers on created interrupt packages with no saved `ExtraPackage`.

---

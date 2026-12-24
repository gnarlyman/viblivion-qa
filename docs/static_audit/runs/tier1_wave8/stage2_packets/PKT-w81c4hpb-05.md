## EVIDENCE_PACKET: PKT-w81c4hpb-05

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81c4hpb-05`
- **Merged Stage-1 Leads:** `["w8_1c4_hpb-L07"]`
- **Playbook Rule & Axes:** `PB-012` (`RAW_PTR_LIFETIME`)
- **Primary Location & Symbol:** `src/Oblivion/AI/HighProcess.cpp:8453-8458` (`HighProcess::Update`)
- **Impact Class:** `NULL_DEREF_CRASH`
- **`pr_relation`:** `NONE` *(Distinct from `S-116` / `RIP-255` / `RIP-394`, which tracks out-of-range `PackageTypeNames[...]` indexing. This packet tracks dereferencing `pCurrentPackage == nullptr` at line `8455` when `current` is `pRunOncePackage`. Note: Stage-1's sub-claim on lines `6341`/`8468` is refuted because lines `6323`/`8437` return early whenever `bContinuingPackageforPC` is true.)*

### Block 2: Defect Claim & Violated Engine Invariant
In `HighProcess::Update`, `current` is fetched via `GetPackageThatIsRunning()` (`pRunOncePackage ? pRunOncePackage : pCurrentPackage`). An actor with no scheduled package (`pCurrentPackage == nullptr`) can legally execute a `pRunOncePackage` (e.g., `InitiateGetUpPackage`, `InitiateMountHorsePackage`, `InitiateDisMountHorsePackage`, or `PutCreatedPackage(ppack, true, true)`). When that `pRunOncePackage` completes (`case 0x2C`) while the actor is selected in console (`Interface::GetTargetREFR() == apActor`), line `8455` dereferences `pCurrentPackage->GetPackType()` instead of `current->GetPackType()`, causing an immediate `0xC0000005` null dereference.

### Block 3: Verbatim Primary & Multi-Hop Code Slices
```cpp
// src/Oblivion/AI/MiddleHighProcess.cpp:567-572
TESPackage* MiddleHighProcess::GetPackageThatIsRunning()
{
    if (pRunOncePackage)
        return this->pRunOncePackage;
    return pCurrentPackage;
}
```
```cpp
// src/Oblivion/AI/HighProcess.cpp:8436-8468
                    EndMoveMessage(apActor);
                    if (bContinuingPackageforPC)
                    {
                        AddToProcedureIndexRunning(apActor, -1);
                        SetCurrentActionComplete(0);
                        return;
                    }
                    Script::SetActionFlag(current, apActor->GetExtra(), 0x400);
                    if (current->GetOncePerDay())
                        apActor->GetExtra()->SetRunOnceExtraPackage(current, appCalendar.GetDay());
                    if (current->ePROCEDURE_TYPE == PACKAGE_PROCEDURE_EXPLORE_AQUIRE_GENERIC)
                    {
                        if (GetCurrentActionComplete())
                            return;
                        AddToProcedureIndexRunning(apActor, -1);
                        return;
                    }
                    if (Interface::GetTargetREFR() == apActor)
                    {
                        sprintf(string, "%s is done with %s", apActor->GetFullName(), PackageTypeNames[pCurrentPackage->GetPackType()]);
                        if (!pText || _mbsicmp((unsigned char*)string, (unsigned char*)pText))
                            Interface::PrintLine(string);
                    }
                    if (current->packSched.GetDuration())
                        break;
                    pTarget = 0;
                    if (this->pRunOncePackage && !ContinuingPackageforPC())
                    {
                        if (this->pRunOncePackage)
                            delete this->pRunOncePackage;
                        this->pRunOncePackage = 0;
                    }
                    else if (pCurrentPackage->GetIsCreated())
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| State Setup | `Actor::PutCreatedPackage(..., abTempPack=true, ...)` (`Actor.cpp:1619`) | Sets `pRunOncePackage` | Sets `pRunOncePackage` independently of `pCurrentPackage` (which may be `nullptr` on packageless NPCs/creatures/summons). |
| Crash Site | `HighProcess::Update` (`HighProcess.cpp:8453-8455`) | `NO` | Uses `current` on lines `8443-8446` and `8459`, but wrongly dereferences `pCurrentPackage->GetPackType()` on line `8455` without null check. |
| Refuted Sub-claim | `HighProcess::Update` (`HighProcess.cpp:6323-6341`, `8437-8468`) | `YES` | `if (bContinuingPackageforPC) return;` guarantees `!ContinuingPackageforPC()` is true at `6335`/`8462`, so `else if (pCurrentPackage->GetIsCreated())` only runs when `pRunOncePackage == nullptr` (`pCurrentPackage == current != nullptr`). |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** Spawn or locate an actor with no active scheduled package (`pCurrentPackage == nullptr`, e.g., a spawned/packageless NPC or creature).
- **T1:** Select the actor in the console (`prid <ref>` or click in console -> `Interface::GetTargetREFR() == apActor`).
- **T2:** Trigger a `pRunOncePackage` on the actor (e.g., `InitiateGetUpPackage()`, `InitiateMountHorsePackage()`, or `PutCreatedPackage(ppack, true, true)`).
- **T3:** When the `pRunOncePackage` reaches completion procedure `0x2C` in `HighProcess::Update`, line `8453` matches `Interface::GetTargetREFR() == apActor` and line `8455` dereferences `pCurrentPackage->GetPackType()` with `pCurrentPackage == nullptr` -> `0xC0000005`.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `HighProcess::Update` (`8455`) already overlaps `S-116` (`RIP-255`/`RIP-394`, unchecked `PackageTypeNames[...]` index) and `PKT-w81c4hpb-10` (unbounded `sprintf` into `char string[300]`). Fixing line `8455` should use `current->GetPackType()` with bounds checking and `_snprintf`.
- **Sink Call-Site Siblings:** `LowProcess.cpp:3579,3587,3664`, `MiddleHighProcess.cpp:5293,5337`, `MiddleLowProcess.cpp:392,400,462` (to be audited in `w8_1c5_mh`/`w8_1c5_bl`).

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- Requires `Interface::GetTargetREFR() == apActor` (console selection) AND `pRunOncePackage != nullptr` with `pCurrentPackage == nullptr` reaching procedure `0x2C` (rather than `HighProcess::Update(MobileObject*, float)` at `6323`). Easily triggered via console `prid` on any packageless spawned actor running a `RunOnce` package.

---

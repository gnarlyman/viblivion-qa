## EVIDENCE_PACKET: PKT-w81c4hpb-07

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81c4hpb-07`
- **Merged Stage-1 Leads:** `["w8_1c4_hpb-L10"]`
- **Playbook Rule & Axes:** `PB-012` (`RAW_PTR_LIFETIME`)
- **Primary Location & Symbol:** `src/Oblivion/AI/HighProcess.cpp:6818-6826` (`HighProcess::ProcessTravel`)
- **Impact Class:** `NULL_DEREF_CRASH`
- **`pr_relation`:** `NONE` *(Untouched by open PRs or tracked `G-*`/`S-*` issues. Note: Stage-1's second sub-claim on `7028,7031` `pExtraObjectList->GetItem()` is refuted because `GetCurrentWeapon(true)`/`GetCurrentAmmo(true)` call `ItemChange::GetWorn(0)` at `InventoryChanges.cpp:1549-1565`, which guarantees `pExtraObjectList != nullptr`.)*

### Block 2: Defect Claim & Violated Engine Invariant
In `HighProcess::ProcessTravel`, when starting a new travel package (`abNewpackage == true`) whose location reference `plocref` is furniture (`plocref->IsFurniture()`) while `!bCompleteMovement` and `pCurrentFurniture == nullptr`, line `6737` takes the `if` branch and skips the `this->pCurrentFurniture = plocref;` assignment at line `6742`. Execution then enters `if ((UInt8)abNewpackage || ...)` at line `6811` and `if (plocref && plocref->IsFurniture())` at line `6818`, where line `6822` calls `((TESObjectREFR*)this->pCurrentFurniture)->GetClosestFreeMarker(...)` **before** line `6826` assigns `this->pCurrentFurniture = (TESObjectREFR*)plocref;`. Because `TESObjectREFR::GetClosestFreeMarker` immediately dereferences `this` (`GetObjectReference()->GetFormType()`, not `FP-011`), this triggers an immediate `0xC0000005` null dereference.

### Block 3: Verbatim Primary & Multi-Hop Code Slices
```cpp
// src/Oblivion/AI/HighProcess.cpp:8135-8139 (Caller in HighProcess::Update)
                switch (Procedure_Action[uiProcedure][GetProcedureIndexPackingRunning()])
                {
                case 0:
                    ProcessTravel(apActor, changed, 1, -1);
                    break;
```
```cpp
// src/Oblivion/AI/HighProcess.cpp:6732-6743, 6809-6831
        if (plocref->IsFurniture() && !this->bCompleteMovement && !this->pCurrentFurniture && cCurrentFurnitureIndex != 0x7F)
        {
            this->bCompleteMovement = 1;
            this->cCurrentFurnitureIndex = 0x7F;
        }
        if (!plocref->IsFurniture() || !this->bCompleteMovement)
            batRef = pPack->IsActorAtLocation(apActor, bIgnoreDistance, -1.0f);
        else
        {
            if (!this->pCurrentFurniture)
                this->pCurrentFurniture = (TESObjectREFR*)plocref;
            // ...
        }
    }
    // ...
    if (!batRef && !DidPathingFail())
    {
        if ((UInt8)abNewpackage || (this->bCompleteMovement && !pPack->IsActorAtLocation(apActor, bIgnoreDistance, -1.0f) && !DidPathingFail()))
        {
            if (!apActor->GetHorse() && (GetSitSleepState() == SIT_SLEEP_IS_SITTING || GetSitSleepState() == SIT_SLEEP_IS_SLEEPING))
            {
                apActor->InitiateGetUpPackage();
                return;
            }
            if (plocref && plocref->IsFurniture())
            {
                NiPoint3 point = apActor->GetLocationOnReference();
                UInt32 inum = 0;
                if (((TESObjectREFR*)this->pCurrentFurniture)->GetClosestFreeMarker(point, 1, 1, FurnitureMarker, inum))
                {
                    if (!SetupPathFinding(apActor, FurnitureMarker.Position, pPack->GetLocationCell(apActor), pPack->GetLocationWorld(apActor)))
                        return;
                    this->pCurrentFurniture = (TESObjectREFR*)plocref;
                    this->cCurrentFurnitureIndex = (UInt8)inum;
```
```cpp
// src/TESShared/TESObjectREFR.cpp:6723-6726
bool TESObjectREFR::GetClosestFreeMarker(const NiPoint3& aLocation, bool abSitOK, bool abSleepOK, FurnitureMark& aOutMarker, UInt32& aiOutMarkerIndex)
{
    bool bretval = false;
    if (GetObjectReference()->GetFormType() == FURN_ID)
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Caller | `HighProcess::Update` (`HighProcess.cpp:8138`) | Passes `changed` | Calls `ProcessTravel(apActor, changed, 1, -1)` on new package activation (`changed == true`). |
| Guard Bypass | `HighProcess::ProcessTravel` (`HighProcess.cpp:6732-6742`) | `NO` | If `!bCompleteMovement` and `cCurrentFurnitureIndex == 0x7F` (default standing state), line `6732` is false and line `6737` skips the `else` block that assigns `pCurrentFurniture = plocref`. |
| Crash Site | `HighProcess::ProcessTravel` (`HighProcess.cpp:6822`) | `NO` | Calls `this->pCurrentFurniture->GetClosestFreeMarker(...)` 4 lines before assigning `this->pCurrentFurniture = plocref` at line `6826`. |
| Callee | `TESObjectREFR::GetClosestFreeMarker` (`TESObjectREFR.cpp:6723-6726`) | `NO` (Not `FP-011`) | Immediately reads `this->data.pObjectReference` via `GetObjectReference()->GetFormType()`. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** A standing `HighProcess` NPC (`pCurrentFurniture == nullptr`, `cCurrentFurnitureIndex == 0x7F`) is currently moving (`bCompleteMovement == false`) on an earlier package.
- **T1:** The NPC transitions to a new package (`changed == true`, e.g., via schedule hour change or `AddScriptPackage`) whose `PackageLocation` is a furniture reference (`plocref->IsFurniture() == true`, e.g., a chair or bed in another spot) and the NPC is not already at that furniture (`!batRef`).
- **T2:** `HighProcess::Update:8138` calls `ProcessTravel(apActor, true, 1, -1)`. Line `6732` is false (`cCurrentFurnitureIndex == 0x7F`); line `6737` takes the `if` branch (`!bCompleteMovement`), leaving `this->pCurrentFurniture == nullptr`.
- **T3:** Line `6811` enters because `abNewpackage == true`; line `6818` enters because `plocref->IsFurniture()`; line `6822` invokes `((TESObjectREFR*)0)->GetClosestFreeMarker(...)` -> immediate `0xC0000005` in `TESObjectREFR.cpp:6726`.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** Line `6822` should call `plocref->GetClosestFreeMarker(...)` (matching line `6826` `this->pCurrentFurniture = plocref;`).
- **Sink Call-Site Siblings:** `MiddleHighProcess::ProcessTravel` (`MiddleHighProcess.cpp:5443`, to be checked in `w8_1c5_mh`).

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- `HighProcess::CheckforNewPackage` (`HighProcess.cpp:1714-1735`) does NOT set `bCompleteMovement = 1` (unlike `EndMoveMessage`). Whenever a moving NPC switches packages directly to a furniture-targeted Travel procedure (`changed == true`, `bCompleteMovement == false`, `pCurrentFurniture == nullptr`, `cCurrentFurnitureIndex == 0x7F`), line `6822` is unconditionally reached with `pCurrentFurniture == nullptr`. (Even if `bCompleteMovement` were reset by `EndMoveMessage` on some paths, `EndMoveMessage` sets `bCompleteMovement = 1` only if called; `CheckforNewPackage` does not call `EndMoveMessage`.)

---

## EVIDENCE_PACKET: PKT-w81c4hpa-01

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81c4hpa-01`
- **Merged Stage-1 Leads:** `["w8_1c4_hpa-L01"]` *(resolves `RIP-405`)*
- **Playbook Rule & Axes:** `PB-012` (`RAW_PTR_LIFETIME`)
- **Primary Location & Symbol:** `src/Oblivion/AI/HighProcess.cpp:3464-3557` (`HighProcess::ProcessVampireFeed`)
- **Impact Class:** `NULL_DEREF_CRASH`
- **`pr_relation`:** `NONE` *(Neither `new-coke/viblivion#115` nor `gnarlyman/viblivion#16` touches `ProcessVampireFeed`; distinct from `G-189`/`S-131` `Actor::DropAddOnObjects`.)*

### Block 2: Defect Claim & Violated Engine Invariant
`HighProcess::ProcessVampireFeed` must guard nullable `wornShield`, `pTarget`, `target`, `target->GetCurrentAIProcess()`, and `pCurrentFurniture` before dereferencing them. Both the sitting/sleeping branch (`3515-3534`) and the standing completion branch (`3538-3556`) check `if (pShield)` and `if (pShield->GetExtraDataList())` and then unconditionally evaluate `wornShield->GetExtraDataList()->m_item` without checking `if (wornShield)` (contrast the immediately following `if (wornTorch && torch->GetExtraDataList())` guard at lines `3531` and `3551`). Because `MiddleHighProcess::pShield` remains cached even when no shield currently bears `EXTRA_WORN` (or when `changes == nullptr`), `changes->GetWornItem(BO_SHIELD, false)` returns `nullptr`, causing an immediate `0xC0000005` read AV. The same branches also unconditionally dereference `target` (`target->GetCurrentAIProcess()->SetRunOncePackage(0)` and `target->AttackAlarm(apActor, true)`) even though lines `3469-3471` allow `target == nullptr` (and `target->GetCurrentAIProcess()` can be `nullptr` if the sleeping victim was disabled), and lines `3478` / `3488` dereference `pTarget` and `pCurrentFurniture` without null checks.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

1. **Primary defect (`src/Oblivion/AI/HighProcess.cpp:3464-3557`):**
```cpp
void HighProcess::ProcessVampireFeed(Actor* apActor)
{
    TESPackage* package = GetPackageThatIsRunning();
    if (!pTarget)
        SetTargetForPackage(apActor);
    Actor* target = 0;
    if (pTarget && pTarget->IsActor())
        target = (Actor*)pTarget;
    NiPoint3* point = &FurnitureMarker.Position;
    bool arrived = false;
    if ((SInt32)apActor->GetDistanceFromPoint(*point) <= 40.0f)
        arrived = true;
    else if (bCompleteMovement)
    {
        SetupPathFinding(apActor, *point, pTarget->GetParentCell(), pTarget->GetWorldSpace());
        return;
    }
    if (!this->bCompleteMovement && !arrived)
    {
        UInt32 flags = 0x101;
        if (apActor->GetForceRun() || ((UInt8)(package->PackData.iPackFlags >> 13) & 1) || apActor->IsInCombat(true)
            || this->pCurrentPackage->GetPackType() == 0xF || this->pCurrentPackage->GetPackType() == 0xC)
            flags = 0x201;
        SetActorsAnimation(apActor, flags);
        MoveActorTowardsGoal(apActor, *point, ((TESObjectREFR*)pCurrentFurniture)->GetParentCell(), ((TESObjectREFR*)pCurrentFurniture)->GetWorldSpace(), 20.0f);
        return;
    }
    ItemChange* torch = GetCurrentTorch(false);
    ItemChange* shield = GetCurrentShield(false);
    InventoryChanges* changes = apActor->GetExtra()->GetContainerChanges();
    ItemChange* wornShield = 0;
    ItemChange* wornTorch = 0;
    if (changes)
    {
        wornShield = changes->GetWornItem(BO_SHIELD, false);
        wornTorch = changes->GetWornItem(BO_TORCH, false);
    }
    if (!this->bCompleteMovement)
        EndMoveMessage(apActor);
    if (GetCurrentShield(true) && pShield->GetWorn(0))
    {
        shield->SetWorn(0, 0, 0);
        apActor->RemoveShield(0);
    }
    if (GetCurrentTorch(true) && pTorch->GetWorn(0))
    {
        torch->SetWorn(0, 0, 0);
        apActor->RemoveTorch();
    }
    if (GetWeaponDrawn())
        SetWantWeaponDrawn(0);
    if (GetSitSleepState() == SIT_SLEEP_IS_SITTING || GetSitSleepState() == SIT_SLEEP_IS_SLEEPING)
    {
        apActor->SetVampireFed(true);
        AddToProcedureIndexRunning(apActor, 1);
        target->GetCurrentAIProcess()->SetRunOncePackage(0);
        SetTargetActivated(1);
        target->AttackAlarm(apActor, true);
        if (pShield)
        {
            if (pShield->GetExtraDataList())
                pShield->GetExtraDataList()->AddHead(wornShield->GetExtraDataList()->m_item);
            apActor->AttachShield((TESObjectARMO*)shield->GetContainerObject());
            return;
        }
        if (shield || !torch || torch->GetWorn(0))
            return;
        if (wornTorch && torch->GetExtraDataList())
            torch->GetExtraDataList()->AddHead(wornTorch->GetExtraDataList()->m_item);
        apActor->AttachTorch((TESObjectLIGH*)torch->GetContainerObject());
        return;
    }
    if (SitOrSleep(apActor))
        return;
    apActor->SetVampireFed(true);
    target->AttackAlarm(apActor, true);
    AddToProcedureIndexRunning(apActor, 1);
    target->GetCurrentAIProcess()->SetRunOncePackage(0);
    if (pShield)
    {
        if (pShield->GetExtraDataList())
            pShield->GetExtraDataList()->AddHead(wornShield->GetExtraDataList()->m_item);
        apActor->AttachShield((TESObjectARMO*)shield->GetContainerObject());
        return;
    }
    if (shield || !torch || torch->GetWorn(0))
        return;
    if (wornTorch && torch->GetExtraDataList())
        torch->GetExtraDataList()->AddHead(wornTorch->GetExtraDataList()->m_item);
    apActor->AttachTorch((TESObjectLIGH*)torch->GetContainerObject());
}
```

2. **`GetCurrentShield(false)` returns cached `pShield` even when `!GetWorn(0)` (`src/Oblivion/AI/MiddleHighProcess.cpp:430-440`):**
```cpp
ItemChange* MiddleHighProcess::GetCurrentShield(bool bworn)
{
    if (!bworn)
        return pShield;
    else
    {
        if (pShield && pShield->GetWorn(0))
            return pShield;
        return 0;
    }
}
```

3. **`InventoryChanges::GetWornItem` returns `0` when no item has `EXTRA_WORN`, otherwise heap-allocates a fresh `ItemChange` (`src/TESShared/InventoryChanges.cpp:4465-4484, 4536-4546`):**
```cpp
ItemChange* InventoryChanges::GetWornItem(BIPED_OBJECT aeBodyPart, bool bOnlyArmor)
{
    ItemChange* pitem;
    ExtraDataList* pExtra;
    bool bflag = false;
    for (BSSimpleList<ItemChange*>* pList = pListofChanges; pList; pList = pList->m_pkNext)
    {
        pitem = pList->m_item;
        if (!pitem)
            break;
        pExtra = 0;
        if (pitem->HasLeveledExtra() && pitem->iNumber < 0)
            pitem->SetWorn(false, false, true);
        for (BSSimpleList<ExtraDataList*>* pkFirst = pitem->pExtraObjectList; pkFirst; pkFirst = pkFirst->m_pkNext)
        {
            if (!pkFirst->m_item)
                break;
            if (bflag)
                break;
            pExtra = pkFirst->m_item;
            if (!pExtra->GetWorn(false))
                continue;
```
```cpp
    if (!bflag)
        return 0;
    if (bOnlyArmor && pitem->pContainerObj->GetFormType() != ARMO_ID)
        return 0;
    ItemChange* pitemreturn = new ItemChange();
    pitemreturn->pContainerObj = pitem->pContainerObj;
    if (!pitemreturn->pExtraObjectList)
        pitemreturn->pExtraObjectList = new BSSimpleList<ExtraDataList*>;
    pitemreturn->pExtraObjectList->AddHead(pExtra);
    pitemreturn->iNumber = pExtra->GetCount();
    return pitemreturn;
}
```

4. **Reachable caller dispatch (`src/Oblivion/AI/HighProcess.cpp:8185-8187` and `6248-6250`):**
```cpp
                case 31:
                    ProcessVampireFeed(apActor);
                    break;
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Caller | `HighProcess::Update` (`HighProcess.cpp:8185-8187`) | `NO` | Dispatches `case 31: ProcessVampireFeed(apActor)` directly on active vampire feed package without checking `pTarget`, `pCurrentFurniture`, or `wornShield`. |
| Caller | `HighProcess::ProcessOneHour` (`HighProcess.cpp:6248-6250`) | `NO` | Dispatches `case 31: ProcessVampireFeed(apActor)` directly. |
| Helper | `MiddleHighProcess::GetCurrentShield` (`MiddleHighProcess.cpp:430-440`) | `NO` | `GetCurrentShield(false)` returns cached `pShield` even when `!pShield->GetWorn(0)` (e.g., shield unequipped or removed from worn state). |
| Helper | `InventoryChanges::GetWornItem` (`InventoryChanges.cpp:4465-4546`) | `YES` (returns `0`) | Returns `nullptr` when no inventory shield has `EXTRA_WORN`, and leaks a new `ItemChange*` whenever non-null (`ProcessVampireFeed` never `delete`s `wornShield` or `wornTorch`). |
| Sink | `HighProcess::ProcessVampireFeed` (`HighProcess.cpp:3519-3526, 3539-3546`) | `NO` | Dereferences `wornShield->GetExtraDataList()->m_item`, `target->GetCurrentAIProcess()->SetRunOncePackage(0)`, and `target->AttackAlarm(apActor, true)` without null checks. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0 (Shield path):** A vampire NPC in `PROCESS_TYPE_HIGH` equips a shield (populating `MiddleHighProcess::pShield` via `SetCurrentShield`), then unequips it or loses its `EXTRA_WORN` flag (e.g., `UnEquipObject` / `ProcessRemoveWorn` while `pShield` remains cached non-null with `!pShield->GetWorn(0)`).
- **T1:** The vampire runs a `PTYPE_VAMPIRE_FEED` package (procedure `31`), arrives within `40.0f` of `FurnitureMarker.Position` (`HighProcess.cpp:3474`), and executes `wornShield = changes->GetWornItem(BO_SHIELD, false)` (`HighProcess.cpp:3499`), which returns `nullptr`.
- **T2:** `SitOrSleep(apActor)` completes or reaches `SIT_SLEEP_IS_SITTING`/`SIT_SLEEP_IS_SLEEPING` (`HighProcess.cpp:3515` or `3536`).
- **T3 (Fault):** Line `3522` (or `3542`) enters `if (pShield)`, line `3524` (or `3544`) enters `if (pShield->GetExtraDataList())`, and line `3525` (or `3545`) evaluates `wornShield->GetExtraDataList()->m_item` with `wornShield == nullptr` -> `0xC0000005` AV.
- **T0'–T3' (Null `target`/`pTarget` path):** While a vampire is mid-`ProcessVampireFeed` (before or upon arrival), the sleeping target NPC is `Disable`d (`pCurrentProcess` deleted -> `nullptr`) or deleted (`ReferDestructorNullOut` sets `pTarget = 0`). On the next tick, line `3478` (`pTarget->GetParentCell()`), `3519`/`3541` (`target->GetCurrentAIProcess()->SetRunOncePackage(0)`), or `3521`/`3539` (`target->AttackAlarm`) faults with `0xC0000005`.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `HighProcess::ProcessVampireFeed` torch path (`HighProcess.cpp:3529-3533, 3549-3553`) explicitly checks `if (wornTorch && torch->GetExtraDataList())` and `if (shield || !torch || torch->GetWorn(0))` — proving the shield path's missing `wornShield` guard is an omission; `LowProcess::ProcessVampireFeed` (`LowProcess.cpp:3942`) does not touch `pShield`/`wornShield`.
- **Sink Call-Site Siblings:** `MiddleHighProcess::SetCurrentShield` (`MiddleHighProcess.cpp`) and `Actor::UnEquipObject` control when `pShield` stays cached non-null with `!pShield->GetWorn(0)`; `wornShield` and `wornTorch` heap allocations at `HighProcess.cpp:3499-3500` are also leaked on every call.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- **Counter-argument 1:** Does `Actor::UnEquipObject` clear `pShield = 0` via `SetCurrentShield(0)`, preventing `pShield != nullptr && wornShield == nullptr` during normal unequip? Even if `UnEquipObject` clears `pShield`, `HighProcess.cpp:3503-3506` itself clears `shield->SetWorn(0, 0, 0)` while keeping `pShield != nullptr` (and `MiddleHighProcess::GetCurrentShield(true)` explicitly tests `pShield && pShield->GetWorn(0)` because `pShield` CAN be non-null while not worn), and `changes->GetWornItem(BO_SHIELD, false)` returns `nullptr` whenever `pShield` and `InventoryChanges` diverge (e.g., `RemoveItem` or `ProcessRemoveWorn` or `changes == nullptr`).
- **Counter-argument 2:** Can `SitOrSleep(apActor)` return `true` after `pTarget` was cleared? If `pTarget` is cleared by `ReferDestructorNullOut` (`ProcessLists.cpp:3600`), `SetTargetForPackage` at `HighProcess.cpp:3467` can leave `pTarget == nullptr`, hitting line `3478` or `3519`/`3539` immediately; if the sleeping victim is disabled, `pTarget` remains non-null while `target->GetCurrentAIProcess()` is `nullptr`, hitting virtual `SetRunOncePackage(0)` at lines `3519`/`3541`.

---

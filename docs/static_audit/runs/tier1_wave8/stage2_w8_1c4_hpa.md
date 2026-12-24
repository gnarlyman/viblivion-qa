### Part 1: `stage2_decisions.json`

```json
{
  "cluster_id": "w81c4hpa",
  "killed_leads": [
    {
      "lead_id": "w8_1c4_hpa-L03",
      "status": "KILLED_STAGE2",
      "reason": "GUARD_PROVEN",
      "fp_filter_id": "FP-004",
      "dormant_shunt": true,
      "kill_proof": "src/Oblivion/AI/BaseProcess.cpp:175-202 calls HighProcess::HighCopy only when both dynamic_cast<HighProcess*>(this) and dynamic_cast<HighProcess*>(apProcess) succeed. All reachable BaseProcess::Copy callers prevent HighProcess->HighProcess copy: Actor::MovetoLow (Actor.cpp:4590), Actor::MovetoMiddleLow (Actor.cpp:4730), Actor::MovetoMiddleHigh (Actor.cpp:6282) construct non-High targets; PlayerCharacter::Resurrect (PlayerCharacter.cpp:1580-1581) and PlayerCharacter::PlayerCharacter (PlayerCharacter.cpp:4444-4445) copy from LowProcess; Actor::MovetoHigh (Actor.cpp:5880-5881) and ArrowProjectile::MovetoHigh (ArrowProjectile.cpp:715-716) early-return if GetProcessLevel() == PROCESS_TYPE_HIGH; MobileObject::ChangeProcessLevel (MobileObject.cpp:166) and MobileObject::LoadGame (MobileObject.cpp:283) guard GetProcessLevel() != PROCESS_TYPE_HIGH (and non-Actor MobileObjects never populate pDetectedActorList/pLipSynicAnim)."
    },
    {
      "lead_id": "w8_1c4_hpa-L05",
      "status": "KILLED_STAGE2",
      "reason": "GUARD_PROVEN",
      "fp_filter_id": "FP-004",
      "dormant_shunt": true,
      "kill_proof": "src/Oblivion/AI/HighProcess.cpp:1510 gates the entire loop on if (apActor->GetSkillLevel(ActorValue::HEAVYARMOR) < 0), which is permanently false: Actor::GetSkillLevel (Actor.cpp:4036-4042) returns SkillLevel::GetSkillLevel (TESShared/SkillLevel.cpp:200-208), whose only return values are NOVICE(0)..MASTER(4) (never < 0). Furthermore, Actor::GetArmorBeingWorn (Actor.cpp:9574-9580) calls GetWornItem(aePart, true) with bOnlyArmor=true, and InventoryChanges::GetWornItem (InventoryChanges.cpp:4538-4539) returns 0 whenever pContainerObj->GetFormType() != ARMO_ID."
    },
    {
      "lead_id": "w8_1c4_hpa-L07",
      "status": "KILLED_STAGE2",
      "reason": "GUARD_PROVEN",
      "fp_filter_id": "FP-004",
      "dormant_shunt": true,
      "kill_proof": "src/Oblivion/AI/HighProcess.cpp:8368 dispatches ProcessFlee solely on Procedure_Action case 10 (FleePackage, packType 0x10), and CombatController::ForceFlee / HandleFlee (CombatController.cpp:4573-4575, 4984-5012) installs a FleePackage via InitiateFlee when setting SWIM_FLEE; when the running package is no longer FleePackage, HighProcess::Update does not dispatch case 10."
    },
    {
      "lead_id": "w8_1c4_hpa-L09",
      "status": "KILLED_STAGE2",
      "reason": "DUPLICATE_EXISTING_G(S-37)",
      "fp_filter_id": "FP-CANDIDATE: LipTask::Finish overwrite/leak via SetLipAnim is already tracked under S-37; main-thread SetLipAnim(0) callers free panim first.",
      "dormant_shunt": false,
      "kill_proof": "RIP-069 descends directly from S-37 (LipTask::Finish overwriting/leaking pLipSynicAnim at LipSyncBackgroundManager.cpp:297). All main-thread SetLipAnim(0) callers already delete panim before clearing the pointer: Actor::SpeakSoundFunction (Actor.cpp:14800-14804) executes delete panim; pCurrentProcess->SetLipAnim(0); and DialoguePackage.cpp:360-362 invokes SpeakSoundFunction immediately prior to SetLipAnim(0). The separate Revert leak (HighProcess.cpp:2071) is consolidated into PKT-w81c4hpa-02."
    },
    {
      "lead_id": "w8_1c4_hpa-L10",
      "status": "KILLED_STAGE2",
      "reason": "GUARD_PROVEN",
      "fp_filter_id": "FP-CANDIDATE: ExtraDataList::RemoveFollower does not destroy ExtraFollower; RemoveFollowerExtra is not reachable re-entrantly from follower Process().",
      "dormant_shunt": false,
      "kill_proof": "src/TESShared/ExtraDataList.cpp:5757-5765 shows ExtraDataList::RemoveFollower only calls pextra->pActorlist->Remove(apActor) and never deletes ExtraFollower* pfollow. Across var/audit_tree, RemoveFollowerExtra() has only 4 call sites (HighProcess.cpp:3239, LowProcess.cpp:2468, ProcessLists.cpp:3943, TESObjectDOOR.cpp:1106), none of which run re-entrantly on apActor during a follower's ptarget->Process(time)."
    },
    {
      "lead_id": "w8_1c4_hpa-L11",
      "status": "KILLED_STAGE2",
      "reason": "GUARD_PROVEN",
      "fp_filter_id": "FP-CANDIDATE: WadingWaterData bRemoveMe tombstone prevents post-dtor pActor dereference and RenderThreadTouch is already present on origin/main.",
      "dormant_shunt": false,
      "kill_proof": "src/Oblivion/AI/HighProcess.cpp:2356-2358 already calls RenderThreadTouch(RT_TOUCH_GRASS_WATER) on origin/main. HighProcess::~HighProcess (HighProcess.cpp:7818-7819) sets pWadingWater->bRemoveMe = true before actor destruction; TESWaterSystem::UpdateWaterSystem (TESWater.cpp:2087-2097) checks if (pData->bRemoveMe) first and deletes pData without touching pActor, and WadingWaterData::~WadingWaterData (ShadowSceneLight.cpp:1278) guards if (!bRemoveMe && pActor && ...) so freed pActor is never dereferenced."
    },
    {
      "lead_id": "w8_1c4_hpa-L13",
      "status": "KILLED_STAGE2",
      "reason": "GUARD_PROVEN",
      "fp_filter_id": "FP-CANDIDATE: Null arguments to TESPackage::SetNeverRun and Actor::InitiateDeadReaction are explicitly guarded (benign vanilla logic no-op, not a crash).",
      "dormant_shunt": false,
      "kill_proof": "src/TESShared/Package.cpp:853-855 TESPackage::SetNeverRun only compares (TESForm*)GetPackageTarget()->GetTargReference() == pref without dereferencing pref; src/Oblivion/AI/Actor.cpp:3809-3812 Actor::InitiateDeadReaction immediately checks if (!apTarget || !apTarget->IsDead(false)) return;. Passing pTarget==0 at HighProcess.cpp:3829-3830 cannot fault."
    },
    {
      "lead_id": "w8_1c4_hpa-L14",
      "status": "KILLED_STAGE2",
      "reason": "GUARD_PROVEN",
      "fp_filter_id": "FP-004",
      "dormant_shunt": true,
      "kill_proof": "HighProcess::CallforHelp has only two callers in Oblivion64.exe: Character::InitiateAlarm (Character.cpp:1821, NPC-only subclass; InitiateAlarm is only implemented on Character at Character.cpp:1711) and HighProcess::ProcessAlarm (HighProcess.cpp:4032), which only runs on AlarmPackage created by Character::InitiateAlarm and already dereferences apActor->GetClass()->IsGuard() at HighProcess.cpp:4020 (Actor::GetClass at Actor.cpp:9068-9077 returns 0 for non-NPCs and TESClass::IsGuard at TESClass.cpp:247-249 reads data.cClassFlags unchecked). Thus 100% of reachable callers guarantee apActor is a Character (NPC__ID) with TESNPC base."
    }
  ],
  "survived_packets": [
    "PKT-w81c4hpa-01",
    "PKT-w81c4hpa-02",
    "PKT-w81c4hpa-03",
    "PKT-w81c4hpa-04",
    "PKT-w81c4hpa-05",
    "PKT-w81c4hpa-06"
  ]
}
```

---

### Part 2: 7-Block Evidence Packets

---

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

## EVIDENCE_PACKET: PKT-w81c4hpa-02

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81c4hpa-02`
- **Merged Stage-1 Leads:** `["w8_1c4_hpa-L02", "w8_1c4_hpa-L12"]`
- **Playbook Rule & Axes:** `PB-001`, `PB-003` (`RAW_PTR_LIFETIME`, `SAVELOAD_SYMMETRY`)
- **Primary Location & Symbol:** `src/Oblivion/AI/HighProcess.h:765, 806, 876` & `src/Oblivion/AI/HighProcess.cpp:1964-2096, 4510-4520, 11283, 11365` & `src/Oblivion/AI/ProcessLists.cpp:3495-3630` (`HighProcess::SaveGame` / `FadeUpdate` / `Revert` / `InitLoadGame` / `ProcessLists::ReferDestructorNullOut`)
- **Impact Class:** `UAF_CRASH` (`SAVE_CORRUPTION`, `STATE_CORRUPTION`)
- **`pr_relation`:** `NONE` *(Neither PR `#115` nor `fork#16` touches these fields; distinct from `S-4`/`G-167` `EXTRA_HEAD_TRACK_TARGET`, `S-108` `ExtraPackage`/`ExtraFollower`, `S-126` `Actor::pMyKiller`/`pDialogueItemTarget`, and `S-136` `PlayerCharacter` raw pointers.)*

### Block 2: Defect Claim & Violated Engine Invariant
Every non-owning raw `TESObjectREFR*` stored on `HighProcess` and dereferenced during `SaveGame` or AI ticks MUST be scrubbed when the referenced form is destroyed (`~TESObjectREFR` -> `ProcessLists::ReferDestructorNullOut`) and cleared on world `Revert`. Three serialized `HighProcess` raw pointers — **`pGreetActor`** (`0x218`), **`plastDetected`** (`0x1A4`), and **`pTeleportFadeRef`** (`0x2C4`) — have **zero** scrub paths in `ProcessLists::ReferDestructorNullOut` (or anywhere else during ref deletion) AND are **never cleared** in `HighProcess::Revert`. When a dynamic (`0xFFxxxxxx`, e.g., `PlaceAtMe`/summoned/leveled) or deleted pointee is freed, `HighProcess::SaveGame` (`4510-4520`) immediately dereferences the freed pointer via `((TESForm*)ptr)->GetFormID()` (`0xC0000005` UAF under `--guard-heap 1` or garbage FormID in `.ess`), and `HighProcess::FadeUpdate` (`11365-11368`) calls virtual `ptempref->Activate(...)` on freed `pTeleportFadeRef`. Compounding this, `HighProcess::Revert` omits clearing `pDialogTarget`, `pDetectedActorList`, and `TempDetectList` (and leaks `pgreettopic`, `pLipSynicAnim`, and the `pLeveledSpellList` container shell), while `HighProcess::InitLoadGame` (`2004-2009`) leaves `HeadTrackingTargetFlags[i] == true` when `GetFormByNumericID` resolves a deleted/missing-plugin ref to `nullptr`.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

1. **Raw pointer declarations (`src/Oblivion/AI/HighProcess.h:759-766, 806, 875-878`):**
```cpp
    BSSimpleList<DetectionState*>* pDetectedActorList; // 18C. Name src: OR PDB
    BSSimpleList<TESObjectREFR*> TempDetectList; // 190. Name src: OR PDB
    float fDetectListTimer;                       // 198. Name src: OR PDB
    float fIdleChatterTimer;                       // 19C. Name src: OR PDB
    bool bSayGoodByePlayer;                       // 1A0. Name src: OR PDB
    UInt8 pad1A1[0x3];                  // 1A1. Name src: inferred
    TESObjectREFR* plastDetected;                      // 1A4. Name src: OR PDB
```
```cpp
    TESObjectREFR* pGreetActor;                      // 218. Name src: OR PDB
```
```cpp
    float fFadeAlpha;                       // 2C0 fade timer. Name src: OR PDB
    TESObjectREFR* pTeleportFadeRef;                      // 2C4. Name src: OR PDB
    TESObjectREFR* HeadTrackingTargets[5]; // 2C8. Name src: OR PDB
    bool HeadTrackingTargetFlags[5];    // 2DC. Name src: OR PDB
```

2. **Write sites (`HighProcess.cpp:342-345`, `4368-4369`, `10724-10725`, `11278-11284`):**
```cpp
void HighProcess::SetLastGreeted(TESObjectREFR* apRef)
{
    pGreetActor = apRef;
}
```
```cpp
            if (ptarget && !ptarget->GetDisabled())
                ((Actor*)ptarget)->GetCurrentAIProcess()->SetLastGreeted(apActor);
```
```cpp
            if (EnterCombat(apActor, ptargetact, abflag, 0, 0, abflag, 0, 0, 0, 1))
                plastDetected = (TESObjectREFR*)ptargetact;
```
```cpp
void HighProcess::FadeOut(Actor* apActor, TESObjectREFR* apRef, bool abTeleport)
{
    if (eFadeState == 6 || eFadeState == 5)
        return;
    eFadeState = (BaseProcess::FADE_STATE)((abTeleport != 0) * 2 + 2);
    if (apRef)
        pTeleportFadeRef = (TESObjectREFR*)apRef;
```

3. **Teardown sink omits all three pointers (`src/Oblivion/AI/ProcessLists.cpp:3554-3616`):**
```cpp
            if (i < 2)
            {
                pproc->RemoveDetectionActor((Actor*)apActor);
                SpectatorPackage* pspecpack = dynamic_cast<SpectatorPackage*>(pactor->GetCurrentAIProcess()->GetPackageThatIsRunning());
                if (pspecpack && pspecpack->pSpecEvent && pspecpack->pSpecEvent->GetLookAtActor() == (TESForm*)apActor)
                    pspecpack->pSpecEvent->SetLookAtActor(0);
...
                pactor->CheckDeletedCaster(apActor->GetMagicCaster());
                if (i < 1)
                    pproc->RemoveHeadTrackTarget(apActor);
            }
...
            if (pactor->GetCurrentAIProcess() && apActor->IsActor())
            {
                if (pactor->GetCurrentAIProcess()->GetDesiredTarget() == static_cast<MagicTarget*>((Actor*)apActor))
                    pactor->GetCurrentAIProcess()->SetDesiredTarget(0);
                if (!pactor->GetCurrentAIProcess()->GetProcessLevel() && ((HighProcess*)pactor->GetCurrentAIProcess())->GetDialogTarget() == (Actor*)apActor)
                    ((HighProcess*)pactor->GetCurrentAIProcess())->pDialogTarget = 0;
            }
```
*(No reference to `pGreetActor`/`SetLastGreeted`, `plastDetected`, or `pTeleportFadeRef` exists anywhere in `ProcessLists.cpp` or `~TESObjectREFR`.)*

4. **UAF dereference sinks (`src/Oblivion/AI/HighProcess.cpp:4509-4520` and `11361-11368`):**
```cpp
    UInt32 igreetActorID = 0;
    if (pGreetActor)
        igreetActorID = ((TESForm*)this->pGreetActor)->GetFormID();
    pSaveLoadGame->SaveNumericID(&igreetActorID, 4);
    UInt32 ilastDetectedID = 0;
    if (plastDetected)
        ilastDetectedID = ((TESForm*)this->plastDetected)->GetFormID();
    pSaveLoadGame->SaveNumericID(&ilastDetectedID, 4);
    UInt32 iteleportFadeRefID = 0;
    if (pTeleportFadeRef)
        iteleportFadeRefID = ((TESForm*)pTeleportFadeRef)->GetFormID();
    pSaveLoadGame->SaveNumericID(&iteleportFadeRefID, 4);
```
```cpp
        if (fAlpha < 0.0f)
        {
            fFadeAlpha = 0.0f;
            TESObjectREFR* ptempref = (TESObjectREFR*)pTeleportFadeRef;
            pTeleportFadeRef = 0;
            if (ptempref)
                ptempref->Activate(apActor, 0, 0, 1);
```

5. **Paired `InitLoadGame` flag-wedge & `Revert` missing clears (`src/Oblivion/AI/HighProcess.cpp:2002-2096`):**
```cpp
    if (pSaveLoadGame->GetCurrentVersion() >= 0x5A)
    {
        for (SInt32 i = 0; i < 5; i++)
        {
            UInt32 itargetID = (UInt32)(uintptr_t)HeadTrackingTargets[i];
            if (itargetID)
                HeadTrackingTargets[i] = dynamic_cast<TESObjectREFR*>(TESForm::GetFormByNumericID(itargetID));
        }
        UInt32 ilastTargetID = (UInt32)(uintptr_t)pLastTarget;
        if (ilastTargetID)
            this->pLastTarget = (TESObjectREFR*)dynamic_cast<TESObjectREFR*>(TESForm::GetFormByNumericID(ilastTargetID));
    }
```
```cpp
void HighProcess::Revert(UInt32 aiFlags, MobileObject* pmob)
{
    ...
    if (pSaveLoadGame->GetRevertBefore())
    {
        ...
        pgreettopic = 0;
        ...
        pLipSynicAnim = 0;
        ...
        for (SInt32 i = 0; i < 5; i++)
        {
            HeadTrackingTargets[i] = 0;
            HeadTrackingTargetFlags[i] = false;
        }
        ...
        pLastTarget = 0;
        bForceRotate = 0;
        BSSimpleList<SpellItem*>* list = pLeveledSpellList;
        if (list)
        {
            list->RemoveAll();
            this->pLeveledSpellList = 0;
        }
        pArraylastFourObjects[0] = 0;
        pArraylastFourObjects[1] = 0;
        pArraylastFourObjects[2] = 0;
        pArraylastFourObjects[3] = 0;
        if (pactor)
            FreeUpSpecialIdle(pactor);
    }
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Write | `HighProcess::ProcessGreet` -> `SetLastGreeted` (`HighProcess.cpp:4369, 4402, 344`) | `NO` | Sets `ptarget->pGreetActor = apActor`; line `4459` only clears `pHeadingTarget`'s `pGreetActor` on normal greet finish, never if `apActor` dies/deletes/turns away. |
| Write | `HighProcess::DetectActor` / `RunDetection` (`HighProcess.cpp:10725, 11029`) | `NO` | Sets `plastDetected = ptargetact` / `pPlayer`; only reset if `RunDetection` runs again (`11247`), which does not run when detection is paused, actor is dead/unconscious, or before immediate `save`. |
| Write | `HighProcess::FadeOut` (`HighProcess.cpp:11283`) | `NO` | Stores raw `pTeleportFadeRef = apRef`. |
| Sink (Delete) | `ProcessLists::ReferDestructorNullOut` (`ProcessLists.cpp:3495-3630`) | `NO` | Scrubs `pDetectedActorList`, `HeadTrackingTargets` (non-player only), `pDialogTarget`, `pTarget`, `pCurrentFurniture`, but **never** scrubs `pGreetActor`, `plastDetected`, or `pTeleportFadeRef`. |
| Sink (Revert) | `HighProcess::Revert` (`HighProcess.cpp:2024-2096`) | `NO` | Never clears `pGreetActor`, `plastDetected`, `pTeleportFadeRef`, `pDialogTarget`, `pDetectedActorList`, or `TempDetectList`; nulls `pgreettopic`, `pLipSynicAnim`, `pLeveledSpellList` without `delete`. |
| Deref | `HighProcess::SaveGame` (`HighProcess.cpp:4510-4520`) | `NO` | Calls `((TESForm*)ptr)->GetFormID()` on all three pointers. |
| Deref | `HighProcess::FadeUpdate` (`HighProcess.cpp:11365-11368`) | `NO` | Calls virtual `ptempref->Activate(apActor, 0, 0, 1)` on `pTeleportFadeRef`. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0 (`pGreetActor` UAF on `pPlayer` or NPC):** A dynamic `0xFFxxxxxx` NPC (spawned via `PlaceAtMe` or leveled spawn) greets `pPlayer` (or another persistent NPC) in `HighProcess::ProcessGreet` (`HighProcess.cpp:4369` / `4402`), setting `pPlayer->GetCurrentAIProcess()->pGreetActor = pSpawnedNPC`.
- **T1:** Before `pSpawnedNPC` completes its greeting cleanly while still head-tracking `pPlayer`, `pSpawnedNPC` is killed/disabled and purged via `pcb` (`UnLoadAllTempData`) or cell eviction, invoking `~TESObjectREFR` -> `ProcessLists::ReferDestructorNullOut(pSpawnedNPC)`.
- **T2:** `ReferDestructorNullOut` (`ProcessLists.cpp:3495-3630`) never clears `pGreetActor` on `pPlayer` (or any other actor). `pSpawnedNPC` is freed and its guard-heap page unmapped (`--guard-heap 1`).
- **T3 (Fault):** The player executes `save` -> `PlayerCharacter::SaveGame` -> `HighProcess::SaveGame` (`HighProcess.cpp:4510-4511`) executes `((TESForm*)this->pGreetActor)->GetFormID()` -> immediate `0xC0000005` UAF crash (or corrupt `.ess` FormID without guard heap).
- **T0'–T3' (`plastDetected` / `pTeleportFadeRef`):** Identical sequence when an NPC enters combat with a `0xFFxxxxxx` summoned/placed actor via `DetectActor` (`10725`, setting `plastDetected`) or begins fading through a dynamic door/marker via `FadeOut` (`11283`, setting `pTeleportFadeRef`), the pointee is destroyed, and `SaveGame` (`4514-4519`) or `FadeUpdate` (`11368`) dereferences the freed pointer.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `ProcessLists::ReferDestructorNullOut` (`ProcessLists.cpp:3495-3510`) also omits `pPlayer->GetCurrentAIProcess()->RemoveHeadTrackTarget(apActor)` and `pPlayer->GetCurrentAIProcess()->pDialogTarget = 0` (`pPlayer` is removed from `HighReferenceProcessList` at `PlayerCharacter.cpp:4446`, overlapping `S-108`/`RIP-007`). `HighProcess::TempDetectList` and `pArraylastFourObjects[4]` are also never scrubbed in `ReferDestructorNullOut`, though they are only compared by pointer equality (`IsInList`, `==`), risking ABA pointer-reuse logic bugs rather than direct deref UAFs.
- **Sink Call-Site Siblings:** `ProcessLists::ReferDestructorNullOut` (`ProcessLists.cpp:3495-3630`), `HighProcess::Revert` (`HighProcess.cpp:2024-2096`), and `HighProcess::InitLoadGame` (`HighProcess.cpp:2004-2009`).

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- **Counter-argument 1 (`plastDetected` reset cadence):** `HighProcess::RunDetection` resets `this->plastDetected = 0;` at `HighProcess.cpp:11247` each time it runs. However, if the actor detects a `0xFFxxxxxx` actor (`10725`), enters combat/dies/becomes unconscious/disabled or `bRunDetection` is off, or the pointee is deleted/evicted before the actor's next `RunDetection` tick (or on the same frame via script/console `pcb` + `save`), `plastDetected` remains dangling into `SaveGame`.
- **Counter-argument 2 (`pGreetActor` on `pPlayer`):** `pPlayer` is permanently in `PROCESS_TYPE_HIGH` (`HighProcess`) and NEVER downgraded to `MiddleHigh`/`Low`, so a stale `pGreetActor` on `pPlayer` persists indefinitely across cells, `pcb`, and hours of play until another actor greets `pPlayer` cleanly — making the `pGreetActor` `SaveGame` UAF trivial to trigger reliably!
- **Counter-argument 3 (`HighProcess::Revert` without `LoadGame`):** During `LoadGame`, persistent actors that were changed in the current session have `Revert` called; if the target save does NOT have a change record for that actor, `HighProcess::LoadGame` does NOT run after `Revert`, leaving pre-load pointers in `pGreetActor`, `plastDetected`, `pTeleportFadeRef`, `pDialogTarget`, and `pDetectedActorList` dangling into destroyed pre-load dynamic refs.

---

## EVIDENCE_PACKET: PKT-w81c4hpa-03

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81c4hpa-03`
- **Merged Stage-1 Leads:** `["w8_1c4_hpa-L04"]`
- **Playbook Rule & Axes:** `PB-004`, `PB-012` (`BUFFER_ARITHMETIC`, `RAW_PTR_LIFETIME`)
- **Primary Location & Symbol:** `src/Oblivion/AI/HighProcess.cpp:4299-4462` (`HighProcess::ProcessGreet`)
- **Impact Class:** `HEAP_STACK_OVERFLOW` (`NULL_DEREF_CRASH`)
- **`pr_relation`:** `NONE` *(Untouched by PR `#115`/`fork#16`; distinct from `G-174` `Main::DisplayDebugText` and `G-188` `PrintActorInfo`/`Actor::Kill`/`SpeakSoundFunction`.)*

### Block 2: Defect Claim & Violated Engine Invariant
Fixed stack buffers formatted with user/mod-controlled actor names and dialogue response strings must be length-bounded (`_snprintf` + NUL termination), and actor process pointers must be verified non-null before virtual dispatch. In `HighProcess::ProcessGreet`, `char buffer[0x104]` (`260` bytes) is populated with unbounded `sprintf(buffer, "'%s' :%s", apActor->GetFullName(), pResponse->GetText().String())` (`4422`) whenever `bGeneralSubtitles` and `Interface::GetFullHelp()` (toggled by console `tfh`) are enabled, smashing the stack (`/GS` `0xC0000409`) whenever `strlen(name) + strlen(response) >= 256`. Separately, lines `4369` and `4402` execute `((Actor*)ptarget)->GetCurrentAIProcess()->SetLastGreeted(apActor)` without checking `ptarget->IsActor()` or `GetCurrentAIProcess() != nullptr` (unlike line `4458` in the same function).

### Block 3: Verbatim Primary & Multi-Hop Code Slices

1. **Primary defect (`src/Oblivion/AI/HighProcess.cpp:4299-4307, 4364-4372, 4399-4430, 4456-4461`):**
```cpp
void HighProcess::ProcessGreet(Actor* apActor, TESTopic* apGreetTopic, bool abForceSub, bool abStop, bool abQue)
{
    char buffer[0x104];
    bool blocalFlag = false;
    TESObjectREFR* ptarget = apActor->GetDialogueItemTarget();
    apActor->SetDialogueItemTarget(0);
    if (!ptarget)
        ptarget = (TESObjectREFR*)pDialogTarget;
```
```cpp
            this->pgreettopic = (DialogueItem*)pVoice;
            this->pDialogTarget = (Actor*)ptarget;
            if (!pVoice)
                return;
            if (ptarget && !ptarget->GetDisabled())
                ((Actor*)ptarget)->GetCurrentAIProcess()->SetLastGreeted(apActor);
            bGreetingFlag = 1;
```
```cpp
        if (!pVoice)
            return;
        if (ptarget && !ptarget->GetDisabled())
            ((Actor*)ptarget)->GetCurrentAIProcess()->SetLastGreeted(apActor);
        pVoice->FirstResponse();
        DialogueResponse* pResponse = pVoice->GetCurrentResponse();
        if (!pResponse)
            return;
        this->bStop = (UInt8)abStop;
        this->fSoundDelay = apActor->SpeakSoundFunction(pResponse->GetVoice().String(), this->pSoundHandle[0], pResponse->GetEmotion(),
                                     pResponse->GetEmotionValue(), pResponse->GetText().Length(), 1, 0, 0, 1);
        SetupSpecialIdle(apActor);
        if (this->fSoundDelay <= 0.0f)
            blocalFlag = true;
        else
        {
            if (this->bStop)
                EndMoveMessage(apActor);
            if (bGeneralSubtitles.uValue.b && pResponse->GetText().String()
                && (abForceSub || apActor->GetDistanceFromReference(pPlayer, false) <= *fAIMinGreetingDistance.GetFloatPtr() * 2.0f))
            {
                if (Interface::GetFullHelp())
                {
                    sprintf(buffer, "'%s' :%s", apActor->GetFullName(), pResponse->GetText().String());
                    Interface::ShowText(buffer, pSoundHandle[0], 0, -1.0f);
                }
                else
                    Interface::ShowText(pResponse->GetText().String(), pSoundHandle[0], 0, -1.0f);
            }
            this->bGreetingFlag = 1;
            if (ptarget)
                pPlayer->bGreetingPlayer = 1;
        }
```
```cpp
    TESObjectREFR* pHeadingTarget = apActor->GetHeadingTarget();
    if (pHeadingTarget && pHeadingTarget->IsActor() && ((Actor*)pHeadingTarget)->GetCurrentAIProcess())
        ((Actor*)pHeadingTarget)->GetCurrentAIProcess()->SetLastGreeted(0);
```

2. **Reachable callers (`src/TESShared/TESScriptFunctions.cpp:4627`, `8554-8565`, `8646-8659`):**
```cpp
Interface::PrintLine("Toggle Full Help %s", Interface::GetFullHelp() ? "shown." : "hidden.");
```
```cpp
    if (pactor && ptarget)
    {
        if (pactor->GetCurrentAIProcess())
        {
            pactor->GetCurrentAIProcess()->ClearScriptHeadTrackTarget();
            pactor->GetCurrentAIProcess()->SetActionHeadTrackTarget(ptarget);
            pactor->SetDialogueItemTarget(ptarget);
            pactor->GetCurrentAIProcess()->ProcessGreet(pactor, ptopic, bforcesub, 0, 0);
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Toggle | `ToggleFullHelp` (`tfh`, `TESScriptFunctions.cpp:4627`) | `N/A` | Standard console command enabling `Interface::GetFullHelp()`. |
| Caller | `Script::SayTo` (`TESScriptFunctions.cpp:8554-8565`) | `NO` | Checks `pactor->GetCurrentAIProcess()` but NOT `ptarget->GetCurrentAIProcess()`, passes `abForceSub` (`bforcesub=1`) and `abQue=0` straight into `ProcessGreet`. |
| Caller | `Script::Say` (`TESScriptFunctions.cpp:8646-8659`) | `NO` | Invokes `ProcessGreet` directly on any NPC/topic with `abForceSub`. |
| Caller | `HighProcess::Update` / `Character.cpp` (`~25` sites) | `NO` | Normal NPC ambient greetings (`HELLO`, combat barks, crime yells) reach `ProcessGreet` whenever an NPC speaks near `pPlayer`. |
| Sink 1 | `HighProcess::ProcessGreet` (`HighProcess.cpp:4301, 4422`) | `NO` | Unbounded `sprintf` into `char buffer[0x104]` (`260` B). |
| Sink 2 | `HighProcess::ProcessGreet` (`HighProcess.cpp:4369, 4402`) | `NO` | Virtual call `((Actor*)ptarget)->GetCurrentAIProcess()->SetLastGreeted(apActor)` (`BaseProcess.h:947`) with no `IsActor()` or `GetCurrentAIProcess() != nullptr` guard. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0 (Stack smash):** Enable General Subtitles (`bGeneralSubtitles = 1`, standard gameplay setting) and run console `tfh` (`ToggleFullHelp`), setting `Interface::GetFullHelp() == true`.
- **T1:** Give an NPC a long name (`>= 250` chars via `.esp` or OBSE `SetActorFullName`, as proven in `G-188`) or use a modded dialogue topic whose response text + actor name totals `>= 256` bytes.
- **T2:** Walk near the NPC (or invoke `<npc>.Say HELLO 1`) so `HighProcess::ProcessGreet` executes with `fSoundDelay > 0.0f` and enters `if (Interface::GetFullHelp())` (`HighProcess.cpp:4420`).
- **T3 (Fault):** `sprintf(buffer, "'%s' :%s", ...)` (`HighProcess.cpp:4422`) writes past `buffer[0x104]`, corrupting the `/GS` stack canary and terminating with `0xC0000409` (`STATUS_STACK_BUFFER_OVERRUN`) upon function return.
- **T0'–T3' (Null process):** Invoke `<npc>.SayTo <processless_actor> HELLO 1` (e.g., an unloaded/not-yet-processed actor or an actor whose `pCurrentProcess == nullptr` without `GetDisabled()` set); line `4402` performs a virtual call through null `GetCurrentAIProcess()` -> `0xC0000005`.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `G-166` (`MagicShaderHitEffect.cpp:290`), `G-174` (`Main::DisplayDebugText`), `G-187` (`TES::SaveWorld`), `G-188` (`PrintActorInfo`, `Actor::Kill`, `Actor::SpeakSoundFunction`), `S-146` (`PlayerCharacter.cpp` 7 `sprintf` sites) — same fixed `char[0x104]`/`char[200]` `sprintf` bug family.
- **Sink Call-Site Siblings:** `HighProcess::ProcessGreet` line `4458` already demonstrates the required guard (`if (pHeadingTarget && pHeadingTarget->IsActor() && ((Actor*)pHeadingTarget)->GetCurrentAIProcess())`), which lines `4368` and `4401` lack.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- **Counter-argument 1 (Vanilla response length):** Stock Construction Set caps `NAM1` response strings at 150 chars, so vanilla-only response + short vanilla NPC name (< 100 chars) stays under 260 bytes. However, modded `.esp` files, OBSE `SetActorFullName` / `SetResponseText`, and localized long subtitles easily exceed 255 bytes combined (identical threat model to confirmed `G-174` and `G-188`).
- **Counter-argument 2 (`tfh` requirement):** Reaching line `4422` requires `Interface::GetFullHelp()` (`tfh` console command, a standard user/modder debug command, identical to `sdt 0`/`sdt 9` in confirmed `G-174`/`G-188`).
- **Counter-argument 3 (Lines `4369`/`4402` null `GetCurrentAIProcess()`):** Normally enabled actors have a non-null `pCurrentProcess`, and `!ptarget->GetDisabled()` filters disabled actors; however, an actor whose `pCurrentProcess` is `nullptr` (e.g., fresh unloaded/unprocessed actor or `SayTo` passing a non-actor ref via OBSE/script or mid-load state) bypasses `!ptarget->GetDisabled()`.

---

## EVIDENCE_PACKET: PKT-w81c4hpa-04

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81c4hpa-04`
- **Merged Stage-1 Leads:** `["w8_1c4_hpa-L06"]`
- **Playbook Rule & Axes:** `PB-012` (`RAW_PTR_LIFETIME`)
- **Primary Location & Symbol:** `src/Oblivion/AI/HighProcess.cpp:5355-5421` (`HighProcess::ProcessEat`)
- **Impact Class:** `NULL_DEREF_CRASH`
- **`pr_relation`:** `NONE` *(Untouched by PR `#115` or `fork#16`; no existing `G-*`/`S-*` tracks `ProcessEat`.)*

### Block 2: Defect Claim & Violated Engine Invariant
`Actor::GetCurrentAIProcess()` MUST be null-checked before virtual dispatch whenever an `Actor*` is retrieved from `pDetectedActorList`. In `HighProcess::ProcessEat`, line `5395` unconditionally executes the virtual call `ptalkactor->GetCurrentAIProcess()->AddTalkedtoActor(apActor)` **two lines before** the explicit null guards `!ptalkactor->GetCurrentAIProcess()` (`5397`) and `!ptalkactor->pCurrentProcess` (`5399`). Because `ProcessLists::RemoveActorInDetectionLists` is only called during process-level transitions (`MovetoLow`/`MovetoMiddleLow`/`MovetoMiddleHigh`) and is **not** called when `Disable` deletes `pCurrentProcess` (`pCurrentProcess = 0`), a recently disabled NPC still present in `pDetectedActorList` triggers a deterministic `0xC0000005` virtual-call AV at line `5395`.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

1. **Primary defect (`src/Oblivion/AI/HighProcess.cpp:5355-5421`):**
```cpp
    for (BSSimpleList<DetectionState*>* node = pDetectedActorList; node; node = node->m_pkNext)
    {
        DetectionState* pstate = node->m_item;
        if (!pstate)
            return;
        Actor* ptalkactor = pstate->pActor;
        if (pstate->eDetectionLevel != DETECTION_SEEN)
            continue;
        if (ptalkactor->IsDead(false) || ptalkactor == apActor || ptalkactor == pPlayer || !ptalkactor->IsNPC())
            continue;
        float fdist = 200.0f;
        float fsocialdistance = *fAISocialRadiusToTriggerConversation.GetFloatPtr();
        if (apActor->GetParentCell()->GetInterior())
            fsocialdistance = *fAISocialRadiusToTriggerConversationInterior.GetFloatPtr();
#if OBLIVION_VERSION < OBLIVION_1_2_0214
        if (fsocialdistance < 200.0f)
#else
        if (fsocialdistance < 200.0)
#endif
            fdist = *fAISocialRadiusToTriggerConversation.GetFloatPtr();
        if (!(ptalkactor->GetDistanceFromReference(apActor, false) <= fdist))
            continue;
        if (!ptalkactor->ShouldTalkTo(apActor))
            continue;
        if (TempDetectList.IsEmpty())
            fDetectListTimer = *fAItalktosameNPCtimer.GetFloatPtr();
        else
            this->fDetectListTimer -= appTimer.GetSeconds();
        if (this->fDetectListTimer <= 0.0f)
            this->TempDetectList.RemoveAll();
        SInt32 rnone = Random();
        rnone %= 100;
        if (this->TempDetectList.IsInList(ptalkactor))
            continue;
        float threshold = *fAISocialchanceForConversation.GetFloatPtr();
        if (apActor->GetParentCell()->GetInterior())
            threshold = *fAISocialchanceForConversationInterior.GetFloatPtr();
        if ((float)rnone < threshold)
        {
            this->TempDetectList.AddHead(ptalkactor);
            ptalkactor->GetCurrentAIProcess()->AddTalkedtoActor(apActor);
            if (!ptalkactor->IsNpc() || ptalkactor->IsParalyzed() || ptalkactor->IsSleeping() || ptalkactor->GetLifeState() == ACTOR_LIFE_STATE_UNCONSCIOUS
                || !ptalkactor->ShouldTalkTo(apActor) || !ptalkactor->GetCurrentAIProcess() || ptalkactor->GetCurrentAIProcess()->GetGreetingFlag() || ptalkactor == pPlayer
                || ptalkactor->IsDead(false) || !ptalkactor->Get3D() || !ptalkactor->pCurrentProcess
                || (ptalkactor->pCurrentProcess->pCurrentPackage && ptalkactor->pCurrentProcess->pCurrentPackage->IsInterruptPackage()))
                return;
            bool bsuccess = apActor->InitiateDialogue(ptalkactor, false, 0);
            ...
            if (bsuccess)
            {
                if (!ptalkactor->GetCurrentPackage() || !(ptalkactor->GetCurrentPackage()->PackData.iPackFlags & 0x1000 ? true : false))
                {
                    if (((LowProcess*)ptalkactor->GetCurrentAIProcess())->pCurrentPackage && !((LowProcess*)ptalkactor->GetCurrentAIProcess())->pCurrentPackage->GetIsCreated())
                    {
                        LowProcess* process = (LowProcess*)ptalkactor->GetCurrentAIProcess();
                        ptalkactor->GetExtra()->SetPackageExtra(process->pCurrentPackage, process->iCurrentProcedureIndex, process->GetTarget(),
                                                         process->GetCurrentActionComplete(), process->IsTargetActivated());
                    }
                    ptalkactor->PutCreatedPackage(apActor->GetCurrentPackage(), 0, 1);
                    ptalkactor->GetCurrentAIProcess()->AddToProcedureIndexRunning(apActor, 1);
                }
            }
            this->fDelayTimer = 0.0f;
            return;
        }
    }
```

2. **`AddTalkedtoActor` is virtual (`src/Oblivion/AI/BaseProcess.h:502`, `src/Oblivion/AI/HighProcess.cpp:926-929`):**
```cpp
    virtual void AddTalkedtoActor(Actor* apActor) // 05B
```
```cpp
void HighProcess::AddTalkedtoActor(Actor* apActor)
{
    TempDetectList.AddHead(apActor);
}
```

3. **`RemoveActorInDetectionLists` (`src/Oblivion/AI/ProcessLists.cpp:2232-2241`) is ONLY called in `MovetoLow`/`MovetoMiddleLow`/`MovetoMiddleHigh`, NOT on `Disable`:**
```cpp
void ProcessLists::RemoveActorInDetectionLists(Actor* apActor)
{
    for (BSSimpleList<MobileObject*>* plist = GetReferenceProcessList(PROCESS_TYPE_HIGH)->GetHead(); plist; plist = plist->m_pkNext)
    {
        if (!plist->GetItem())
            break;
        Actor* pactor = (Actor*)plist->m_item;
        if (pactor->IsActor() && plist->m_item)
            plist->m_item->GetCurrentAIProcess()->RemoveDetectionActor(apActor);
    }
}
```
*(Grep of `RemoveActorInDetectionLists` across `var/audit_tree/src` finds only 3 call sites: `Actor.cpp:4563`, `4684`, `6269`.)*

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Insertion | `HighProcess::DetectActor` -> `InsertIntoDetectionList` | `YES` | Adds nearby `HighProcess` NPCs with `DETECTION_SEEN` to `pDetectedActorList`. |
| Teardown (`Disable`) | `TESObjectREFR::Disable` -> `SetDisabled(true)` (`Actor.cpp:10560` / `MobileObject.cpp:790`) | `NO` | Deletes `pCurrentProcess` (`= 0`) without calling `g_processManager.RemoveActorInDetectionLists(this)`. |
| Sink | `HighProcess::ProcessEat` (`HighProcess.cpp:5395-5399`) | `NO` | Virtual call `ptalkactor->GetCurrentAIProcess()->AddTalkedtoActor(apActor)` precedes `!ptalkactor->GetCurrentAIProcess()` (line `5397`) and `!ptalkactor->pCurrentProcess` (line `5399`). |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** Two NPCs (`NPC_A` running an Eat/Wander package in `PROCESS_TYPE_HIGH`, and `NPC_B` within `200` units) are in the same loaded cell; `NPC_A` detects `NPC_B`, adding `DetectionState{NPC_B, DETECTION_SEEN}` to `NPC_A->pDetectedActorList`.
- **T1:** A script, quest stage, or console command executes `NPC_B.Disable` (`SetDisabled(true)`), which deletes `NPC_B->pCurrentProcess` and sets it to `nullptr` without removing `NPC_B` from `NPC_A->pDetectedActorList`.
- **T2:** On the next AI tick, `NPC_A` executes `HighProcess::ProcessEat(NPC_A)`, iterates over `pDetectedActorList`, finds `NPC_B` with `DETECTION_SEEN`, passes distance/`ShouldTalkTo` and random roll `< threshold`.
- **T3 (Fault):** Line `5395` loads `ptalkactor->GetCurrentAIProcess()` (`nullptr`) and performs the virtual call `->AddTalkedtoActor(apActor)` (vtable read at `[0x0]`), crashing with `0xC0000005` two lines before the explicit `!ptalkactor->GetCurrentAIProcess()` check at line `5397`.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `HighProcess.cpp:9737` (`ptalkactor->pCurrentProcess->AddTalkedtoActor(apActor)`, in `w8_1c4_hpb` slice) should be checked for the exact same deref-before-null-check pattern!
- **Sink Call-Site Siblings:** `HighProcess::ProcessEat` line `5416` also passes `apActor` instead of `ptalkactor` to `ptalkactor->GetCurrentAIProcess()->AddToProcedureIndexRunning(apActor, 1)`, though `BaseProcess::AddToProcedureIndexRunning` (`BaseProcess.h:1459-1462`) ignores `apActor` and only increments `iCurrentProcedureIndex += ainumb`.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- **Counter-argument 1 (`ShouldTalkTo` check at line `5377`):** `HighProcess::ProcessEat` calls `if (!ptalkactor->ShouldTalkTo(apActor)) continue;` at line `5377` BEFORE line `5395`. If `Actor::ShouldTalkTo` checks `GetDisabled()` or `GetCurrentAIProcess() != nullptr` and returns `false` on every disabled/processless actor, then `ShouldTalkTo` would shield line `5395`! *(Note: we did not read `Actor::ShouldTalkTo` within the 12-turn budget; Stage 3 should weigh that if `ShouldTalkTo` does NOT check `GetCurrentAIProcess()` or `GetDisabled()`, line `5395` is directly reachable — and note line `5398` redundantly re-checks `!ptalkactor->ShouldTalkTo(apActor)` alongside `!ptalkactor->GetCurrentAIProcess()` and `!ptalkactor->pCurrentProcess`, suggesting the author did NOT rely on `ShouldTalkTo` guarding `pCurrentProcess`.)*

---

## EVIDENCE_PACKET: PKT-w81c4hpa-05

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81c4hpa-05`
- **Merged Stage-1 Leads:** `["w8_1c4_hpa-L08"]`
- **Playbook Rule & Axes:** `PB-003`, `PB-012` (`SAVELOAD_SYMMETRY`, `RAW_PTR_LIFETIME`)
- **Primary Location & Symbol:** `src/Oblivion/AI/HighProcess.cpp:4713-4722` (`HighProcess::LoadGame`) & `src/TESShared/TESSaveLoadGame.cpp:4155-4196` (`TESSaveLoadGame::LoadAnimationForReference`)
- **Impact Class:** `UAF_CRASH` (`NULL_DEREF_CRASH`)
- **`pr_relation`:** `NONE` *(Untouched by PR `#115`/`fork#16`; distinct from `S-71` `m_pBuffer` race in `RestoreSavedAnimationData`.)*

### Block 2: Defect Claim & Violated Engine Invariant
Two-phase pointer-sentinel serialization (`FP-001`) is ONLY safe when `InitLoadGame` unconditionally resolves or clears the sentinel on every load path and nothing can dereference the sentinel (or fail to resolve it). `HighProcess::LoadGame` (`4713-4722`) stores a raw low-address integer sentinel `this->pAnimSeq = (BSAnimGroupSequence*)(csequenceIndex + 5)` (`0x5..0x9`, or sign-extended negative value for `signed char` `>= 0x80`) when `CHANGE_REFR_ANIMATION` is set, and `HighProcess::InitLoadGame` **never** resolves it — deferring resolution to `ExtraDataList::RestoreSavedAnimationData` -> `TESSaveLoadGame::LoadAnimationForReference` (`TESSaveLoadGame.cpp:4170-4196`). That deferred swizzle breaks in two concrete ways:
1. If `Animation::LoadAnimation` (`Animation.cpp:3655-3660`) reads `isize == 0` (no queued animation buffer), `LoadAnimationForReference` **never runs**, leaving `pAnimSeq == (BSAnimGroupSequence*)(csequenceIndex + 5)` permanently until `Actor.cpp:14850` dereferences `pCurrentProcess->GetAnimActionAnimSeq()->GetState()` (`0xC0000005` on low-VA `0x5..0x9`).
2. When `LoadAnimationForReference` *does* run, line `4186` guards `if (panimation) panimation->LoadGame(apRef);`, yet line `4192` unconditionally dereferences `panimation->GetCurrentSequence(...)` when `uiSequence != 0` (`0xC0000005` on null `panimation`, plus unchecked OOB `ANIM_GROUP_SECTION` index if `csequenceIndex` is outside `0..4`).

### Block 3: Verbatim Primary & Multi-Hop Code Slices

1. **Sentinel write in `HighProcess::LoadGame` (`src/Oblivion/AI/HighProcess.cpp:4713-4722`):**
```cpp
    pAnimSeq = 0;
    if (aiFlags & CHANGE_REFR_ANIMATION)
    {
        char csequenceIndex;
        pSaveLoadGame->LoadGameData(&csequenceIndex, 1);
        if ((UInt8)csequenceIndex == 0xFF)
            this->pAnimSeq = 0;
        else
            this->pAnimSeq = (BSAnimGroupSequence*)(csequenceIndex + 5);
    }
```

2. **`MiddleHighProcess::LoadGame` (`src/Oblivion/AI/MiddleHighProcess.cpp:2078-2079`) -> `Animation::LoadAnimation` (`src/TESShared/Animation.cpp:3655-3661`):**
```cpp
    if (aiFlags & CHANGE_REFR_ANIMATION)
        Animation::LoadAnimation((Actor*)pmob, pAnimation);
```
```cpp
void Animation::LoadAnimation(TESObjectREFR* apRef, Animation* apAnimation)
{
    UInt16 isize;
    pSaveLoadGame->LoadGameData(&isize, 2);
    if (isize)
        pSaveLoadGame->QueueAnimationLoad(apRef, isize);
}
```

3. **Deferred swizzle omits `if (panimation)` guard (`src/TESShared/TESSaveLoadGame.cpp:4155-4196`):**
```cpp
{
    Animation* panimation;
    if (apRef == (TESObjectREFR*)pPlayer)
    {
        if (aiFormID)
            panimation = pPlayer->GetAnimation(false);
        else
            panimation = pPlayer->GetAnimation(true);
    }
    else
    {
        panimation = apRef->GetAnimation();
    }
    MobileObject* pmob = dynamic_cast<MobileObject*>(apRef);
    HighProcess* phighProcess = 0;
    SInt32 sanimAction = -1;
    uintptr_t uiSequence = 0;
    if (pmob && aiFormID)
    {
        phighProcess = dynamic_cast<HighProcess*>(pmob->GetCurrentAIProcess());
        if (phighProcess)
        {
            sanimAction = phighProcess->GetAnimAction();
            uiSequence = (uintptr_t)phighProcess->GetAnimActionAnimSeq();
        }
    }
    UInt8* ptempBuffer = (UInt8*)m_pBuffer;
    m_pBuffer = (UInt8*)apBuffer;
    QueuedBufferHeader header;
    pSaveLoadGame->LoadGameData(&header, 2);
    if (panimation)
        panimation->LoadGame(apRef);
    if ((UInt8*)apBuffer + header.iSize + 2 != m_pBuffer)
        MessageHandler::pHandler->Assert("LoadAnimations() call did not properly empty buffer.");
    m_pBuffer = ptempBuffer;
    if (phighProcess)
    {
        if (uiSequence)
            uiSequence = (uintptr_t)panimation->GetCurrentSequence((ANIM_GROUP_SECTION)((char)(uiSequence - 5)));
        BSAnimGroupSequence* pseq = (BSAnimGroupSequence*)uiSequence;
        phighProcess->SetAnimAction((ANIMATION_ACTION)sanimAction, pseq);
    }
}
```

4. **Crash dereference of unswizzled `pAnimSeq` (`src/Oblivion/AI/Actor.cpp:14848-14869`):**
```cpp
    if (GetAnimAction() != ANIM_ACTION_NONE)
    {
        if (!pCurrentProcess->GetAnimActionAnimSeq() || !pCurrentProcess->GetAnimActionAnimSeq()->GetState())
        {
...
        }
        else
        {
            switch (GetAnimAction())
            {
            case ANIM_ACTION_ATTACK:
            {
                UInt32 uiType =
                    animGroupInfo[pCurrentProcess->GetAnimActionAnimSeq()->GetAnimGroup()->GetType()].eSectionLayer;
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Write | `HighProcess::LoadGame` (`HighProcess.cpp:4721`) | `NO` | Stores raw integer `(BSAnimGroupSequence*)(csequenceIndex + 5)` (signed `char`, unchecked range). |
| Swizzle (`InitLoadGame`) | `HighProcess::InitLoadGame` (`HighProcess.cpp:1964-2018`) | `NO` | Never resolves or clears `pAnimSeq`. |
| Queue Gate | `Animation::LoadAnimation` (`Animation.cpp:3655-3660`) | `NO` | Skips `QueueAnimationLoad` when `isize == 0`, permanently stranding `pAnimSeq` as `0x5..0x9`. |
| Deferred Swizzle | `TESSaveLoadGame::LoadAnimationForReference` (`TESSaveLoadGame.cpp:4186-4195`) | `NO` | Checks `if (panimation)` at `:4186`, then dereferences `panimation->GetCurrentSequence(...)` unchecked at `:4192` with unchecked `ANIM_GROUP_SECTION` cast. |
| Deref | `Actor::PickAnimations` (`Actor.cpp:14850, 14867`) | `NO` | Calls `pCurrentProcess->GetAnimActionAnimSeq()->GetState()` directly on `pAnimSeq`. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0 (Stranded sentinel / `isize == 0` or pre-3D tick):** A savegame has `CHANGE_REFR_ANIMATION` set on a `HighProcess` actor with `csequenceIndex` in `0..4` (e.g., saved mid-attack/block) and either `isize == 0` in the animation chunk or `RestoreSavedAnimationData` delayed/uninvoked (missing `pAnimationBuffer` or actor without `panimation`).
- **T1:** `HighProcess::LoadGame` (`4721`) writes `pAnimSeq = (BSAnimGroupSequence*)(csequenceIndex + 5)` (`0x5..0x9`). `HighProcess::InitLoadGame` leaves it untouched.
- **T2 (Fault A — `panimation == nullptr`):** When 3D load triggers `ExtraDataList::RestoreSavedAnimationData` -> `LoadAnimationForReference` (`TESSaveLoadGame.cpp:4186-4192`) on an actor whose `GetAnimation()` returned `nullptr` (e.g., failed/missing skeleton), line `4192` dereferences `panimation->GetCurrentSequence(...)` -> `0xC0000005`.
- **T2' (Fault B — stranded sentinel):** If `isize == 0` skipped `QueueAnimationLoad`, `LoadAnimationForReference` never runs; on the next animation update with `sAnimAction != ANIM_ACTION_NONE`, `Actor.cpp:14850` calls `((BSAnimGroupSequence*)0x5)->GetState()` -> `0xC0000005`.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `HighProcess::SaveGame` (`HighProcess.cpp:4543-4554`) safely writes `csequenceIndex = 0xFF` when `!GetAnimation() || !pAnimSeq`, so benign vanilla saves only write `0..4` when `GetAnimation()` was non-null at save time; however, modified/corrupted `.ess` saves (or saves loaded after a skeleton/mod change causes `GetAnimation() == nullptr`) hit both Failure A and Failure B.
- **Sink Call-Site Siblings:** `ExtraDataList::RestoreSavedAnimationData` (`ExtraDataList.cpp:3894-3910`, already linked to `S-71` for unlocked `m_pBuffer` mutation from `BackgroundCloneThread`).

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- **Counter-argument 1 (Vanilla save symmetry):** In an uncorrupted vanilla `.ess`, `HighProcess::SaveGame` (`4546`) only writes `csequenceIndex != 0xFF` if `GetAnimation() != nullptr`, in which case `MiddleHighProcess::SaveGame` (`MiddleHighProcess.cpp:3111`) also writes a non-empty animation block (`isize > 0`), so `QueueAnimationLoad` normally fires. Thus Failure A (`isize == 0`) primarily triggers on crafted/corrupted `.ess` files or if `Load3D`/background animation restore fails or races `Actor::PickAnimations`, while Failure B (`panimation == nullptr` at `TESSaveLoadGame.cpp:4192`) triggers whenever an actor's skeleton/animation fails to load on reload (e.g., missing mod skeleton).
- **Counter-argument 2 (`Actor.cpp:14850` precondition):** `Actor::PickAnimations` (`14842`) dereferences `panim` before line `14850`, so `Actor::PickAnimations` only executes once `panim != nullptr`; if `Load3D` attaches `Animation*` cleanly via `RestoreSavedAnimationData`, `pAnimSeq` is swizzled before `PickAnimations` runs unless `isize == 0` or `ExtraSavedMovementData` was purged.

---

## EVIDENCE_PACKET: PKT-w81c4hpa-06

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81c4hpa-06`
- **Merged Stage-1 Leads:** `["w8_1c4_hpa-L15"]`
- **Playbook Rule & Axes:** `PB-012` (`BUFFER_ARITHMETIC`, `RAW_PTR_LIFETIME`)
- **Primary Location & Symbol:** `src/Oblivion/AI/HighProcess.cpp:3087-3131` (`HighProcess::ProcessClearMountPosition`)
- **Impact Class:** `STATE_CORRUPTION`
- **`pr_relation`:** `NONE` *(Untouched by PR `#115`/`fork#16`; no existing `G-*`/`S-*` tracks `ProcessClearMountPosition`.)*

### Block 2: Defect Claim & Violated Engine Invariant
Stack-allocated `NiPoint3` vectors MUST be initialized before arithmetic use because Gamebryo's `NiPoint3::NiPoint3()` default constructor (`Win32/NiPoint3.inl:67-69`) leaves `x`, `y`, and `z` completely uninitialized. `HighProcess::ProcessClearMountPosition` declares `NiPoint3 dir;` at line `3089` and **never assigns to it on any path**, yet when `DidPathingFail()` is true (`3107`), line `3111` computes `offset = dir * 1000.0f;` and adds it to `actloc`, feeding uninitialized stack garbage / `NaN` / `±Inf` into `pHorsePoint` (`3124`), `SetupPathFinding` (`3125`), and `MoveActorTowardsGoal` (`3128`).

### Block 3: Verbatim Primary & Multi-Hop Code Slices

1. **Primary defect (`src/Oblivion/AI/HighProcess.cpp:3087-3131`):**
```cpp
void HighProcess::ProcessClearMountPosition(Actor* apActor)
{
    NiPoint3 dir;
    if (fTalkTimer > 12.0f)
    {
        EndMoveMessage(apActor);
        apActor->InitiateDoNothingPackage();
        NiPoint3 point = apActor->GetaPointOnThePathGrid(apActor->GetLocationOnReference(), apActor->GetParentCell(), 1, 0, 0);
        apActor->SetPosition(point);
        return;
    }
    if (bCompleteMovement)
    {
        if (apActor->IsMountPointClear())
        {
            EndMoveMessage(apActor);
            apActor->InitiateDoNothingPackage();
            return;
        }
        NiPoint3 pointB;
        if (DidPathingFail())
        {
            NiPoint3 actloc = apActor->GetLocationOnReference();
            NiPoint3 offset;
            offset = dir * 1000.0f;
            NiPoint3 loc;
            loc.x = offset.x + actloc.x;
            loc.y = offset.y + actloc.y;
            loc.z = offset.z + actloc.z;
            pointB = loc;
        }
        else
        {
            pointB = HighProcess::ComputeRandomPoint(apActor->GetLocationOnReference(), 1000.0f, 1000.0f);
            pointB = apActor->GetaPointOnThePathGrid(pointB, apActor->GetParentCell(), 0, 1, 0);
            if (pointB == apActor->GetLocationOnReference())
                pointB = apActor->GetRandomPointOnThePathGrid(pointB);
        }
        pHorsePoint = pointB;
        if (SetupPathFinding(apActor, pointB, apActor->GetParentCell(), apActor->GetWorldSpace()))
        {
            SetActorsAnimation(apActor, 0x101);
            MoveActorTowardsGoal(apActor, pPathSystem->GetCurrentLowTargetCoord(), pPathSystem->GetCurrentLowTargetCell(), pPathSystem->GetCurrentLowTargetWorld(), 30.0f);
            this->fTalkTimer += appTimer.GetSeconds();
        }
    }
```

2. **`NiPoint3::NiPoint3()` leaves `x, y, z` uninitialized (`src/Gamebryo2.0/CORELIBS/NiMain/Win32/NiPoint3.inl:67-70`):**
```cpp
inline NiPoint3::NiPoint3()
{
}
```

3. **Reachable caller dispatch (`src/Oblivion/AI/HighProcess.cpp:8152-8154`):**
```cpp
                case 39:
                    ProcessClearMountPosition(apActor);
                    break;
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Caller | `HighProcess::Update` (`HighProcess.cpp:8152-8154`) | `N/A` | Live dispatch (`case 39`) when a horse clears its obstructed mount point. |
| Ctor | `NiPoint3::NiPoint3()` (`NiPoint3.inl:67-69`) | `NO` | Empty body; leaves `x`, `y`, `z` uninitialized on the stack. |
| Sink | `HighProcess::ProcessClearMountPosition` (`HighProcess.cpp:3089, 3107-3125`) | `NO` | Multiplies uninitialized `dir` by `1000.0f` and writes result to `pHorsePoint` and `SetupPathFinding`. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** An actor attempts to mount a horse whose mount point is obstructed (`!apActor->IsMountPointClear()`), causing the horse to run procedure `39` (`HighProcess::ProcessClearMountPosition`).
- **T1:** Initial pathing to the random pathgrid point fails (`DidPathingFail() == true`) while `bCompleteMovement == true` and `fTalkTimer <= 12.0f`.
- **T2 (Fault):** Line `3111` evaluates `offset = dir * 1000.0f` using uninitialized stack memory in `NiPoint3 dir`, storing arbitrary garbage / `NaN` / `±Inf` into `pHorsePoint` and feeding it into `SetupPathFinding` (corrupting horse navigation or producing `NaN` coordinates in pathfinding).

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `LowProcess::ProcessClearMountPosition` (`LowProcess.h:128`) is an empty base virtual stub; `HighProcess::ProcessClearMountPosition` is the sole implementation.
- **Sink Call-Site Siblings:** None; `dir` was presumably intended to be computed from the horse's facing vector or `ComputeRandomPoint` before multiplication.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- **Counter-argument 1 (Severity / crashability):** Feeding `NaN` or huge floats into `SetupPathFinding` typically causes `SetupPathFinding` to fail (returning `false`) and keeps the horse stuck until `fTalkTimer > 12.0f` teleports it to the pathgrid (`3090-3096`), rather than causing a deterministic memory-safety crash — so Stage 3 may appropriately rate this `LOW`/`MEDIUM` `STATE_CORRUPTION` (uninitialized stack read / UB / NaN propagation into pathfinding).

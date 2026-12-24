### Part 1: Disposition Summary Fence

```json
{
  "cluster_id": "w81c5mh",
  "killed_leads": [
    {
      "lead_id": "w8_1c5_mh-L01",
      "status": "KILLED_STAGE2",
      "reason": "DUPLICATE_EXISTING_G(S-9)",
      "fp_filter_id": "DUPLICATE_EXISTING_G(S-9)",
      "dormant_shunt": false,
      "kill_proof": "src/Oblivion/AI/ArrowProjectile.cpp:545-549 & docs/issues/S-9/README.md — ArrowProjectile::ClearAttachedRef() omitting pClosestObject=0 is already tracked by S-9 (PKT-projectiles-04, which explicitly lists RIP-014 MiddleHighProcess.cpp:5431). During MiddleHighProcess::Revert (MiddleHighProcess.cpp:3150-3155), ArrowProjectile::Revert (ArrowProjectile.cpp:468-476) independently deletes psCollisionData on world revert; RemoveAttachedArrow (MiddleHighProcess.cpp:444-448) is only called from ArrowProjectile detach/teardown (ArrowProjectile.cpp:1474)."
    },
    {
      "lead_id": "w8_1c5_mh-L03",
      "status": "KILLED_STAGE2",
      "reason": "DUPLICATE_EXISTING_G(S-121)",
      "fp_filter_id": "DUPLICATE_EXISTING_G(S-121)",
      "dormant_shunt": false,
      "kill_proof": "src/Oblivion/AI/Actor.cpp:4332-4340 & docs/issues/S-121/README.md — Passing nullable ExtraDataList* plist=nullptr into Actor::DropObject from MiddleHighProcess.cpp:2379,6127,6168 is a pure repeat of S-121 (RIP-269/RIP-398)."
    },
    {
      "lead_id": "w8_1c5_mh-L05",
      "status": "KILLED_STAGE2",
      "reason": "GUARD_PROVEN",
      "fp_filter_id": "FP-004",
      "dormant_shunt": false,
      "kill_proof": "src/Oblivion/AI/MiddleHighProcess.cpp:388-398,5573-5575 & src/TESShared/InventoryChanges.cpp:1549-1565 — GetCurrentWeapon(true) returns pWeapon only when pWeapon && pWeapon->GetWorn(0), and ItemChange::GetWorn() returns true only when pExtraObjectList != nullptr and contains an ExtraDataList* with ExtraWorn. Thus pweapon->pExtraObjectList is mathematically guaranteed non-null at ProcessTravel:5575."
    },
    {
      "lead_id": "w8_1c5_mh-L06",
      "status": "KILLED_STAGE2",
      "reason": "DUPLICATE_EXISTING_G(S-131)",
      "fp_filter_id": "DUPLICATE_EXISTING_G(S-131)",
      "dormant_shunt": false,
      "kill_proof": "src/Oblivion/AI/MiddleHighProcess.cpp:1060-1077 & docs/issues/S-131/README.md — SetCurrentWeapon clearing pTorchBone/pShieldBone when !pWeapon (RIP-298) is already covered by S-131 / G-189 (Actor::DropAddOnObjects null deref on unarmed Creatures). For pPlayer, GetBiped() is non-null so GetWeaponBone/GetTorchBone/GetShieldBone/GetQuiverBone use apBiped->GetParentBone() rather than the cleared p1stPerson*Bone statics; only GetArrowBone uses p1stPersonArrowBone (only relevant with a bow equipped). Distinct raw-NiNode* UAF across 3D rebuild/detach is tracked in PKT-w81c5mh-03."
    },
    {
      "lead_id": "w8_1c5_mh-L12",
      "status": "KILLED_STAGE2",
      "reason": "GUARD_PROVEN",
      "fp_filter_id": "FP-CANDIDATE: Deferred reference deletion via SetDelete(true) keeps TESObjectREFR* allocated across synchronous Activate -> RunScript",
      "dormant_shunt": false,
      "kill_proof": "src/TESShared/TESObjectREFR.cpp:7776-7832 & src/TESShared/TESObject.cpp:139-150 — TESObjectREFR::Activate / TESBoundObject::Activate -> Actor::PickUpObject and script DeleteReference only mark references with SetDelete(true) for deferred end-of-frame/unload deletion, never synchronously freeing 'this' before MiddleHighProcess::ProcessActivate:2619 calls pobj->RunScript()."
    },
    {
      "lead_id": "w8_1c5_mh-L14",
      "status": "KILLED_STAGE2",
      "reason": "GUARD_PROVEN",
      "fp_filter_id": "FP-004",
      "dormant_shunt": true,
      "kill_proof": "src/TESShared/TESObjectREFR.cpp:4266-4287 & src/Oblivion/AI/HighProcess.cpp:11069 — GetDistanceFromReference(pTarget, false) explicitly guards 'if (apRef)' (:4269) so null pTarget cannot crash at :4156. Every TrespassPackage is constructed with an Actor* criminal (HighProcess.cpp:11069), so (Actor*)pTarget under 'if (pTresPack && pact)' is caller-enforced. Passing pact instead of apActor to AddToProcedureIndexRunning(pact, 2) at :4153 only sets Script::SetActionFlag(0x400) on the wrong actor's extra data (non-crashing logic quirk)."
    }
  ],
  "survived_packets": [
    "PKT-w81c5mh-01",
    "PKT-w81c5mh-02",
    "PKT-w81c5mh-03",
    "PKT-w81c5mh-04",
    "PKT-w81c5mh-05",
    "PKT-w81c5mh-06",
    "PKT-w81c5mh-07",
    "PKT-w81c5mh-08",
    "PKT-w81c5mh-09"
  ]
}
```

---

### Part 2: Self-Contained 7-Block Evidence Packets

---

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

## EVIDENCE_PACKET: PKT-w81c5mh-02

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81c5mh-02`
- **Merged Stage-1 Leads:** `["w8_1c5_mh-L04"]`
- **Playbook Rule & Axes:** `PB-001`, `PB-012` (`RAW_PTR_LIFETIME`)
- **Primary Location & Symbol:** `src/Oblivion/AI/MiddleHighProcess.cpp:6092-6171` (`MiddleHighProcess::ProcessEscortOneHour`)
- **Impact Class:** `UAF_CRASH` (plus `NULL_DEREF_CRASH`)
- **`pr_relation`:** `NONE` *(Distinct from `S-121`, which is passing `nullptr` to `DropObject`; here `plist` is a **freed** non-null `ExtraDataList*` from the prior item, plus unchecked null `pQueued`.)*

### Block 2: Defect Claim & Violated Engine Invariant
In `MiddleHighProcess::ProcessEscortOneHour` (and identical copies in `HighProcess.cpp:6565-6598` and `7690-7722`), the `while (!ObjectList.IsEmpty())` queued-item delivery loop (1) never resets `ExtraDataList* plist` or `UInt32 id` across iterations after dropping the first item `pitem` (whose `DropObject` -> `InventoryChanges::RemoveItem` frees `pTaken` == `plist` via `delete pTaken`), so any subsequent unmodified queued item (`pQueued->pExtraObjectList == nullptr`) passes the **freed** `plist` into `Actor::DropObject` (guaranteed UAF), and (2) unconditionally dereferences `ItemChange* pQueued = apActor->GetInventoryItem(...)` at lines `6146`, `6151`, and `6168` without a null check.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

`src/Oblivion/AI/MiddleHighProcess.cpp:6092-6172`
```cpp
            if (pitem)
            {
                ExtraDataList* plist = 0;
                if (pitem->pExtraObjectList)
                    plist = pitem->pExtraObjectList->m_item;
                UInt32 id = 0;
                if (plist && plist->GetReferencePointer())
                    id = plist->GetReferencePointer()->GetFormID();
                TESObjectREFR* pcont = pPack->pPackLoc->GetLocReference();
                if (!pcont)
                    pcont = (TESObjectREFR*)pGenericLocation;
                if (pcont && pcont->HasContainer())
                {
                    TESForm* pType = (TESForm*)pitem->GetContainerObject();
                    apActor->PutItemInReference((TESBoundObject*)pType, plist, pcont, pPack->pPackTarg->GetTargValue(), id);
                }
                else
                {
                    if (pitem->pExtraObjectList)
                        plist = pitem->pExtraObjectList->m_item;
                    NiPoint3* ppoint = 0;
                    if (ppackloc)
                    {
                        TESObjectREFR* pref = ppackloc->GetLocReference();
                        if (!pref)
                            pref = (TESObjectREFR*)pGenericLocation;
                        if (pref && (pref->GetObjectReference() == pXMarker || pref->GetObjectReference() == pXMarkerHeading))
                        {
                            NiPoint3 point = pref->GetLocationOnReference();
                            ppoint = new NiPoint3(point.x, point.y, point.z);
                        }
                    }
                    UInt32 uiCount = 1;
                    if (!ppacktarg->GetTargReference())
                        uiCount = pPack->pPackTarg->GetTargValue();
                    apActor->DropObject(pitem->pContainerObj, plist, uiCount, ppoint, 0);
                }
                delete pitem;
                UInt32 uiType = ppacktarg->GetTargObjectType();
                if (uiType == 0xD || (ppacktarg->GetTargObjectType() >= POTYPE_COMBATWEAR && ppacktarg->GetTargObjectType() <= POTYPE_WEAP_RANGED))
                {
                    // Hand over the queued items too, then put the default outfit back on.
                    while (!ObjectList.IsEmpty())
                    {
                        ObjectstoAquire* pFirst = ObjectList.m_item;
                        pAquireObject = (ObjectstoAquire*)pFirst;
                        ObjectList.Remove(pFirst);
                        SetTarget(((ObjectstoAquire*)pAquireObject)->pRef);
                        ItemChange* pQueued = apActor->GetInventoryItem(((ObjectstoAquire*)pAquireObject)->pObject, 0);
                        if (pAquireObject)
                            operator delete((void*)pAquireObject);
                        pAquireObject = 0;
                        if (pcont && pcont->HasContainer())
                        {
                            TESForm* pType = (TESForm*)pQueued->GetContainerObject();
                            apActor->PutItemInReference((TESBoundObject*)pType, plist, pcont, pPack->pPackTarg->GetTargValue(), id);
                        }
                        else
                        {
                            if (pQueued->pExtraObjectList)
                                plist = pQueued->pExtraObjectList->m_item;
                            NiPoint3* ppoint = 0;
                            if (ppackloc)
                            {
                                TESObjectREFR* pref = ppackloc->GetLocReference();
                                if (!pref)
                                    pref = (TESObjectREFR*)pGenericLocation;
                                if (pref && (pref->GetObjectReference() == pXMarker || pref->GetObjectReference() == pXMarkerHeading))
                                {
                                    NiPoint3 point = pref->GetLocationOnReference();
                                    ppoint = new NiPoint3(point);
                                }
                            }
                            UInt32 uiCount = 1;
                            if (!ppacktarg->GetTargReference())
                                uiCount = pPack->pPackTarg->GetTargValue();
                            apActor->DropObject(pQueued->pContainerObj, plist, uiCount, ppoint, 0);
                        }
                        delete pQueued;
                    }
```

`src/TESShared/InventoryChanges.cpp:6401-6403, 6445-6448` (`RemoveItem` called by `Actor::DropObject` frees `pTaken` == `apExtra`)
```cpp
                            pnewitem = 0;
                            delete pTaken;
```
```cpp
                            pnewitem = 0;
                            if (pTaken)
                                delete pTaken;
```

`src/Oblivion/AI/Actor.cpp:4312-4317` (immediate UAF deref of freed `apExtra`)
```cpp
TESObjectREFR* Actor::DropObject(TESObject* apobject, ExtraDataList* apExtra, SInt32 ainumber, NiPoint3* apPoint, NiPoint3* apRotate)
{
    ExtraDataList* pextra = (ExtraDataList*)apExtra;
    ExtraDataList* list = pextra;
    bool bworn = list ? list->GetWorn(false) : false;
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Loop Init | `MiddleHighProcess::ProcessEscortOneHour` (`MiddleHighProcess.cpp:6094-6127`) | `NO` | Sets `plist = pitem->pExtraObjectList->m_item`; `DropObject` deletes `plist` via `InventoryChanges::RemoveItem` (`:6402,:6447`). |
| Loop Body | `MiddleHighProcess::ProcessEscortOneHour` (`MiddleHighProcess.cpp:6134-6170`) | `NO` | Never resets `plist = 0; id = 0;`; never checks `if (!pQueued)` before `:6146,:6151,:6168`. |
| Deref Sink | `Actor::DropObject` (`Actor.cpp:4316,4332`) & `InventoryChanges::RemoveItem` (`:6217`) | `NO` | Calls `list->GetWorn(false)`, `list->GetOwner()`, `apExtra->ItemsInList()` on freed `plist`. |
| Sibling 1 | `HighProcess.cpp:6565-6598` | `NO` | Identical unreset `plist`/`id` and unchecked `ItemChange* next`. |
| Sibling 2 | `HighProcess.cpp:7690-7722` | `NO` | Identical unreset `plist`/`id` and unchecked `ItemChange* next`. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** An NPC runs an Escort-Object package targeting a weapon/armor category (`uiType == 0xD` or `POTYPE_COMBATWEAR..POTYPE_WEAP_RANGED`) to a non-container marker/location, with `pitem` having an `ExtraDataList` (e.g. worn/damaged/owned weapon) and at least one additional unmodified base item queued in `ObjectList` (`pQueued->pExtraObjectList == nullptr`).
- **T1:** During off-screen 1-hour simulation (`ProcessEscortOneHour`) or on-screen `HighProcess` (`6557`/`7681`), `DropObject(pitem->pContainerObj, plist, ...)` runs `InventoryChanges::RemoveItem`, which transfers `plist` (`pTaken`) to the dropped ref and calls `delete pTaken` (`InventoryChanges.cpp:6402, 6447`).
- **T2:** The `while (!ObjectList.IsEmpty())` loop dequeues the second item (`pQueued`). Because `pQueued->pExtraObjectList == nullptr`, line `:6151` leaves `plist` holding the freed pointer from T1.
- **T3:** Line `:6168` invokes `apActor->DropObject(pQueued->pContainerObj, plist, ...)`. `Actor.cpp:4316` immediately executes `list->GetWorn(false)` on freed memory -> deterministic `0xC0000005` UAF under `--guard-heap 1`.
- **T3 (Null Variant):** If any queued item in `ObjectList` was removed/consumed from `apActor`'s inventory before arrival, `GetInventoryItem` returns `nullptr` at `:6140`, faulting immediately at `:6146` or `:6151`.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `HighProcess.cpp:6565-6598` and `HighProcess.cpp:7690-7722` (both verified verbatim in `var/audit_tree` with the exact same unreset `plist`/`id` and unchecked `next = GetInventoryItem(...)`).
- **Sink Call-Site Siblings:** In the container branch (`MiddleHighProcess.cpp:6147`, `HighProcess.cpp:6574,7698`), `PutItemInReference` ignores `apExtra` (`Actor.cpp:3919`) but uses stale `id` from `pitem` for `GetInventoryObject(apObject, aId)` (`Actor.cpp:3927`), silently dropping container transfer for queued items.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- If `pitem` was a stacked item with count > `uiCount` so `RemoveItem` split/cloned `pTaken` instead of deleting `apExtra`, `plist` might survive T1; however, for any 1-count weapon/armor item (standard for `POTYPE_COMBATWEAR..POTYPE_WEAP_RANGED`), `pTaken == apExtra` is unconditionally deleted at `InventoryChanges.cpp:6402`/`6447`, making T3 a deterministic UAF.

---

## EVIDENCE_PACKET: PKT-w81c5mh-03

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81c5mh-03`
- **Merged Stage-1 Leads:** `["w8_1c5_mh-L07"]`
- **Playbook Rule & Axes:** `PB-001` (`RAW_PTR_LIFETIME`, `TEARDOWN_ORDER`)
- **Primary Location & Symbol:** `src/Oblivion/AI/MiddleHighProcess.h:633-638`, `src/Oblivion/AI/MiddleHighProcess.cpp:331-363, 1347-1364, 5796-5890` (`MiddleHighProcess::ForceBoneScale`, `SetAnimation`, `StoreBonePointers`, `Get*Bone`)
- **Impact Class:** `UAF_CRASH`
- **`pr_relation`:** `NONE` *(Distinct from `S-131` / `G-189`, which is a null-pointer deref in `Actor::DropAddOnObjects` on unarmed creatures; this is a raw `NiNode*` UAF after 3D skeleton replacement/destruction.)*

### Block 2: Defect Claim & Violated Engine Invariant
`MiddleHighProcess` caches six raw non-refcounted `NiNode*` skeleton bone pointers (`pWeaponBone`, `pTorchBone`, `pShieldBone`, `pSheathedWeaponBone`, `pQuiverBone`, `pArrowBone`) plus six file-static `p1stPerson*Bone` globals (`MiddleHighProcess.cpp:800-805`) pointing inside an actor's `m_spData3D` / `sp1stPerson3D` scenegraph. None of `MiddleHighProcess::SetAnimation`, `MiddleHighProcess::Revert` (when `!(aiFlags & CHANGE_REFR_INVENTORY)`), `TESObjectREFR::Set3D(newNode)` (3D rebuild/replacement), or `PlayerCharacter::Set3D(0)` clears these raw pointers when the underlying `NiNode` skeleton is freed. Opening any menu triggers `Main::OnIdle()` -> `MiddleHighProcess::ForceBoneScale()`, dereferencing all six raw `NiNode*` pointers (`->SetScale(1.0f)`), and `Get*Bone(nullptr)` returns them directly.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

`src/Oblivion/AI/MiddleHighProcess.h:633-638`
```cpp
    NiNode* pWeaponBone;                  // FC. Name src: OR PDB
    NiNode* pTorchBone;                 // 100. Name src: OR PDB
    NiNode* pShieldBone;                 // 104. Name src: OR PDB
    NiNode* pSheathedWeaponBone;                 // 108. Name src: OR PDB
    NiNode* pQuiverBone;                 // 10C. Name src: OR PDB
    NiNode* pArrowBone;                     // 110. Name src: OR PDB
```

`src/Oblivion/AI/MiddleHighProcess.cpp:331-363, 615-620`
```cpp
NiNode* MiddleHighProcess::GetWeaponBone(BipedAnim* apBiped)
{
    if (!apBiped)
        return bWeaponBow ? pTorchBone : pWeaponBone;
    return ((BipedAnim*)apBiped)->GetParentBone(BIPED_BONE_WEAPON);
}

NiNode* MiddleHighProcess::GetTorchBone(BipedAnim* apBiped)
{
    if (!apBiped)
        return pTorchBone;
    return ((BipedAnim*)apBiped)->GetParentBone(BIPED_BONE_TORCH);
}

NiNode* MiddleHighProcess::GetShieldBone(BipedAnim* apBiped)
{
    if (!apBiped)
        return pShieldBone;
    return ((BipedAnim*)apBiped)->GetParentBone(BIPED_BONE_SHIELD);
}

NiNode* MiddleHighProcess::GetQuiverBone(BipedAnim* apBiped)
{
    if (!apBiped)
        return pQuiverBone;
    return ((BipedAnim*)apBiped)->GetParentBone(BIPED_BONE_QUIVER);
}
```
```cpp
NiNode* MiddleHighProcess::GetArrowBone(BipedAnim* apBiped)
{
    if (apBiped == pPlayer->GetBiped(true))
        return p1stPersonArrowBone;
    return pArrowBone;
}
```

`src/Oblivion/AI/MiddleHighProcess.cpp:1347-1364` & `src/Oblivion/Misc/Main.cpp:2690-2708`
```cpp
void MiddleHighProcess::ForceBoneScale()
{
    if (bBipedAnimUpdateSkins)
        return;
    float fScale = 1.0f;
    if (pWeaponBone)
        pWeaponBone->SetScale(fScale);
    if (pTorchBone)
        pTorchBone->SetScale(fScale);
    if (pShieldBone)
        pShieldBone->SetScale(fScale);
    if (pSheathedWeaponBone)
        pSheathedWeaponBone->SetScale(fScale);
    if (pQuiverBone)
        pQuiverBone->SetScale(fScale);
    if (pArrowBone)
        ((NiAVObject*)pArrowBone)->SetScale(fScale);
}
```
```cpp
    if (Interface::GetMenuMode())
    {
        if (g_bForceBoneScale)
        {
            ReferenceProcessList* phighList = g_processManager.GetReferenceProcessList(PROCESS_TYPE_HIGH);
            for (BSSimpleList<MobileObject*>* pmobList = phighList->GetHead(); pmobList;
                 pmobList = pmobList->m_pkNext)
            {
                if (pmobList->IsEmpty())
                    break;
                Actor* pActor = (Actor*)pmobList->m_item;
                if (!pActor->GetCurrentProccesType() && pActor->Get3D())
                    ((MiddleHighProcess*)pActor->GetCurrentAIProcess())->ForceBoneScale();
            }
            ((MiddleHighProcess*)pPlayer->GetCurrentAIProcess())->ForceBoneScale();
        }
        g_bForceBoneScale = false;
    }
```

`src/Oblivion/AI/MiddleHighProcess.cpp:5796-5806` & `src/TESShared/TESObjectREFR.cpp:3572-3637`
```cpp
void MiddleHighProcess::SetAnimation(Animation* apAnim)
{
    Animation* pOld = pAnimation;
    if (pOld)
    {
        if (pOld == apAnim)
            return;
        delete pOld;
    }
    this->pAnimation = apAnim;
}
```
```cpp
    NiPointer<NiNode> sp3D = (NiNode*)(NiAVObject*)m_spData3D;
    if (sp3D)
    {
        ...
        if (!pNode)
        {
            ...
            SetAnimation(0);
            if (pactor)
            {
                RemoveWeapon();
                RemoveShield(0);
                RemoveTorch();
                RemoveAmmo();
            }
            SetBiped(0);
            ...
        }
        ...
        sp3D = 0;
        DetachHavok();
        SetDeviceThreadMode(3);
        m_spData3D = 0;
```

`src/Oblivion/AI/PlayerCharacter.cpp:1029-1043`
```cpp
    Character::Set3D(apObject);
    if (!apObject)
    {
        delete p1stPersonBipedAnim;
        p1stPersonBipedAnim = 0;
        delete p1stPersonAnimation;
        p1stPersonAnimation = 0;
        sp1stPerson3D = 0;
        p1stPersonCamera = 0;
        p3rdPersonCamera = 0;
        p1stPersonBip = 0;
        pModelLoader->ReleaseFile(sFirstPersonSkeleton.uValue.str);
        Interface::ToggleReticle(0);
    }
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Write Site | `MiddleHighProcess::StoreBonePointers` (`MiddleHighProcess.cpp:5833-5890`) & `SetArrowBone:1084-1102` | `NO` | Stores raw `NiNode*` pointers into `pWeaponBone..pArrowBone` and static `p1stPerson*Bone`. |
| Teardown Sink 1 | `MiddleHighProcess::SetAnimation` (`MiddleHighProcess.cpp:5796-5806`) | `NO` | Deletes old `Animation` without clearing `pWeaponBone..pArrowBone` or `p1stPerson*Bone`. |
| Teardown Sink 2 | `TESObjectREFR::Set3D(pNode)` (`TESObjectREFR.cpp:3572-3637`) | `NO` | When `pNode != nullptr` (3D replacement/rebuild), skips `if (!pNode)` block and releases old `sp3D`/`m_spData3D` without clearing bone pointers. |
| Teardown Sink 3 | `MiddleHighProcess::Revert` (`MiddleHighProcess.cpp:3084-3156`) | `PARTIAL` | Calls `SetCurrentWeapon(0, 0)` ONLY inside `if (aiFlags & CHANGE_REFR_INVENTORY)` (`:3089-3097`); skips clearing otherwise. |
| Teardown Sink 4 | `PlayerCharacter::Set3D(0)` (`PlayerCharacter.cpp:1030-1042`) | `NO` | Frees `sp1stPerson3D` and `p1stPersonAnimation` without clearing static `p1stPerson*Bone`. |
| Deref Sinks | `Main::OnIdle` (`Main.cpp:2704,2706`) -> `ForceBoneScale` (`MiddleHighProcess.cpp:1347-1364`); `ForceWeaponDrawnSheathed` (`:2880`); `Get*Bone(nullptr)` (`:331-363`) | `NO` | Unconditionally calls `p*Bone->SetScale(1.0f)` on non-null raw pointers or returns them to callers. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** An actor (or `pPlayer`, or armed Creature such as a Skeleton/Dremora) equips a weapon, causing `MiddleHighProcess::SetCurrentWeapon` -> `StoreBonePointers` (`MiddleHighProcess.cpp:5833-5890`) to populate raw `NiNode*` pointers `pWeaponBone..pQuiverBone` (and `pArrowBone` for bows) pointing to nodes inside `m_spData3D`.
- **T1:** The actor's 3D is rebuilt/replaced via `Set3D(newNode)` (e.g., `Update3D`, `showracemenu` skeleton swap, or `Set3D(0)` -> reload when `RemoveWeapon` does not clear `SetCurrentWeapon`), or `Revert` runs without `CHANGE_REFR_INVENTORY`. The old `NiNode` tree (`sp3D`) drops to refcount `0` and is freed (`TESObjectREFR.cpp:3634-3637`), while `pWeaponBone..pArrowBone` remain non-null pointing to freed `NiNode`s.
- **T2:** Player opens any menu (`Tab` / `Esc` / console / dialogue) triggering `Main::OnIdle()` (`Main.cpp:2704, 2706`) -> `MiddleHighProcess::ForceBoneScale()` (`MiddleHighProcess.cpp:1352-1363`), or `ForceWeaponDrawnSheathed` (`:2880`), or `Actor::DropAddOnObjects` / `MagicShaderHitEffect` calls `GetWeaponBone(0)`/`GetShieldBone(0)`.
- **T3:** `pWeaponBone->SetScale(1.0f)` writes to freed `NiNode` memory -> `0xC0000005` under `--guard-heap 1`.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** All 6 `MiddleHighProcess` raw `NiNode*` fields (`pWeaponBone..pArrowBone`) and all 6 file-static `p1stPerson*Bone` globals (`MiddleHighProcess.cpp:800-805`).
- **Sink Call-Site Siblings:** `Actor::DamageEquipment` (`Actor.cpp:4098,4100`), `Actor::Disarm` (`Actor.cpp:4240,4242`), `Actor::DropAddOnObjects` (`Actor.cpp:9801,9825,9844,9846`), `MagicShaderHitEffect.cpp:697,762`.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- On the `TESObjectREFR::Set3D(0)` path (`:3607`), `RemoveWeapon()` is called — if `RemoveWeapon()` on `Actor` invokes `SetCurrentWeapon(0, 0)` (which was not confirmed to be the `Actor.cpp:10294` site), then `Set3D(0)` itself would clear the pointers. However, `Set3D(newNode)` (`pNode != nullptr`, skipping `:3588-3625`), `SetAnimation(...)`, `PlayerCharacter::Set3D(0)` (`sp1stPerson3D`), and `Revert` without `CHANGE_REFR_INVENTORY` all bypass `RemoveWeapon()` and `SetCurrentWeapon(0, 0)` completely. Stage-3 should weigh reachability of `Set3D(newNode)` / `Update3D` / `Revert` without immediate re-invocation of `SetCurrentWeapon`.

---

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

## EVIDENCE_PACKET: PKT-w81c5mh-05

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81c5mh-05`
- **Merged Stage-1 Leads:** `["w8_1c5_mh-L09"]`
- **Playbook Rule & Axes:** `PB-001`, `PB-002` (`RAW_PTR_LIFETIME`, `TEARDOWN_ORDER`)
- **Primary Location & Symbol:** `src/Oblivion/AI/MiddleHighProcess.h:605, 650`, `src/Oblivion/AI/ProcessLists.cpp:3492-3625`, `src/Oblivion/AI/MiddleHighProcess.cpp:1915-1916` (`MiddleHighProcess::pCurrentFurniture`, `MiddleHighProcess::RefListChairBed`)
- **Impact Class:** `UAF_CRASH`
- **`pr_relation`:** `NONE` *(Same `ReferDestructorNullOut` missing-`pPlayer` / unlisted-actor pattern as `S-108` and `S-126`, but on distinct fields `pCurrentFurniture` and `RefListChairBed`.)*

### Block 2: Defect Claim & Violated Engine Invariant
`MiddleHighProcess::pCurrentFurniture` (raw `TESObjectREFR*`) and `MiddleHighProcess::RefListChairBed` (`BSSimpleList<TESObjectREFR*>`) store non-refcounted furniture references. `ProcessLists::ReferDestructorNullOut(TESObjectREFR* apActor)` scrubs `pCurrentFurniture` only for actors inside process lists `0..4`, completely skipping: (1) **`pPlayer`** (not in `ProcessLists` `0..4`, and the `pPlayer` block at `ProcessLists.cpp:3494-3507` is gated by `if (apActor->IsActor())` and never touches `pCurrentFurniture`), (2) disabled/unlisted actors, and (3) **`RefListChairBed`** on EVERY actor (never scrubbed anywhere in `ReferDestructorNullOut`). Destroying a dynamic/created (`0xFFxxxxxx`) furniture reference leaves `pPlayer->pCurrentProcess->pCurrentFurniture` (and NPC `RefListChairBed` entries) dangling, causing deterministic `0xC0000005` UAF in `SaveGame`, `ProcessGetUp`, `Actor.cpp:12800`, or `HighProcess.cpp:2478`.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

`src/Oblivion/AI/MiddleHighProcess.h:605, 650`
```cpp
    BSSimpleList<TESObjectREFR*> RefListChairBed;          // B0. Name src: OR PDB
```
```cpp
    TESObjectREFR* pCurrentFurniture;                      // 120. Name src: OR PDB
```

`src/Oblivion/AI/ProcessLists.cpp:3492-3522, 3616-3624` (`pPlayer` skipped when `!apActor->IsActor()`, `RefListChairBed` never scrubbed)
```cpp
void ProcessLists::ReferDestructorNullOut(TESObjectREFR* apActor)
{
    if (apActor->IsActor())
    {
        if (pPlayer->GetExtra()->GetFollowerExtra() && pPlayer->GetExtra()->GetFollowerExtra()->pActorlist)
            pPlayer->GetExtra()->GetFollowerExtra()->pActorlist->Remove((Actor*)apActor);
        if (pPlayer->GetCurrentAIProcess())
        {
            pPlayer->GetCurrentAIProcess()->RemoveDetectionActor((Actor*)apActor);
#if OBLIVION_VERSION >= OBLIVION_1_2_0214  // 1.2 also forgets the actor in dead-detection lists
            pPlayer->GetCurrentAIProcess()->RemoveActorFromDeadList((Actor*)apActor);
#endif
        }
        if (pPlayer->GetDialogueItemTarget() == apActor)
            pPlayer->SetDialogueItemTarget(0);
    }
    for (SInt32 i = 0; i < 5; i++)
    {
        ...
```
```cpp
            if (pproc->GetCurrentFurniture() == apActor)
            {
                pproc->GetFurnitureMarker()->SetHeading(0.0f);
                pproc->GetFurnitureMarker()->SetNumber(0);
                pproc->GetFurnitureMarker()->SetPosition(NiPoint3::ZERO);
                pproc->SetFurniture(0, 0x7F, pactor->GetCurrentAIProcess()->GetFurnitureMarker());
            }
        }
    }
    RemoveActorCloseToPlayer((Actor*)apActor);
}
```

`src/Oblivion/AI/MiddleHighProcess.cpp:1914-1917, 5900-5906` (deref sinks)
```cpp
        UInt32 ifurnitureID = 0;
        if (pCurrentFurniture)
            ifurnitureID = ((TESForm*)this->pCurrentFurniture)->GetFormID();
        pSaveLoadGame->SaveNumericID(&ifurnitureID, 4);
```
```cpp
    if (!pCurrentFurniture)
    {
        SetSitSleepState(apActor, SIT_SLEEP_NORMAL, 0, 0x7F);
        AddToProcedureIndexRunning(apActor, 1);
        return false;
    }
    bool bSleep = ((TESFurniture*)((TESObjectREFR*)pCurrentFurniture)->GetObjectReference())->IsSleepMarker(FurnitureMarker.QNumber());
```

`src/Oblivion/AI/HighProcess.cpp:2477-2481` (`RefListChairBed` deref sink)
```cpp
                this->pCurrentFurniture = (TESObjectREFR*)plist->m_item;
                while (this->pCurrentFurniture && !((TESObjectREFR*)this->pCurrentFurniture)->HasFreeMarker())
                {
                    plist->Remove((TESObjectREFR*)this->pCurrentFurniture);
                    this->pCurrentFurniture = (TESObjectREFR*)plist->m_item;
                }
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Write Site | `MiddleHighProcess::SetFurniture` (`:476-478`), `Character.cpp:897`, `HighProcess.cpp:2477` | `NO` | Stores raw `TESObjectREFR*` into `pCurrentFurniture` and `RefListChairBed`. |
| Teardown Scrub | `ProcessLists::ReferDestructorNullOut` (`ProcessLists.cpp:3492-3625`) | `PARTIAL` | Scrubs `pCurrentFurniture` for lists `0..4`, but **skips `pPlayer`**, skips unlisted/processless actors, and **never scrubs `RefListChairBed`**. |
| Deref Sinks | `MiddleHighProcess::SaveGame:1916`, `ProcessGetUp:5905`, `Actor.cpp:12800,14328`, `HighProcess.cpp:2478,5209` | `NO` | Unconditionally dereferences `pCurrentFurniture` / `RefListChairBed` items. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** In `Oblivion64.exe --guard-heap 1`, spawn a dynamic furniture reference via console (`player.PlaceAtMe <chairFormID> 1`, creating a `0xFFxxxxxx` `TESObjectREFR`) and sit on it as the player (`Character.cpp:897` sets `pPlayer->pCurrentProcess->pCurrentFurniture = chairRef`).
- **T1:** While sitting (or after a cell transition/disable interrupts sitting without clearing `pCurrentFurniture`), delete/purge the `0xFFxxxxxx` chair (`disable` + `coc` + `pcb` / `UnLoadAllTempData`, or script `DeleteReference` + `pcb`). `~TESObjectREFR` calls `ReferDestructorNullOut(chairRef)`.
- **T2:** `ReferDestructorNullOut` skips `pPlayer` (`apActor->IsActor()` is false and `pPlayer` is absent from lists `0..4`), leaving `pPlayer->pCurrentProcess->pCurrentFurniture` pointing to freed `chairRef`.
- **T3:** Player saves (`MiddleHighProcess::SaveGame:1916`), stands up (`Actor.cpp:12800`), or ticks `ProcessGetUp:5905` -> deterministic `0xC0000005` UAF under `--guard-heap 1`.
- **T3 (`RefListChairBed` variant):** Any NPC running a Sit/Sleep package populates `RefListChairBed` with a dynamic `0xFFxxxxxx` chair/bed that is subsequently deleted; next sit/sleep evaluation (`HighProcess.cpp:2478` / `MiddleHighProcess.cpp:832`) calls `HasFreeMarker()` on freed memory -> `0xC0000005`.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `MiddleHighProcess::RefListChairBed` (`MiddleHighProcess.h:605`, never scrubbed in `ReferDestructorNullOut`); `S-108` (`ExtraPackage::pTarg` / `ExtraFollower` missing `pPlayer` scrub); `S-126` (`Actor::pMyKiller` missing disabled/unlisted actor scrub).
- **Sink Call-Site Siblings:** `Actor.cpp:9257,12800,14328,14366`, `HighProcess.cpp:2478,3488,5209,6715,6744,6789,6928,9683,9953`, `MiddleHighProcess.cpp:697,1448,1804,1916,5905`.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- Normally when `pPlayer` leaves a cell via `coc` while sitting, `PlayerCharacter::PositionPlayer` / `SetSitSleepState` may stand the player up first; however, if `chairRef` is deleted while `pPlayer` remains seated (via script `DeleteReference` + `pcb`, or if `chairRef` is in an exterior cell evicted on grid detach, or via the `RefListChairBed` NPC path where the NPC never needs to stay seated!), `ReferDestructorNullOut` demonstrably fails to scrub both `pPlayer`'s `pCurrentFurniture` and every NPC's `RefListChairBed`.

---

## EVIDENCE_PACKET: PKT-w81c5mh-06

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81c5mh-06`
- **Merged Stage-1 Leads:** `["w8_1c5_mh-L10"]`
- **Playbook Rule & Axes:** `PB-001`, `PB-002` (`RAW_PTR_LIFETIME`, `TEARDOWN_ORDER`)
- **Primary Location & Symbol:** `src/Oblivion/AI/MiddleHighProcess.h:660`, `src/Oblivion/Magic/CommandEffect.cpp:65-71, 139-145`, `src/Oblivion/Magic/ReanimateEffect.cpp:118-124, 355-361`, `src/Oblivion/AI/ProcessLists.cpp:3492-3625` (`MiddleHighProcess::pCommandingActor`)
- **Impact Class:** `UAF_CRASH`
- **`pr_relation`:** `NONE` *(Untouched by all open PRs and existing `G-*`/`S-*` issues.)*

### Block 2: Defect Claim & Violated Engine Invariant
`MiddleHighProcess::pCommandingActor` stores a raw non-refcounted `Actor*` set by `CommandEffect::InitCommandedActor` (used by Command Humanoid/Creature, `SummonCreatureEffect`, and `ReanimateEffect`). It suffers a **triple teardown failure**: (1) `ProcessLists::ReferDestructorNullOut` never scrubs `pCommandingActor`; (2) `CommandEffect::CheckDeletedCaster` and `ReanimateEffect::CheckDeletedCaster` call `ActiveEffect::CheckDeletedCaster(apCaster)` **first** (setting `this->pCaster = 0`) and **then** call `Dispel(true)` -> `Finish()`, where `if (ptarget && pcaster)` is ALWAYS false because `pCaster` was already nulled, permanently skipping `CleanupCommandedActor(ptarget, pcaster, true)` (`SetCommandingActor(0)`); and (3) `ReanimateEffect::Finish()` explicitly passes `abClearCommandingActor = false` even on normal expiration. Deleting any `0xFFxxxxxx` commanding/reanimating caster leaves `pCommandingActor` dangling for deterministic UAF on the next AI tick or `SaveGame`.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

`src/Oblivion/AI/MiddleHighProcess.h:660` & `src/Oblivion/AI/MiddleHighProcess.cpp:1903-1906`
```cpp
    Actor* pCommandingActor;            // 13C. Name src: OR PDB
```
```cpp
        UInt32 icommandingActorID = 0;
        if (pCommandingActor)
            icommandingActorID = pCommandingActor->GetFormID();
        pSaveLoadGame->SaveNumericID(&icommandingActorID, 4);
```

`src/Oblivion/Magic/ActiveEffect.cpp:675-696`
```cpp
bool ActiveEffect::CheckDeletedCaster(MagicCaster* apCaster)
{
    bool result = false;
    if (apCaster == pCaster)
    {
        this->pCaster = 0;
        result = true;
    }
    return result;
}
...
void ActiveEffect::Dispel(bool abNow)
{
    bFinished = 1;
    if (abNow)
        UpdateEffect(0.0f);
}
```

`src/Oblivion/Magic/CommandEffect.cpp:65-78, 129-145`
```cpp
void CommandEffect::Finish()
{
    Actor* ptarget = GetTarget() ? pTarget->GetTargetAsActor() : 0;
    Actor* pcaster = GetCaster() ? pCaster->GetCasterAsActor() : 0;
    if (ptarget && pcaster)
        CleanupCommandedActor(ptarget, pcaster, true);
}

void CommandEffect::InitCommandedActor(Actor* apTarget, Actor* apCaster)
{
    apTarget->ModifyDispositionTowardActor(apCaster, 100.0f);
    apTarget->GetCurrentAIProcess()->SetCommandingActor(apCaster);
```
```cpp
void CommandEffect::CleanupCommandedActor(Actor* apTarget, Actor* apCaster, bool abClearCommandingActor)
{
    if (apTarget->GetCurrentAIProcess() && abClearCommandingActor)
        apTarget->GetCurrentAIProcess()->SetCommandingActor(0);
    apTarget->ModifyDispositionTowardActor(apCaster, -100.0f);
    apTarget->MagicModActorValue(ActorValue::CONFIDENCE, -100, 0);
}

bool CommandEffect::CheckDeletedCaster(MagicCaster* apCaster)
{
    bool bresult = ActiveEffect::CheckDeletedCaster(apCaster);
    if (bresult)
        Dispel(true);
    return bresult;
}
```

`src/Oblivion/Magic/ReanimateEffect.cpp:118-124, 355-361`
```cpp
    if (GetCaster())
    {
        Actor* pcaster = this->pCaster->GetCasterAsActor();
        if (pcaster)
            CommandEffect::CleanupCommandedActor(ptarget, pcaster, false);
    }
}
```
```cpp
bool ReanimateEffect::CheckDeletedCaster(MagicCaster* apCaster)
{
    bool bresult = ActiveEffect::CheckDeletedCaster(apCaster);
    if (bresult)
        Dispel(true);
    return bresult;
}
```

`src/Oblivion/AI/ProcessLists.cpp:3573` (calls `CheckDeletedCaster` during `~TESObjectREFR`; `pCommandingActor` is never scrubbed anywhere in `ReferDestructorNullOut:3492-3625`)
```cpp
                pactor->CheckDeletedCaster(apActor->GetMagicCaster());
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Write Site | `CommandEffect::InitCommandedActor` (`CommandEffect.cpp:77`), `UpdateCommandedActor` (`:109`) | `NO` | Writes raw `Actor* apCaster` into `pCommandingActor` (also called from `SummonCreatureEffect.cpp:454`, `ReanimateEffect.cpp:337`). |
| Teardown Sink 1 | `ProcessLists::ReferDestructorNullOut` (`ProcessLists.cpp:3492-3625`) | `NO` | Zero occurrences of `GetCommandingActor`/`SetCommandingActor`. |
| Teardown Sink 2 | `CommandEffect::CheckDeletedCaster` (`CommandEffect.cpp:139-145`) -> `Finish` (`:65-71`) | `NO` (BROKEN ORDER) | `ActiveEffect::CheckDeletedCaster` clears `this->pCaster = 0` BEFORE `Dispel(true)` -> `Finish()`, making `pcaster == nullptr` and skipping `CleanupCommandedActor`. |
| Teardown Sink 3 | `ReanimateEffect::Finish` (`ReanimateEffect.cpp:118-123`) & `CheckDeletedCaster` (`:355-361`) | `NO` | Both skips on nulled `pCaster` AND passes `abClearCommandingActor = false` even on normal expiration. |
| Deref Sinks | `MiddleHighProcess::SaveGame:1905`, `HighProcess.cpp:640,668`, `Actor.cpp:4605`, `HUDInfoMenu.cpp:311` | `NO` | Unconditionally dereferences `pCommandingActor` (`->GetFormID()`, `->IsInCombat(1)`, `->GetCombatController()`, `->IsPc()`). |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** In `Oblivion64.exe --guard-heap 1`, spawn a dynamic `0xFFxxxxxx` NPC caster `C` (e.g., `PlaceAtMe` or leveled Necromancer/Conjurer) that casts Command Humanoid/Creature or Reanimate on a persistent NPC `M`. `CommandEffect::InitCommandedActor` (`CommandEffect.cpp:77`) sets `M->pCurrentProcess->pCommandingActor = C`.
- **T1:** Delete/purge `C` (e.g., `C` dies/disables and `UnLoadAllTempData`/`pcb` frees `C`, or `DeleteFullActorCopy`). `~TESObjectREFR` calls `ProcessLists::ReferDestructorNullOut(C)`.
- **T2:** `ReferDestructorNullOut` calls `M->CheckDeletedCaster(C)` (`ProcessLists.cpp:3573`) -> `CommandEffect::CheckDeletedCaster` (`CommandEffect.cpp:141`) -> `ActiveEffect::CheckDeletedCaster` zeroes `this->pCaster = 0` (`ActiveEffect.cpp:680`) -> `Dispel(true)` invokes `CommandEffect::Finish()` (`CommandEffect.cpp:65-71`), which sees `pcaster == 0` and skips `CleanupCommandedActor`! `ReferDestructorNullOut` never scrubs `pCommandingActor`. `C` is freed.
- **T3:** On the next frame tick (`HighProcess.cpp:640 pCommandingActor->IsInCombat(1)` / `Actor.cpp:4605` / `HUDInfoMenu.cpp:311`) or on `save` (`MiddleHighProcess::SaveGame:1905 pCommandingActor->GetFormID()`), `Oblivion64.exe` dereferences freed `C` -> deterministic `0xC0000005` UAF.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `ReanimateEffect::Finish` (`ReanimateEffect.cpp:122`, passes `abClearCommandingActor = false` even on normal dispel); `SummonCreatureEffect::Finish` (`SummonCreatureEffect.cpp:82-101`, uses `pTarget` as `pownerActor` rather than `pCaster`, so `SummonCreatureEffect` is safe when `pTarget` is the caster, though `ReferDestructorNullOut` still misses `pCommandingActor` if `pSummonedCreature` survives).
- **Sink Call-Site Siblings:** `Actor.cpp:4605,8970,14346`, `HighProcess.cpp:640,668,10666,10672,10854,10858`, `ProcessLists.cpp:774`, `SpectatorPackage.cpp:921,924`, `HUDInfoMenu.cpp:311`, `MiddleHighProcess.cpp:1905`.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- None for `CommandEffect` / `ReanimateEffect` with a dynamic `0xFFxxxxxx` caster: `ActiveEffect::CheckDeletedCaster` unconditionally clears `this->pCaster = 0` before `Dispel(true)` runs `Finish()`, and `ReferDestructorNullOut` has zero scrub logic for `pCommandingActor`. Even `pPlayer` cannot hit this as caster (never freed), so the trigger requires a non-player `0xFFxxxxxx` caster (e.g., spawned/leveled NPC or `PlaceAtMe` caster) commanding or reanimating a surviving actor.

---

## EVIDENCE_PACKET: PKT-w81c5mh-07

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81c5mh-07`
- **Merged Stage-1 Leads:** `["w8_1c5_mh-L11"]`
- **Playbook Rule & Axes:** `PB-003`, `PB-001` (`SAVELOAD_SYMMETRY`, `RAW_PTR_LIFETIME`)
- **Primary Location & Symbol:** `src/Oblivion/AI/MiddleHighProcess.cpp:3084-3156, 2113-2118, 3074-3079, 1928-1934, 1971-1973` (`MiddleHighProcess::Revert`, `LoadGame`, `InitLoadGame`, `SaveGame`)
- **Impact Class:** `UAF_CRASH`
- **`pr_relation`:** `NONE` *(Untouched by open PRs or tracked `G-*`/`S-*` issues.)*

### Block 2: Defect Claim & Violated Engine Invariant
`MiddleHighProcess::Revert` clears `pCurrentFurniture`, `pCommandingActor`, `pLastBoundWeapon`, and `pCurrentWeaponEffect`, but **omits** three raw non-refcounted form/target pointers: `pCurrentSpell` (`MagicItem*`), `pCurrentPackageSpell` (`MagicItem*`), and `pDesiredTarget` (`MagicTarget*`). Because `MobileObject::Revert` (`MobileObject.cpp:391-400`) keeps `pCurrentProcess` alive on enabled non-deleted persistent actors across save-load and world reset, any persistent actor that held a Session-A created `0xFFxxxxxx` `MagicItem*` (crafted spell/potion/enchantment) or `0xFFxxxxxx` `MagicTarget*` retains dangling pointers into freed Session-A memory whenever Session B does not overwrite them (unmodified actor in target save, New Game after Exit-to-Main-Menu, or `< 0x71` saves for `pCurrentPackageSpell`), crashing in `SaveGame`, `ProcessFlee`, `ProcessChooseSpell`, or `Actor::UpdateMagic`.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

`src/Oblivion/AI/MiddleHighProcess.h:662-663, 690`
```cpp
    MagicItem* pCurrentSpell;                      // 144. Name src: OR PDB
    MagicItem* pCurrentPackageSpell;               // 148. Name src: OR PDB
```
```cpp
    MagicTarget* pDesiredTarget;        // 178. Name src: OR PDB
```

`src/Oblivion/AI/MobileObject.cpp:390-401` (`pCurrentProcess` survives `Revert` on live persistent actors)
```cpp
    TESObjectREFR::Revert(aiFlags);
    if (pCurrentProcess)
        // BaseProcess::Unk_101
        this->pCurrentProcess->Revert(aiFlags, this);
    if (pSaveLoadGame->GetRevertAfter() && pSaveLoadGame->GetRevertingCurrentChanges()
        && pCurrentProcess && (GetDisabled() || GetDelete()))
    {
        g_processManager.RemoveReference(this, (PROCESS_TYPE)pCurrentProcess->GetProcessLevel());
        delete pCurrentProcess;
        pCurrentProcess = 0;
    }
}
```

`src/Oblivion/AI/MiddleHighProcess.cpp:3108-3156` (`Revert` clears siblings but omits `pCurrentSpell`, `pCurrentPackageSpell`, `pDesiredTarget`)
```cpp
    if (pSaveLoadGame->GetRevertBefore())
    {
        if ((aiFlags & CHANGE_REFR_ANIMATION) && pAnimation)
            this->pAnimation->Revert((Actor*)pmob);
        ActiveEffect::RevertActiveEffectList(pActiveEffectList, pactor);
        if (pactor)
            EndMoveMessage(pactor);
        bWantWeaponDrawn = 0;
        SetSitSleepState(pactor, SIT_SLEEP_NORMAL, 0, 0x7F);
        pCurrentFurniture = 0;
        cCurrentFurnitureIndex = 0x7F;
        DeadDetectList.RemoveAll();
        bWeaponBow = 0;
        bWeaponStaff = 0;
        iSoul = -1;
        pCommandingActor = 0;
        pLastBoundWeapon = 0;
        fWeaponValue = -1.0f;
        pPathSystem = 0;
        iRunOnceProcedureIndex = 0;
        bWeaponDrawn = 0;
        iNumberItemsActivate = 0;
        fPursueTimer = 0.0f;
        bBeenAttacked = 0;
        fTorchEvalTimer = 0.0f;
        eUseItem = POTYPE_NONE;
        fEquippedWeight = 0.0f;
        bCheckMagicNode = 0;
        pCurrentWeaponEffect = 0;
        fAlphaMult = 1.0f;
        fScriptRefractPower = 0.0f;
        uiFlareFlags = 0;
        bRefreshFlareFlags = false;
        bDoneOnce = 1;
        fEssentialDownTimer = 0.0f;
        bPickPocketed = 0;
        bDoneClothesChange = 0;
        bRefreshMagicShaderEffects = false;
        pSavedAquireObject = 0;
        bDetectLifeDetected = 0;
        RefListChairBed.RemoveAll();
        if (pAttachedArrowList)
        {
            this->pAttachedArrowList->RemoveAll();
            delete pAttachedArrowList;
            pAttachedArrowList = 0;
        }
    }
```

`src/Oblivion/AI/MiddleHighProcess.cpp:1927-1934, 1970-1974` (`SaveGame` virtual-call deref sinks)
```cpp
        UInt32 icurrentSpellID = 0;
        if (pCurrentSpell)
            icurrentSpellID = ((MagicItem*)pCurrentSpell)->GetMagicItemFormID();
        pSaveLoadGame->SaveNumericID(&icurrentSpellID, 4);
        UInt32 idesiredTargetID = 0;
        if (pDesiredTarget)
            idesiredTargetID = pDesiredTarget->GetMagicTargetFormID();
        pSaveLoadGame->SaveNumericID(&idesiredTargetID, 4);
```
```cpp
        if (pSaveLoadGame->GetCurrentVersion() >= 0x71)
        {
            UInt32 icurrentPackageSpellID = 0;
            if (pCurrentPackageSpell)
                icurrentPackageSpellID = ((MagicItem*)pCurrentPackageSpell)->GetMagicItemFormID();
            pSaveLoadGame->SaveNumericID(&icurrentPackageSpellID, 4);
        }
```

`src/Oblivion/AI/MiddleHighProcess.cpp:2113-2118, 3074-3079` (`< 0x71` version skip for `pCurrentPackageSpell`)
```cpp
    if (pSaveLoadGame->GetCurrentVersion() >= 0x71)
    {
        UInt32 icurrentPackageSpellID;
        pSaveLoadGame->LoadNumericID(&icurrentPackageSpellID, 4);
        pCurrentPackageSpell = (MagicItem*)(uintptr_t)icurrentPackageSpellID;
    }
```
```cpp
    if (pSaveLoadGame->GetCurrentVersion() >= 0x71)
    {
        UInt32 icurrentPackageSpellID = (UInt32)(uintptr_t)pCurrentPackageSpell;
        if (icurrentPackageSpellID)
            pCurrentPackageSpell = (MagicItem*)MagicItem::GetMagicItemByNumericID(icurrentPackageSpellID);
    }
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Write Sites | `Actor.cpp:2463-2478,7205,10275,11504,11596,12828`; `MiddleHighProcess.cpp:173` | `NO` | Stores raw `MagicItem*` (including `0xFFxxxxxx` crafted potions/spells/enchantments) and `MagicTarget*` (including `0xFFxxxxxx` actors and `NonActorMagicTarget`). |
| Teardown Sink 1 | `MiddleHighProcess::Revert` (`MiddleHighProcess.cpp:3084-3156`) | `NO` | Omits `pCurrentSpell = 0`, `pCurrentPackageSpell = 0`, `pDesiredTarget = 0`. |
| Teardown Sink 2 | `ProcessLists::ReferDestructorNullOut` (`ProcessLists.cpp:3606-3609`) | `PARTIAL` | Scrubs `pDesiredTarget` only for `apActor->IsActor()` in lists `0..4` (skips `pPlayer`, non-actor `MagicTarget`s, and never scrubs `pCurrentSpell` / `pCurrentPackageSpell`). |
| Deref Sinks | `MiddleHighProcess::SaveGame:1929,1933,1972`; `ProcessFlee:3817`; `ProcessChooseSpell:1472`; `Actor.cpp:5317`; `HighProcess.cpp:5436,9148` | `NO` | Virtual calls `GetMagicItemFormID()`, `GetMagicTargetFormID()`, `IsLoaded()`, `GetCostliestEffect()` on dangling pointers. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** In Session A (`Oblivion64.exe --guard-heap 1`), `pPlayer` (or a persistent NPC in `HighProcess`/`MiddleHighProcess`) holds a `0xFFxxxxxx` crafted potion/spell/enchantment in `pCurrentSpell` (e.g., via `Actor::DrinkPotion` / `Actor::AttackHandling` at `Actor.cpp:2463-2478, 11596, 12828`) and/or a `0xFFxxxxxx` summoned creature in `pDesiredTarget` (`Actor.cpp:2464`).
- **T1:** Load Session B (a save where that persistent NPC has no saved `MiddleHighProcess` change block, or load a pre-`0x71` save for `pCurrentPackageSpell`, or Exit-to-Main-Menu -> New Game where `pPlayer` / persistent actors revert). `TESSaveLoadGame` deletes all Session-A `0xFFxxxxxx` created forms and invokes `Actor::Revert` -> `MobileObject::Revert` -> `MiddleHighProcess::Revert`.
- **T2:** `MiddleHighProcess::Revert` (`:3108-3156`) never clears `pCurrentSpell`, `pCurrentPackageSpell`, or `pDesiredTarget`, and `MobileObject::Revert` (`:394-400`) keeps `pCurrentProcess` alive on enabled persistent actors.
- **T3:** Next `SaveGame` (`MiddleHighProcess.cpp:1929, 1933, 1972`) or AI spell evaluation (`Actor.cpp:5317`, `HighProcess.cpp:5436`) makes a virtual call on the freed Session-A `MagicItem*` / `MagicTarget*` -> deterministic `0xC0000005` UAF under `--guard-heap 1`.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `pCurrentFurniture` and `pCommandingActor` ARE cleared in `MiddleHighProcess::Revert` (`:3118, :3124`), proving the omission of `pCurrentSpell`, `pCurrentPackageSpell`, and `pDesiredTarget` is an oversight.
- **Sink Call-Site Siblings:** `HighProcess.cpp:5434-5445, 9146-9161`, `Actor.cpp:5158-5159, 5312-5326`, `MiddleHighProcess.cpp:1470-1481, 3815-3826`.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- For `pPlayer`, `LoadGame` always loads a `PlayerCharacter` record (`>= 0x71` on modern v1.2 saves), which overwrites `pCurrentSpell`, `pDesiredTarget`, and `pCurrentPackageSpell` during `LoadGame`; thus for `pPlayer` the bug requires either (a) a pre-`0x71` save (for `pCurrentPackageSpell`), (b) Exit-to-Main-Menu + New Game (if `pPlayer`'s process is reverted rather than recreated), or (c) runtime deletion of a `0xFFxxxxxx` `MagicItem` / `pDesiredTarget` without `LoadGame`. For persistent NPCs whose process was promoted to `MiddleHigh`/`High` in Session A but had no change record in Session B, `Revert` runs without `LoadGame`, leaving all three fields dangling immediately.

---

## EVIDENCE_PACKET: PKT-w81c5mh-08

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81c5mh-08`
- **Merged Stage-1 Leads:** `["w8_1c5_mh-L13"]`
- **Playbook Rule & Axes:** `PB-004`, `PB-003` (`BUFFER_ARITHMETIC`, `SAVELOAD_SYMMETRY`, `MOD_LIMITS`)
- **Primary Location & Symbol:** `src/Oblivion/AI/MiddleHighProcess.cpp:1828-1866, 1945-1966` (`MiddleHighProcess::GetSaveSize`, `MiddleHighProcess::SaveGame`)
- **Impact Class:** `SAVE_CORRUPTION` (and ~64 KB heap buffer overflow in `TESSaveLoadGame::m_pBuffer`)
- **`pr_relation`:** `NONE` *(Companion to `S-1` `ExtraDataList`, `S-59` `TESSaveLoadGame::SaveGame`, `S-85` `InventoryChanges`, and `S-138` `PlayerCharacter::GetSaveSize`; covers the `MiddleHighProcess` / `HighProcess` NPC save-size accumulator and `DeadDetectList` `UInt16 icount` truncation.)*

### Block 2: Defect Claim & Violated Engine Invariant
`MiddleHighProcess::GetSaveSize` returns `UInt16` and accumulates `MiddleLowProcess::GetSaveSize`, `pRunOncePackage->GetSaveSize()`, `Animation::GetAnimationSaveSize`, `ActiveEffect::GetActiveEffectListSaveSize`, and `DeadDetectList.ItemsInList() * 4` into `UInt16 isize` without overflow protection (and `HighProcess::GetSaveSize` adds `pDetectedActorList->ItemsInList() * 0xD` into the same `UInt16`). Simultaneously, `MiddleHighProcess::SaveGame` writes all `DeadDetectList` entries unconditionally while storing the count in `UInt16 icount` (`:1948-1960`). When an NPC's active effects + animation + `DeadDetectList` exceed `65,535` bytes, `isize` wraps modulo `65,536`, causing `TESSaveLoadGame::CreateBuffer(isize)` to allocate a severely undersized heap buffer that `SaveGame` overflows by ~64 KB and corrupts `.ess` record framing.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

`src/Oblivion/AI/MiddleHighProcess.cpp:1828-1866`
```cpp
UInt16 MiddleHighProcess::GetSaveSize(UInt32 aiFlags, MobileObject* pmob)
{
    Actor* pactor = dynamic_cast<Actor*>((MobileObject*)pmob);
    UInt16 isize = MiddleLowProcess::GetSaveSize(aiFlags, pmob);
    UInt16 base = isize;
    if (pSaveLoadGame->UseSaveGameBlocks())
        isize += 6;
    isize += 2;
    if (pSaveLoadGame->GetCurrentVersion() >= 0x34)
        isize += 5;
    if (pSaveLoadGame->GetCurrentVersion() >= 0x4D)
        isize += 4;
    if (aiFlags & CHANGE_ACTOR_RUNONCE_PACKAGE)
    {
        isize += 4;
        if (pRunOncePackage)
            isize += this->pRunOncePackage->GetSaveSize() + 5;
    }
    isize += 0x33;
    if (aiFlags & CHANGE_REFR_ANIMATION)
        isize += Animation::GetAnimationSaveSize(pmob, pAnimation);
    isize += ActiveEffect::GetActiveEffectListSaveSize((BSSimpleList<ActiveEffect*>*)pActiveEffectList, pactor) + 8;
    if (pSaveLoadGame->GetCurrentVersion() >= 0x45)
        isize += 1;
    if (pSaveLoadGame->GetCurrentVersion() >= 0x49)
        isize += 2;
    if (pSaveLoadGame->GetCurrentVersion() >= 0x65)
    {
        isize += 0xA;
        UInt32 count = DeadDetectList.ItemsInList();
        isize += count * 4;
    }
    if (pSaveLoadGame->GetCurrentVersion() >= 0x6D)
        isize += 1;
    if (pSaveLoadGame->GetCurrentVersion() >= 0x71)
        isize += 4;
    LOG_SAVE_SIZE(isize - base, OBLIVION_SRC_LINE(0x19AB, 0x19A5, 0x199C), ".\\AI\\MiddleHighProcess.cpp");
    return isize;
}
```

`src/Oblivion/AI/MiddleHighProcess.cpp:1944-1966`
```cpp
        if (pSaveLoadGame->GetCurrentVersion() >= 0x65)
        {
            pSaveLoadGame->SaveGameData(&fPursueTimer, 4);
            pSaveLoadGame->SaveGameData(&fTorchEvalTimer, 4);
            UInt16 icount = 0;
            UInt16* pcount = (UInt16*)pSaveLoadGame->GetBufferPointer();
            pSaveLoadGame->SaveGameData(&icount, 2);
            for (BSSimpleList<TESObjectREFR*>* plist = &DeadDetectList; plist; plist = plist->m_pkNext)
            {
                if (plist->IsEmpty())
                    break;
                UInt32 irefID = 0;
                TESObjectREFR* pref = plist->m_item;
                if (pref)
                    irefID = pref->GetFormID();
                pSaveLoadGame->SaveNumericID(&irefID, 4);
                icount++;
            }
            *pcount = icount;
#ifdef XENON  // saves are little-endian
            NiEndian::Swap16((char*)pcount, 1);
#endif
        }
```

`src/Oblivion/AI/HighProcess.cpp:1577-1595` & `src/Oblivion/AI/Actor.cpp:3360-3366`
```cpp
UInt16 HighProcess::GetSaveSize(UInt32 aiFlags, MobileObject* pmob)
{
    UInt16 isize = MiddleHighProcess::GetSaveSize(aiFlags, pmob);
    ...
    isize += pDetectedActorList->ItemsInList() * 0xD;
```
```cpp
UInt16 Actor::GetSaveSize(UInt32 aiFlags)
{
    UInt16 isize = MobileObject::GetSaveSize(aiFlags);
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Size Calc | `MiddleHighProcess::GetSaveSize` (`MiddleHighProcess.cpp:1828-1866`) | `NO` | Accumulates `ActiveEffectList` + `Animation` + `DeadDetectList * 4` into `UInt16 isize`. |
| Subclass Calc | `HighProcess::GetSaveSize` (`HighProcess.cpp:1577-1615`) | `NO` | Adds `pDetectedActorList * 0xD` into `UInt16 isize`. |
| Write Sink | `MiddleHighProcess::SaveGame` (`MiddleHighProcess.cpp:1947-1961`) | `NO` | Writes all `ActiveEffectList` & `DeadDetectList` bytes without bounds check; wraps `UInt16 icount` modulo `65,536`. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** On any `MiddleHighProcess` or `HighProcess` NPC (or `pPlayer`), accumulate `ActiveEffectList` entries (e.g., scripted/modded stackable spell effects, ~45–60 bytes per effect -> ~1,200 active effects) or `DeadDetectList` entries (`>= 16,384` detected corpses) so total `MiddleHighProcess` serialized size exceeds `65,535` bytes.
- **T1:** User executes `save`. `Actor::GetSaveSize` -> `MobileObject::GetSaveSize` -> `MiddleHighProcess::GetSaveSize` wraps `UInt16 isize` to a small remainder `R = total % 65536`.
- **T2:** `TESSaveLoadGame::CreateBuffer(R)` allocates an `R`-byte slab; `MiddleHighProcess::SaveGame` writes all `total` bytes into `m_pBuffer`, overflowing the heap allocation by `~64 KB` (`0xC0000005` under `--guard-heap 1`) and writing a truncated `.ess` record size header.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `HighProcess::GetSaveSize` (`HighProcess.cpp:1577-1615`), `Actor::GetSaveSize` (`Actor.cpp:3360-3410`), `S-1` (`ExtraDataList::GetSaveSize`), `S-59` (`TESSaveLoadGame::SaveGame`), `S-85` (`InventoryChanges::GetSaveSize`), `S-138` (`PlayerCharacter::GetSaveSize`).
- **Sink Call-Site Siblings:** `TESSaveLoadGame::SaveGame` (`CreateBuffer` + `SaveForm` record length header is `UInt16` in vanilla `.ess` format; `pcount` in `SaveGame:1949` is safe from buffer reallocation per `FP-008`, so the bug is strictly `UInt16` wraparound).

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- This shares the same architectural `UInt16` `GetSaveSize` ceiling as `S-1`/`S-59`/`S-85`/`S-138`; Stage-3 should decide whether to mint a standalone `S-*` row for `MiddleHighProcess`/`HighProcess` (which is reachable via `ActiveEffectList` stacking on any NPC even with empty inventory/extra data) or link it as a companion to `S-138` / `S-59`.

---

## EVIDENCE_PACKET: PKT-w81c5mh-09

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81c5mh-09`
- **Merged Stage-1 Leads:** `["w8_1c5_mh-L15"]`
- **Playbook Rule & Axes:** `PB-004`, `PB-012` (`BUFFER_ARITHMETIC`, `SAVELOAD_SYMMETRY`)
- **Primary Location & Symbol:** `src/Oblivion/AI/MiddleHighProcess.cpp:1133-1152, 2025-2027, 5187, 5319-5332` (`MiddleHighProcess::AddToProcedureIndexRunning`, `MiddleHighProcess::LoadGame`, `MiddleHighProcess::Update`)
- **Impact Class:** `HEAP_STACK_OVERFLOW` (OOB `.data`/memory read crash `0xC0000005`)
- **`pr_relation`:** `NONE` *(Untouched by open PRs or existing `G-*`/`S-*` issues. Note: the `CreatePackage` null-deref sub-claim from Stage-1 was disproved because `TESSaveLoadGame::CreatePackage` at `TESSaveLoadGame.cpp:6075-6100` has a `default: new TESPackage()` fallback.)*

### Block 2: Defect Claim & Violated Engine Invariant
`MiddleHighProcess::iRunOnceProcedureIndex` (signed `SInt32`) is used directly as an array index into `Procedure_Action[ePROCEDURE_TYPE][GetProcedureIndexPackingRunning()]` (`MiddleHighProcess.cpp:5187`, `HighProcess.cpp:6089`, `Actor.cpp:6241`). Two independent bugs allow `iRunOnceProcedureIndex` to become negative:
1. **`MiddleHighProcess::LoadGame` (`:2025-2027`):** Reads signed `SInt32 iRunOnceProcedureIndex` from `.ess` and checks only `>= Procedure::GetProcedureCount(...)` with **no `< 0` check**, accepting arbitrary negative integers (e.g., `-0x20000000`) and faulting immediately on the first AI frame after load.
2. **`MiddleHighProcess::AddToProcedureIndexRunning` (`:1133-1152`):** When `pRunOncePackage != nullptr`, decrements `iRunOnceProcedureIndex += ainumb` (`:1138`), then clamps `if ((SInt32)this->iCurrentProcedureIndex < 0) this->iCurrentProcedureIndex = 0;` (`:1141-1142`) instead of clamping `iRunOnceProcedureIndex`! Reaching any negative step at index `0` (including the missing `break;` fallthrough from `case 10: ProcessFlee` into `case 44:` at `MiddleHighProcess.cpp:5319-5330` or `HighProcess.cpp:3661` `-2`) drives `iRunOnceProcedureIndex` negative and reads `Procedure_Action[type][-1]` out-of-bounds.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

`src/Oblivion/AI/MiddleHighProcess.h:612`
```cpp
    SInt32 iRunOnceProcedureIndex;                  // CC. Name src: OR PDB
```

`src/Oblivion/AI/MiddleHighProcess.cpp:1133-1152`
```cpp
void MiddleHighProcess::AddToProcedureIndexRunning(Actor* apActor, SInt32 ainumb)
{
    TESPackage* pPack = GetPackageThatIsRunning();
    SetAnimationActiveFlag(0);
    if (pRunOncePackage)
        iRunOnceProcedureIndex += ainumb;
    else
        iCurrentProcedureIndex += ainumb;
    if ((SInt32)this->iCurrentProcedureIndex < 0)
        this->iCurrentProcedureIndex = 0;
    if (pPack)
    {
        PACKAGE_PROCEDURE_TYPE ePROCEDURE_TYPE = pPack->ePROCEDURE_TYPE;
        SInt32 irange = Procedure::GetProcedureCount(ePROCEDURE_TYPE);
        if ((SInt32)GetProcedureIndexPackingRunning() >= irange)
        {
            SetProcedureIndexRunning(irange - 1);
            UInt32 procedureIndex2 = pPack->ePROCEDURE_TYPE;
            if (Procedure_Action[procedureIndex2][GetProcedureIndexPackingRunning()] == 0x2C)
                Script::SetActionFlag(pPack, apActor->GetExtra(), 0x400);
        }
    }
}
```

`src/Oblivion/AI/MiddleHighProcess.cpp:2014-2029`
```cpp
    if (aiFlags & CHANGE_ACTOR_RUNONCE_PACKAGE)
    {
        UInt32 ipackageID;
        UInt8 cpacktype;
        pSaveLoadGame->LoadNumericID(&ipackageID, 4);
        if (ipackageID)
        {
            pSaveLoadGame->LoadGameData(&cpacktype, 1);
            if (!actor)
                MessageHandler::pHandler->Assert("Package being created on non-actor!");
            TESPackage* ppack = pSaveLoadGame->CreatePackage(ipackageID, actor, cpacktype);
            ppack->LoadGame();
            pRunOncePackage = ppack;
            pSaveLoadGame->LoadGameData(&iRunOnceProcedureIndex, 4);
            if (this->iRunOnceProcedureIndex >= Procedure::GetProcedureCount(this->pRunOncePackage->GetProcedureType()))
                this->iRunOnceProcedureIndex = 0;
        }
    }
```

`src/Oblivion/AI/MiddleHighProcess.cpp:5185-5187, 5319-5333` (OOB deref sink & `case 10 -> case 44` fallthrough)
```cpp
        SInt32 index = pPack->ePROCEDURE_TYPE;
        switch (Procedure_Action[index][GetProcedureIndexPackingRunning()])
```
```cpp
        case 10:
            ProcessFlee(apActor);
        case 44:
            if (pPack->GetPackType() == 3 || pPack->GetPackType() == 4)
            {
                AddToProcedureIndexRunning(apActor, -1);
                return;
            }
            if (!pPack->IsActorAtLocation(apActor, false, -1.0f))
            {
                AddToProcedureIndexRunning(apActor, -1);
                return;
            }
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Load Entry | `MiddleHighProcess::LoadGame` (`MiddleHighProcess.cpp:2025-2027`) | `NO` | Signed `>= GetProcedureCount(...)` omits `< 0` check on untrusted `.ess` `SInt32`. |
| Runtime Mutator | `MiddleHighProcess::AddToProcedureIndexRunning` (`MiddleHighProcess.cpp:1137-1142`) | `NO` | Clamps `iCurrentProcedureIndex < 0`, leaving negative `iRunOnceProcedureIndex` unclamped. |
| Negative Callers | `MiddleHighProcess.cpp:2415,2595,5325,5330`; `HighProcess.cpp:2280,2581,3597,3661(-2),3768,4163,6306-6325,6666,7088` | `NO` | Pass `-1` / `-2` while `pRunOncePackage` may be active at index `0` or `1`. |
| OOB Read Sinks | `MiddleHighProcess.cpp:5187`; `HighProcess.cpp:6089,1928,1934,4328,4433,5693,6298`; `Actor.cpp:6241,11015,11160` | `NO` | Direct `Procedure_Action[index][GetProcedureIndexPackingRunning()]` indexing with signed negative index. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **Path A (Save-load arbitrary OOB read crash):**
  - **T0:** In a `.ess` save containing an actor with `CHANGE_ACTOR_RUNONCE_PACKAGE` set (`ipackageID != 0`), set the 4-byte `iRunOnceProcedureIndex` field to `-0x20000000` (`0xE0000000`).
  - **T1:** Load the save in `Oblivion64.exe`. `MiddleHighProcess::LoadGame` (`:2025-2027`) loads `iRunOnceProcedureIndex = -0x20000000`; signed check `-0x20000000 >= count` is false, so the negative index is preserved.
  - **T2:** On the first AI update tick (`HighProcess::Update:6089` or `MiddleHighProcess::Update:5187`), `Procedure_Action[index][-0x20000000]` reads 2 GB below `.data` -> deterministic `0xC0000005` read AV.
- **Path B (Gameplay underflow via unclamped `AddToProcedureIndexRunning`):**
  - **T0:** An actor executes a `pRunOncePackage` at `iRunOnceProcedureIndex == 0` (or `1` for `-2`) and hits a negative step (`AddToProcedureIndexRunning(apActor, -1)` — e.g., `ProcessActivate:2595` failed activate, or `case 10 -> case 44` fallthrough `:5325/:5330`).
  - **T1:** `AddToProcedureIndexRunning` (`:1138-1142`) sets `iRunOnceProcedureIndex = -1` and only clamps `iCurrentProcedureIndex`.
  - **T2:** Next frame reads `Procedure_Action[index][-1]` out-of-bounds (interpreting the preceding `.data` procedure array's last element as the next `PROCEDURE` opcode).

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** Check `BaseProcess::LoadGame` / `LowProcess::LoadGame` for `iCurrentProcedureIndex >= Procedure::GetProcedureCount(...)` missing `< 0` check as well!
- **Sink Call-Site Siblings:** `HighProcess.cpp:1928,1934,4328,4433,5693,6089,6298`, `Actor.cpp:6241,11015,11160`, `MiddleHighProcess.cpp:1151,2176,4901,5048,5187`.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- Path B (`-1` in-gameplay OOB read) reads 4 bytes before `Procedure_*` inside `.data` (another procedure table's `PROCEDURE_DONE` `0x2C`), which corrupts AI state / infinite-loops rather than immediately faulting on unmapped memory; Path A (`.ess` `LoadGame:2025-2027` missing `< 0` check) produces an immediate, deterministic `0xC0000005` AV on arbitrary negative `SInt32`. Both are fixed by the exact same 2-line `< 0` clamp in `AddToProcedureIndexRunning` and `LoadGame`.
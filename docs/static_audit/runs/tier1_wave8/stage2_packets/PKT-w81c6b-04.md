## EVIDENCE_PACKET: PKT-w81c6b-04

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81c6b-04`
- **Merged Stage-1 Leads:** `["w8_1c6_b-L07"]`
- **Playbook Rule & Axes:** `PB-001` (`RAW_PTR_LIFETIME`, `SAVELOAD_SYMMETRY`)
- **Primary Location & Symbol:** `src/Oblivion/AI/FleePackage.h:100-102` (`FleePackage::pTeleportDoor`, `pActorRunTo`, `pActorList`), `src/Oblivion/AI/FleePackage.cpp:240-258, 355-378, 424-478`
- **Impact Class:** `UAF_CRASH` / `SAVE_CORRUPTION`
- **`pr_relation`:** `NONE` *(Not tracked in `G-154..G-189` or `S-1..S-151`; distinct from `S-108` which covers `ExtraPackage::pTarg` and `ExtraFollower::pActorlist`.)*

### Block 2: Defect Claim & Violated Engine Invariant
`FleePackage` caches three raw non-refcounted pointers: `TESObjectREFR* pTeleportDoor`, `Actor* pActorRunTo`, and `BSSimpleList<Actor*> pActorList`. Every pointee teardown path must clear all holders before freeing the target reference.
1. **`pTeleportDoor` has zero teardown scrubbers in the entire codebase:** Neither `TESObjectREFR::~TESObjectREFR()`, `ProcessLists::ReferDestructorNullOut()`, nor `ClearPackageReference()` ever inspects or clears `FleePackage::pTeleportDoor`. Furthermore, `EvaluateReferenceforTeleportDoor()` (`FleePackage.cpp:357`) only filters `!apRef->GetTemporary()` (`FORM_Temporary` `0x4000`, NOT `0xFFxxxxxx` dynamic refs per `FP-010`), allowing dynamically placed/scripted teleport doors (e.g., Oblivion Gate portals or `PlaceAtMe`/mod doors with `ExtraTeleport`) to be stored in `pTeleportDoor` and later destroyed/evicted via `pcb`.
2. **`pActorRunTo` & `pActorList` miss non-running/disabled holders:** `ReferDestructorNullOut()` (`ProcessLists.cpp:3583-3589`) only scrubs `pActorRunTo` and `RemoveFleeTarget` on actors in `ProcessLists[0..4]` whose currently running `GetCurrentPackage()` is `PTYPE_FLEE`, missing disabled actors or `FleePackage` instances shelved in `ExtraPackage`. Subsequent `FleePackage::SaveGame()` (`:240-258`) or `CalculateFleePointInterior/Exterior` (`:449, 476`) dereferences freed memory (`0xC0000005`).

### Block 3: Verbatim Primary & Multi-Hop Code Slices

```cpp
// src/Oblivion/AI/FleePackage.h:99-105
private:
    BSSimpleList<Actor*> pActorList;   // 54 actors, form IDs until resolved. Name src: OR PDB
    TESObjectREFR* pTeleportDoor;                 // 5C reference. Name src: OR PDB
    Actor* pActorRunTo;                 // 60 actor. Name src: OR PDB
    bool bknowstarget;                    // 64. Name src: OR PDB
    bool busehorse;                    // 65. Name src: OR PDB
```

```cpp
// src/Oblivion/AI/FleePackage.cpp:355-378 (GetTemporary checks 0x4000, NOT 0xFFxxxxxx)
bool FleePackage::EvaluateReferenceforTeleportDoor(TESObjectREFR* apRef, intptr_t aiFilterData)
{
    if (!apRef || apRef->GetDelete() || apRef->GetTemporary() || apRef->GetDisabled())
        return false;
    PACKAGE_OBJECT_TYPE eUseItem = POTYPE_NONE;
    if (aiFilterData && apRef->GetObjectReference() != pJailMarker)
    {
        SInt32 fdistance;
        if (pcombatActor && pcombatActor->GetInterior())
            fdistance = 128;
        else
            fdistance = 800;
        if (apRef->GetTeleport() && apRef->GetDistanceFromReference(pcombatActor) > (float)fdistance)
        {
            REFR_LOCK* pLock = apRef->GetLock();
            if (pLock && pLock->IsLocked() && !apRef->IsAnOwner((Actor*)aiFilterData, true))
            {
                if (!pLock->pKey || !((Actor*)aiFilterData)->HasObjects(pLock->pKey, POTYPE_NONE, 1, 0, eUseItem))
                    return false;
            }
            pstaticTeleportDoor = apRef;
            return true;
        }
    }
    return false;
}
```

```cpp
// src/Oblivion/AI/FleePackage.cpp:424-451 & 464-478 (writes & derefs pTeleportDoor)
            pTeleportDoor = 0;
            if (abusedoor && apActor->GetRefPersists() && PathAvoider::GetActorUsesSmartAvoidance(apActor))
                pDataHandler->EnumReferencesCloseToPoint(apActor->GetParentCell(), apActor->GetLocationOnReference(), 4000.0f, apActor->GetLocationOnReference(), 4000.0f,
                    EvaluateReferenceforTeleportDoor, (intptr_t)apActor);
            pcombatActor = 0;
            if (pstaticTeleportDoor)
            {
                this->pTeleportDoor = pstaticTeleportDoor;
                pstaticTeleportDoor = 0;
            }
            if (!this->pTeleportDoor)
            {
                // ...
            }
            else
                fleepoint = ((TESObjectREFR*)this->pTeleportDoor)->GetLinkedDoorTeleportPosition();
// ... CalculateFleePointExterior:
        if (pstaticTeleportDoor)
        {
            pTeleportDoor = pstaticTeleportDoor;
            pstaticTeleportDoor = 0;
            fleepoint = pTeleportDoor->GetLinkedDoorTeleportPosition();
        }
```

```cpp
// src/Oblivion/AI/FleePackage.cpp:233-260 (SaveGame derefs pActorList, pActorRunTo, pTeleportDoor)
void FleePackage::SaveGame()
{
    TESPackage::SaveGame();
    SAVE_BLOCK_BEGIN_LOG();
    UInt16 icount = 0;
    UInt16* pcount = (UInt16*)pSaveLoadGame->GetBufferPointer();
    pSaveLoadGame->SaveGameData(&icount, 2);
    for (BSSimpleList<Actor*>* plist = &pActorList; plist && (!plist->IsEmpty()); plist = plist->m_pkNext)
    {
        TESForm* pform = (TESForm*)plist->m_item;
        UInt32 iactorID = pform->GetFormID();
        SaveNumericID(&iactorID, 4);
        icount++;
    }
#ifdef XENON  // saves are little-endian
    *pcount = SwapSaveUInt16(icount);
#else
    *pcount = icount;
#endif
    UInt32 iactorRunToID = 0;
    if (pActorRunTo)
        iactorRunToID = this->pActorRunTo->GetFormID();
    SaveNumericID(&iactorRunToID, 4);
    UInt32 iteleportDoorID = 0;
    if (pTeleportDoor)
        iteleportDoorID = this->pTeleportDoor->GetFormID();
    SaveNumericID(&iteleportDoorID, 4);
```

```cpp
// src/Oblivion/AI/ProcessLists.cpp:3224-3234 & 3583-3589 (pTeleportDoor NEVER scrubbed)
static inline void ClearPackageReference(TESPackage* apPackage, TESObjectREFR* apRef, Actor* apActor)
{
    if (apPackage && apPackage->GetIsCreated() && apPackage->GetPackType() != PTYPE_COMBAT)
    {
        if (apPackage->GetPackageTarget() && apPackage->GetPackageTarget()->GetTargReference() == apRef)
            apPackage->SetPackageTarget(0);
        if (apPackage->GetLocationReference(apActor) == apRef)
            apPackage->SetPackageLocation(0);
    }
}
// ... inside ReferDestructorNullOut:
            if (pactor->IsFleeing(false))
            {
                TESPackage* pcurrentpack = pactor->GetCurrentPackage();
                if (pcurrentpack && pcurrentpack->GetPackType() == PTYPE_FLEE && ((FleePackage*)pcurrentpack)->pActorRunTo == apActor)
                    ((FleePackage*)pcurrentpack)->pActorRunTo = 0;
                pactor->RemoveFleeTarget((Actor*)apActor);
            }
```

```cpp
// src/TESShared/TESObjectREFR.cpp:3238-3243 (~TESObjectREFR only calls ReferDestructorNullOut if GetTargeted())
        if (!pDataHandler->GetClearingData())
        {
            if (GetTargeted())
                g_processManager.ReferDestructorNullOut(this);
            g_processManager.FinishMagicHitEffect(this);
        }
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Write (`pTeleportDoor`) | `FleePackage::CalculateFleePointInterior/Exterior` (`FleePackage.cpp:431, 474`) | `NO` | Stores raw `TESObjectREFR*` without setting `GetTargeted()` or refcounting. |
| Sink (`~TESObjectREFR`) | `TESObjectREFR::~TESObjectREFR` (`TESObjectREFR.cpp:3238-3243`) | `NO` | Never scrubs `FleePackage::pTeleportDoor`, and skips `ReferDestructorNullOut` altogether unless `GetTargeted()` is set. |
| Sink (`ReferDestructorNullOut`) | `ProcessLists::ReferDestructorNullOut` (`ProcessLists.cpp:3583-3589`) | `PARTIAL` | Clears `pActorRunTo` and calls `RemoveFleeTarget` only for `IsFleeing(false)` actors in `ProcessLists[0..4]`; **never touches `pTeleportDoor`**, and skips disabled actors or `FleePackage` saved in `ExtraPackage`. |
| Sink (`HighProcess`) | `HighProcess.cpp:5501, 5621` | `PARTIAL` | Clears `pTeleportDoor = 0` only during normal door activation/arrival, not on external door destruction. |
| Caller (Save) | `FleePackage::SaveGame` (`FleePackage.cpp:240-258`) | `NO` | Dereferences `pActorList` items, `pActorRunTo`, and `pTeleportDoor` via `GetFormID()`. |
| Caller (AI) | `HighProcess.cpp:11405` (`GetTeleportDoor()`), `FleePackage::GetClosesActor` (`:102`) | `NO` | Returns dangling `pTeleportDoor` to HighProcess movement/activation; `GetClosesActor` calls `GetDistanceFromReference` on `pActorList` entries. |
| Thread | Main Thread only | `N/A` | All AI package evaluation, door deletion, and saving run on the Main Thread. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..T4`)
- **T0 (Setup):** A persistent NPC (`GetRefPersists() == true`) is in a cell containing a dynamically created/deletable teleport door `D` (`0xFFxxxxxx` ref with `ExtraTeleport`, e.g., an open Oblivion Gate portal or scripted/mod door) and enters combat with a pursuing actor, starting a `FleePackage` (`Actor.cpp:5147`).
- **T1 (Door cached):** `CalculateFleePointInterior` / `CalculateFleePointExterior` (`FleePackage.cpp:425-431, 468-474`) runs `EvaluateReferenceforTeleportDoor`, selects `D` (`GetTemporary()` is false on `0xFFxxxxxx` refs), and stores `pFlee->pTeleportDoor = D`.
- **T2 (Door destroyed / evicted):** Before the fleeing NPC reaches `D`, `D` is deleted/evicted (e.g., cell unload + `pcb` after player transitions away while the persistent NPC remains on `FleePackage`, or script/gate close deletes `D`). `TESObjectREFR::~TESObjectREFR` (`TESObjectREFR.cpp:3208-3248`) frees `D` without clearing `pFlee->pTeleportDoor`.
- **T3 (Alternate actor path):** Alternatively, a fleeing NPC is `Disable`d (removed from `ProcessLists[0..4]`) while fleeing from a `0xFFxxxxxx` summoned/placed pursuer `P` (or running to `0xFFxxxxxx` guard `G`), and `P`/`G` is evicted by `pcb`; `ReferDestructorNullOut` never visits the disabled NPC's `FleePackage`.
- **T4 (Crash):** Player runs `save test`. `FleePackage::SaveGame()` (`FleePackage.cpp:243/254/258`) calls `GetFormID()` on freed `D` (or freed `P`/`G`) -> immediate `0xC0000005` UAF under `--guard-heap 1` (or `HighProcess` dereferences `GetTeleportDoor()` on the next tick).

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `ExtraPackage::pTarg` and `ExtraFollower::pActorlist` (already tracked as `S-108`); `Actor::pAddMovementBlocked` (already tracked as `S-133`, exact same unscrubbed blocking-door `TESObjectREFR*` pattern).
- **Sink Call-Site Siblings:** Every `FleePackage::pTeleportDoor` reference in `src/` was grepped (16 total lines); only `HighProcess.cpp:5501, 5621` clear it during normal AI flow—zero destructor/eviction sinks clear it.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- Vanilla static `.esm` interior/exterior load doors are persistent plugin `TESObjectREFR` forms that are not freed by `pcb` mid-session; hitting the `pTeleportDoor` UAF requires a `0xFFxxxxxx` dynamic teleport door (such as a runtime-created Oblivion Gate or mod/script-created teleport door via `PlaceAtMe`/OBSE) being freed while a persistent NPC has it cached in `pTeleportDoor`.
- By contrast, the disabled-fleeing-actor path (persisting `FleePackage` with `0xFFxxxxxx` summoned/placed pursuer in `pActorList` or `pActorRunTo` across `Disable` + `pcb` + `save`) requires zero special doors and works with any vanilla summoned creature or `PlaceAtMe` NPC if `Disable` retains `FleePackage` (Stage-3 should double-check whether `Actor::Disable` calls `EndInterruptPackage()` — if it does, the `pActorList`/`pActorRunTo` disabled sub-path is blocked unless `FleePackage` is stored in `ExtraPackage`, leaving `pTeleportDoor` as the cleaner primary UAF).

---

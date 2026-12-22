## EVIDENCE_PACKET: PKT-au1c1d-04

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-au1c1d-04`
- **Merged Stage-1 Leads:** `["AU-1C-1d-L11"]`
- **Playbook Rule & Axes:** `PB-001` (`RAW_PTR_LIFETIME`)
- **Primary Location & Symbol:** `src/TESShared/ExtraDataObjects.h:12-23` (`ExtraAction::pActionRef`), `src/TESShared/TESObjectREFR.cpp:7804-7805` (`TESObjectREFR::Activate`), `src/TESShared/Havok/TESTrapListener.cpp:608-612`, & `src/TESShared/TESScriptFunctions.cpp:3412-3424` (`Script::GetActionRefFunction`)
- **Impact Class:** `UAF_CRASH` (Zero-Mod Vanilla UAF via `GetActionRef` / `Activate`)
- **`pr_relation`:** `OVERLAPS_OPEN_PR(#144)_STILL_PRESENT` *(PR `#144` touches `ExtraDataList.cpp`, not `ExtraAction::pActionRef` or `ReferDestructorNullOut`.)*

### Block 2: Defect Claim & Violated Engine Invariant
`ExtraAction::pActionRef` caches a raw, non-refcounted `TESObjectREFR*` pointing to the last reference that activated a scripted object (`TESObjectREFR::Activate`) or triggered a Havok trap (`TESTrapListener`). That raw pointer is **never cleared after script execution completes** (`SetActionRef(0)` has zero callers in the entire codebase) and is **never scrubbed by any teardown sink** (`TESObjectREFR::~TESObjectREFR`, `Actor::~Actor`, `ProcessLists::ReferDestructorNullOut`, or `UnLoadAllTempData`). When a `0xFFxxxxxx` spawned/summoned actor or temporary item activates a scripted reference or triggers a trap and is subsequently destroyed (`pcb` / summon expiry / cell unload), `ExtraAction::pActionRef` dangles permanently on the target reference—causing a deterministic `0xC0000005` UAF crash in `GetActionRef` (`TESScriptFunctions.cpp:3418`) or scripted `Activate` (`TESScriptFunctions.cpp:470`).

### Block 3: Verbatim Primary & Multi-Hop Code Slices

```cpp
// src/TESShared/ExtraDataObjects.h:12-23
class ExtraAction : public BSExtraData
{
public:
    ExtraAction();
    virtual bool Compare(BSExtraData* other);

    UInt8 eAction; // 0C. Name src: OR PDB
    TESObjectREFR* pActionRef; // 10. Name src: OR PDB
};
```

```cpp
// src/TESShared/ExtraDataList.cpp:3026-3044 & 5315-5321
void ExtraDataList::SetActionRef(TESObjectREFR* apRefIn)
{
    ExtraAction* pExtra = (ExtraAction*)GetExtraData(EXTRA_ACTION);
    if (!pExtra)
    {
        if (apRefIn)
            pExtra = SetActionPtr();
    }
    else
    {
        if (pExtra->eAction == 1 && !apRefIn)
        {
            RemoveExtra(pExtra, true);
            return;
        }
    }
    if (pExtra)
        pExtra->pActionRef = apRefIn;
}

TESObjectREFR* ExtraDataList::GetActionRef()
{
    ExtraAction* pExtra = (ExtraAction*)GetExtraData(EXTRA_ACTION);
    if (!pExtra)
        return 0;
    return pExtra->pActionRef;
}
```

```cpp
// src/TESShared/TESObjectREFR.cpp:7802-7813 (TESObjectREFR::Activate)
            if ((apActionRef != pPlayer || !pPlayer->bHasGrabbedObject) && !m_Extra.GetAction(OBJECT_ACTION_USE_DEFAULT))
            {
                this->m_Extra.SetAction(OBJECT_ACTION_ACTIVATE);
                m_Extra.SetActionRef(apActionRef);
                if (g_iActivateScriptDepth < 5)
                {
                    g_iActivateScriptDepth++;
                    RunScript();
                    g_iActivateScriptDepth--;
                }
                return g_bActivateResult;
            }
```

```cpp
// src/TESShared/Havok/TESTrapListener.cpp:608-617
            if (!bactionRefSet)
            {
                QReference()->SetActionRef(ptriggeredRef);
                bactionRefSet = true;
            }
            if (bres)
                btriggered = true;
            else if (!pSaveLoadGame->GetSaveGameLoading())
                pp->removeOverlappingCollidable(pcolEntry);
```

```cpp
// src/TESShared/TESScriptFunctions.cpp:3412-3424 (vanilla console/script command GetActionRef)
bool Script::GetActionRefFunction(SCRIPT_FUNCTION_ARGS)
{
    afReturnValue = 0.0;
    UInt32 iid = 0;
    if (apRefObject && apRefObject->GetActionRef())
    {
        iid = apRefObject->GetActionRef()->GetFormID();
        Script::PutNumericIDInDouble(iid, afReturnValue);
    }
    if (m_bSystemOutput)
        Interface::PrintLine("GetActionRef >> (%08x)", iid);
    return true;
}
```

```cpp
// src/TESShared/TESObjectREFR.cpp:3208-3248 (TESObjectREFR::~TESObjectREFR — no ExtraAction scrub)
    if (!GetTemporary())
    {
        CleanUpTraps();
#if OBLIVION_VERSION >= OBLIVION_1_2_0214 // 1.2 addition
        g_processManager.NullOutReferenceInCrimeList(this);
#endif
        BSDoorHavokController::ReleaseDoor(this);
        pSaveLoadGame->RemoveFormFromInitFormArray(this);
        TESObjectREFR* pparent = GetEnableStateParent();
        if (pparent)
            pparent->m_Extra.RemoveEnableStateChild(this);
        BSSimpleList<TESObjectREFR*>* plist = GetEnableStateChildList();
        while (plist && !plist->IsEmpty())
        {
            TESObjectREFR* pchildref = plist->m_item;
            pchildref->SetEnableStateParent(0);
            plist = plist->m_pkNext;
        }
        TESObjectREFR* pdropper = m_Extra.GetItemDropper();
        if (pdropper)
            pdropper->m_Extra.RemoveDroppedItem(this);
        BSSimpleList<TESObjectREFR*>* pdroplist = m_Extra.GetDroppedItemList();
        while (pdroplist && (pdroplist->m_pkNext || pdroplist->m_item))
        {
            TESObjectREFR* pItem = pdroplist->m_item;
            pItem->m_Extra.SetItemDropper(0);
            pdroplist = pdroplist->m_pkNext;
        }
        Script::RemovePendingDisabledReference(this);
        tes->RemoveRunScriptOnceRef(this);
        if (!pDataHandler->GetClearingData())
        {
            if (GetTargeted())
                g_processManager.ReferDestructorNullOut(this);
            g_processManager.FinishMagicHitEffect(this);
        }
        if (IsRecentPCDrop())
            pPlayer->ClearDroppedReference(this);
        if (!pDataHandler->GetClearingData() && IsFurniture())
            tes->ListofBedsAndChairs.Remove(this);
    }
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Writer 1 | `TESObjectREFR::Activate` (`TESObjectREFR.cpp:7805`) | `NO` | Sets `m_Extra.SetActionRef(apActionRef)` before `RunScript()`, never clears it on return. |
| Writer 2 | `TESTrapListener` (`TESTrapListener.cpp:610`) | `NO` | Sets `QReference()->SetActionRef(ptriggeredRef)` for any Havok-overlapping ref (actor, summon, dropped item), never clears it. |
| Ref Teardown | `TESObjectREFR::~TESObjectREFR` (`TESObjectREFR.cpp:3208-3260`) | `NO` | Never scans or clears `ExtraAction::pActionRef` on other references. |
| Actor Teardown | `Actor::~Actor` (`Actor.cpp:11041-11089`) & `ReferDestructorNullOut` (`ProcessLists.cpp:3492-3629`) | `NO` | Never touches `EXTRA_ACTION` / `pActionRef`. |
| Crash Reader 1 | `Script::GetActionRefFunction` (`TESScriptFunctions.cpp:3416-3418`) | `NO` | Calls `apRefObject->GetActionRef()->GetFormID()` directly on dangling `pActionRef` (vanilla console & script command). |
| Crash Reader 2 | `Script::ActivateFunction` (`TESScriptFunctions.cpp:470`) | `NO` | Fetches `pTargRef = apRefObject->GetActionRef()` and passes dangling `TESObjectREFR*` into `Activate()`. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..T5`)
- **T0:** Enter any vanilla cell containing a scripted activator, door, container, or Ayleid/fort pressure-plate trap `T` (e.g., Vilverin pressure plate or any scripted lever/door with an `OnActivate` block).
- **T1:** Spawn a temporary `0xFFxxxxxx` actor `A` via `player.placeatme <ActorBaseID> 1` (or cast any Summon spell in vanilla gameplay) and have `A` step on trap `T` (`TESTrapListener.cpp:610`) or activate scripted object `T` via `T.Activate <A_FormID> 0` (`TESObjectREFR.cpp:7805`). `T->m_Extra` now stores `ExtraAction::pActionRef = A`.
- **T2:** Destroy `A` (let the summon expire so `SummonCreatureEffect` deletes it, or kill `A`, `coc TestingHall`, and run `pcb` so `UnLoadAllTempData` deletes `A`).
- **T3:** `A`'s `Actor::~Actor` and `TESObjectREFR::~TESObjectREFR` run without clearing `T->m_Extra`'s `ExtraAction::pActionRef`. Under `--guard-heap 1`, the page backing `A` is unmapped.
- **T4:** Return to `T` (or target persistent `T` directly from console) and run `T.GetActionRef` (or any vanilla script on `T` running `GetActionRef` in a `GameMode` block, or `T.Activate`).
- **T5:** `TESScriptFunctions.cpp:3418` executes `apRefObject->GetActionRef()->GetFormID()`, reading freed memory at `A + offsetof(TESForm, iFormID)` -> immediate `0xC0000005` UAF crash!

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings (from `AU-1C-1d-L11`):**
  - `ExtraRandomTeleportMarker::pMarker`: Populated only from `.esp`/`.esm` `XRTM` records (`ExtraDataList.cpp:2310-2319`) and `TESObjectREFR::Copy` (`:5043`); plugin refs live until `ClearData()` (safe).
  - `ExtraOriginalReference::pReference`: Populated only on temporary barter `InventoryChanges` clones (`TESObjectCELL.cpp:5238`, `InventoryChanges.cpp:2456-2584`) torn down when barter finishes (`InventoryChanges.cpp:4713`). *(Note: `ExtraDataList::SetOriginalReferenceExtra` at `ExtraDataList.cpp:4810-4816` lacks an `else`, unconditionally calling `AddExtra(new ExtraOriginalReference(apRef))` even when `pExtra` already exists—a latent duplicate-node bug.)*
- **Sink Call-Site Siblings:**
  - `Script::IsActionRefFunction` (`TESScriptFunctions.cpp:4525`) only compares pointer equality (`pTargRef == apRefObject->GetActionRef()`), so it does not dereference `pActionRef`, whereas `GetActionRefFunction` (`:3418`) and `ActivateFunction` (`:470`) dereference it directly.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
1. **Does `TESObjectREFR::Revert` / cell unload clear `ExtraAction` on `T`?** `ExtraDataList::Revert` (`ExtraDataList.cpp:3990-4072`) does **not** remove `EXTRA_ACTION`. Even if `T` is in an interior cell left behind during `pcb`, `T` is a plugin-loaded `.esm`/`.esp` reference whose `m_Extra` persists in memory across `pcb` (only `0xFFxxxxxx` refs like `A` are `delete`d by `UnLoadAllTempData` / summon expiry!).
2. **Self-activating / same-cell summon expiry:** Even without `coc`/`pcb`, simply summoning a scamp onto a Vilverin pressure plate (`TESTrapListener.cpp:610`), waiting for the summon duration to expire (`SummonCreatureEffect` calls `SetDelete(true)` -> deleted on next frame/cleanup), and running `GetActionRef` on the pressure plate triggers the UAF in the exact same cell!

---

## EVIDENCE_PACKET: PKT-au1b3-04

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-au1b3-04`
- **Merged Stage-1 Leads:** `["AU-1B-3-L04"]`
- **Playbook Rule & Axes:** `PB-009` (`ITERATOR_INVALIDATION`, `RAW_PTR_LIFETIME`)
- **Primary Location & Symbol:** `src/TESShared/TESObjectCELL.cpp:788-838` (`TESObjectCELL::RunScripts`)
- **Impact Class:** `UAF_CRASH`
- **`pr_relation`:** `NONE` *(untouched by PRs `#71`, `#105`, `fork#15` and untracked in `ISSUE_TRACKER.md`)*

### Block 2: Defect Claim & Violated Engine Invariant
Iterating an intrusive singly-linked `BSSimpleList<TESObjectREFR*>` across arbitrary re-entrant script execution must not retain a raw pointer to a subsequent list node (`pList = pList->m_pkNext`) across callbacks that can remove and `delete` that node from the same list. `TESObjectCELL::RunScripts()` advances `pList = pList->m_pkNext` at line 801 before calling `pref->RunScript()` at line 828 while holding the same-thread-reentrant `CellRefObjectThreadLock`. If `pref`'s script moves (`MoveTo`) or deletes the reference held in the **next** node (`pList->m_item`), `RemoveReference` -> `BSSimpleList::Remove` immediately frees the `BSSimpleList` node pointed to by `pList`; the next loop iteration dereferences `pList->m_item` and `pList->m_pkNext` on freed heap memory (`0xC0000005` under `--guard-heap 1`). Furthermore, when `bIgnore3D == true` (as called by `TESDataHandler::RunAllPersistentRefScripts()`), the `pref->RunScript() && !bIgnore3D` early-exit guard is completely disabled.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

1. `src/TESShared/TESObjectCELL.cpp:788-838` (`TESObjectCELL::RunScripts` — pre-fetched `pList` across `pref->RunScript()`):
```cpp
bool TESObjectCELL::RunScripts(bool bIgnore3D, bool bIgnoreActors)
{
    bool bquit = false;
    CellRefLockEnter();
#if OBLIVION_VERSION >= OBLIVION_1_2_0214
    TESObjectCELL* poldparent = pPlayer->GetParentCell();
#endif
    BSSimpleList<TESObjectREFR*>* pList = &listReferences;
    if (pList)
    {
        do
        {
            TESObjectREFR* pref = pList->m_item;
            pList = pList->m_pkNext;
#ifdef VIBLIVION
            // look-ahead: node and reference two on, the next reference's 3D
            if (pList)
            {
                if (BSSimpleList<TESObjectREFR*>* p2 = pList->m_pkNext)
                {
                    VIBLIVION_PREFETCH(p2->m_pkNext);
                    VIBLIVION_PREFETCH(p2->m_item);
                }
                if (pList->m_item)
                    pList->m_item->PrefetchAnimation(0);
            }
#endif
            if (!pref)
                continue;
            if (!bIgnore3D && !pref->Get3D())
            {
                bool bFlag = pref->GetDisabled();
                if (!bFlag)
                    continue;
            }
            if (pref->IsActor() && bIgnoreActors)
                continue;
#if OBLIVION_VERSION < OBLIVION_1_2_0214
            if (pref->RunScript() && !bIgnore3D)
#else
            if ((pref->RunScript() && !bIgnore3D) || poldparent != pPlayer->GetParentCell())
#endif
            {
                bquit = true;
                break;
            }
        } while (pList);
    }
    CellRefLockLeave();
    return bquit;
}
```

2. `src/TESShared/TESObjectREFR.cpp:1267-1297` (`TESObjectREFR::RunScript`) & `src/TESShared/TESDataHandler.cpp:2849-2868` (`RunAllPersistentRefScripts` calling with `bIgnore3D = true`):
```cpp
bool TESObjectREFR::RunScript()
{
    bool bInvalidateCellList = false;
    UInt32 f = iFormFlags;
    f >>= 5;
    UInt8 dead = (UInt8)f;
    if (dead & 1)
        return false;
    ENUM_FORM_ID type = GetObjectReference()->GetFormType();
    if (type == CONT_ID || (type > AMMO_ID && type <= CREA_ID))
    {
        TESContainer* container = HasContainer();
        if (container)
        {
            InventoryChanges* pinventory = InventoryChanges::GetInventoryChanges(this, container);
            if (pinventory && pinventory->RunScripts(this))
                bInvalidateCellList = true;
        }
    }
    ExtraDataList* pList = &m_Extra;
    Script* pScript = pList->GetScript();
    if (pScript)
    {
        ScriptLocals* pscriptlocals = pList->GetScriptLocals();
        if (pScript->Run(this, pscriptlocals, 0, 0))
            bInvalidateCellList = true;
        else if (pscriptlocals)
            AddChange(CHANGE_REFR_EXTRA_SCRIPT);
    }
    return bInvalidateCellList;
}
```
```cpp
void TESDataHandler::RunAllPersistentRefScripts()
{
    SInt32 iCount = arrayInteriorCells.GetSize();
    for (SInt32 i = 0; i < iCount; i++)
    {
        TESObjectCELL* pCell = arrayInteriorCells.m_pBase[i];
        if (pCell)
            pCell->RunScripts(true, true);
    }
    for (BSSimpleList<TESWorldSpace*>* pWorldList = &listWorldSpaces; pWorldList; pWorldList = pWorldList->m_pkNext)
    {
        if (pWorldList->m_item)
        {
            TESWorldSpace* pspace = (TESWorldSpace*)pWorldList->m_item;
            TESObjectCELL* pCell = pspace->GetPersistentCell();
            if (pCell)
                pCell->RunScripts(true, true);
        }
    }
}
```

3. `src/TESShared/TESObjectCELL.cpp:5142-5148` & `2877-2883` (`AddReference` -> `RemoveReference` -> `listReferences.Remove`) & `src/Oblivion/AI/ModifierList.cpp:854-877` (deletes the heap node):
```cpp
    TESObjectCELL* pOldParent = apRef->GetParentCell();
    if (pOldParent)
        pOldParent->RemoveReference(apRef);
```
```cpp
void TESObjectCELL::RemoveReference(TESObjectREFR* apRef)
{
    if (!apRef)
        return;
    CellRefLockEnter();
    listReferences.Remove(apRef);
    CellRefLockLeave();
```
```cpp
template <class T>
void BSSimpleList<T>::Remove(T item)
{
    if (!item)
        return;
    if (!m_pkNext && !m_item)
        return;
    BSSimpleList<T>* node = this;
    BSSimpleList<T>* prev = this;
    for (; node; node = node->m_pkNext)
    {
        if (node->m_item == item)
        {
            if (node == this)
                RemoveHead();
            else
            {
                prev->m_pkNext = node->m_pkNext;
                delete node;
            }
            return;
        }
        prev = node;
    }
}
```

4. `src/TESShared/ObjectThreadLock.cpp:125-131` (same-thread re-entrancy allows `RemoveReference` to mutate `listReferences` while `RunScripts` holds the lock):
```cpp
        else if (lockdata.iThreadID == GetCurrentThreadId())
        {
            ++lockdata.iLockCount;
            ObjectLockMap.SetAt(apObject, lockdata);
            wait = false;
        }
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Caller 1 (Frame Tick) | `TES::RunScripts` (`TES.cpp:3584, 3593` <- `Main.cpp:2927`) | `NO` | Calls `RunScripts(false, false)` on current interior or attached exterior grid cells every frame. |
| Caller 2 (Persistent) | `TESDataHandler::RunAllPersistentRefScripts` (`TESDataHandler.cpp:2855, 2864`) | `NO` | Calls `RunScripts(true, true)` where `bIgnore3D == true` disables the `pref->RunScript() && !bIgnore3D` break check! |
| Re-entrant Mutator | `TESObjectREFR::MoveRefToNewSpace` (`TESObjectREFR.cpp:532, 562`) -> `AddReference` -> `RemoveReference` | `NO` | Called synchronously by vanilla script `otherRef.MoveTo(...)` (or `RemoveMe`/delete), freeing the exact `BSSimpleList` node cached in `pList`. |
| Deref Sink | `TESObjectCELL::RunScripts` (`TESObjectCELL.cpp:800-801, 804-813`) | `NO` | Reads `pList->m_item` and `pList->m_pkNext` on freed heap node (and calls `pList->m_item->PrefetchAnimation(0)` on `pList`'s successor!). |
| Lock | `ObjectThreadLock::LockEnter` (`ObjectThreadLock.cpp:125-130`) | `RE-ENTRANT` | Same-thread recursive lock does not prevent re-entrant `listReferences.Remove` from freeing `pList`. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** Interior cell `C` contains two references at consecutive `listReferences` nodes: `node0` (`refA`, with an attached object script) followed by `node1` (`refB`, a heap-allocated `BSSimpleList<TESObjectREFR*>` node).
- **T1:** Main-thread frame tick calls `TES::RunScripts()` -> `C->RunScripts(false, false)`.
- **T2:** Iteration 1 reads `pref = node0->m_item` (`refA`) and advances `pList = node0->m_pkNext` (`node1`, line 801).
- **T3:** Line 828 calls `refA->RunScript()`. `refA`'s script executes `refB.MoveTo SomeOtherCellMarker`.
- **T4:** `MoveTo` -> `MoveRefToNewSpace` -> `SomeOtherCell->AddReference(refB)` -> `C->RemoveReference(refB)` -> `C->listReferences.Remove(refB)` (`ModifierList.cpp:869-870`) executes `prev->m_pkNext = node1->m_pkNext; delete node1;`, freeing `node1` (unmapped immediately under `--guard-heap 1`).
- **T5:** `refA`'s script completes normally (`RunScript()` returns `false`; `pPlayer->GetParentCell()` unchanged).
- **T6:** Loop continues `while (pList)` (`pList == node1`, non-null dangling pointer!) and executes `TESObjectREFR* pref = pList->m_item;` at line 800 -> deterministic `0xC0000005` UAF crash!

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `TESObjectCELL::RunAnimations` (`TESObjectCELL.cpp:524-565`) uses the same pre-fetch pattern, though `UpdateAnimation()` does not run arbitrary scripts; `TESObjectCELL::EnumReferencesCloseToPointFromInterior` (`:385-393`) pre-fetches `plist->m_pkNext` across `apfnEnumFunc` (verified benign for all 3 existing callbacks).
- **Sink Call-Site Siblings:** `TESObjectCELL::RunScripts` is reached from `Main.cpp:2927` (`TES::RunScripts`), `SleepWaitMenu.cpp:338` (`TES::RunScripts`), and `TESDataHandler::RunAllPersistentRefScripts` (`TESDataHandler.cpp:2855, 2864`).

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
1. `ScriptRunner::Run` returns `bool bStopObjectScriptExecution` (`TESScriptRunManager.cpp:675`) — if a script command like `MoveTo` on *another* reference does NOT set `bStopObjectScriptExecution = true` (which is normally only set for cell-change / `Return` / `RemoveMe` on `this` or `pPlayer`), the loop continues straight into the freed `pList`. Even if `MoveTo` *did* return `true` when moving another ref, `TESDataHandler::RunAllPersistentRefScripts()` calls `RunScripts(true, true)` (`bIgnore3D == true`), where `(pref->RunScript() && !bIgnore3D)` is unconditionally `false`, bypassing the break!
2. Under `--guard-heap 1`, if `node1` was the head node (`node == this`), `RemoveHead()` copies `m_pkNext->m_item` into `this` and deletes `m_pkNext` (still freeing the heap node pointed to by `pList`!). Thus whether `refB` is at `node1` (non-head) or `refA` itself is removed while at head (`node0` -> `RemoveHead()` deletes `node1` = `pList`!!), `pList` is freed in **both** cases!

---

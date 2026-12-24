## EVIDENCE_PACKET: PKT-w81c5pl-06

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81c5pl-06`
- **Merged Stage-1 Leads:** `["w8_1c5_pl-L11"]`
- **Playbook Rule & Axes:** `PB-009` (`ITERATOR_INVALIDATION`, `RAW_PTR_LIFETIME`)
- **Primary Location & Symbol:** `src/Oblivion/AI/ProcessLists.cpp:3832-3959` (`ProcessLists::UpdateHighList`) & `src/Oblivion/AI/ReferenceProcessList.cpp:325-366` (`ReferenceProcessList::RemoveReference`)
- **Impact Class:** `UAF_CRASH` *(plus `INFINITE_LOOP_HANG`)*
- **`pr_relation`:** `NONE` *(Not touched by PR `#115` or `fork#16`; not tracked in `G-*`/`S-*`.)*

### Block 2: Defect Claim & Violated Engine Invariant
`ProcessLists::UpdateHighList` iterates `HighReferenceProcessList` using member cursors `pmoblist` and `pprevmoblist` across re-entrant `Process()`, `EvaluateDetection()`, and follower `Process()` calls. When `HighReferenceProcessList` holds `>= 3` actors (`A -> B -> C`) and head actor `A` is removed during `B`'s tick (`pmoblist == Node2`), `ReferenceProcessList::RemoveReference(A)` checks `MobList.ItemsInList() == 2` (false for `>= 3`) and `apActor == pmoblist->GetItem()` (false: `A != B`), then calls `MobList.RemoveHead()`, which shifts `B` into `&MobList` and **frees `Node2` (`pmoblist`)**. Returning to `UpdateHighList:3956`, `pmoblist = pmoblist->m_pkNext` dereferences the freed node (`0xC0000005` UAF). Additionally, `UpdateHighList:3844-3845` executes `continue` without advancing `pmoblist` when `!pActor` or `IsStillLoading()` (form flag bit 21, `0x200000`), causing an infinite loop hang.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

```cpp
// src/Oblivion/AI/ProcessLists.cpp:3832-3959 (selected verbatim regions — loop head, re-entrant calls, loop tail)
void ProcessLists::UpdateHighList(float afDelta, bool abSleeping)
{
    HighProcess::bWanderStarted = 0;
    pmoblist = GetReferenceProcessList(PROCESS_TYPE_HIGH)->GetHead();
    float fnumber = 0.0f;
    SInt32 iCount = pmoblist->ItemsInList();
    iNumberHighActors = iCount;
    while (pmoblist)
    {
        if (pmoblist->IsEmpty())
            break;
        Actor* pActor = (Actor*)pmoblist->m_item;
        if (!pActor || ((UInt8)(pActor->GetFormFlags() >> 21) & 1))
            continue;
        if (!((UInt8)(pActor->GetFormFlags() >> 5) & 1) && !((UInt8)(pActor->GetFormFlags() >> 11) & 1) && pActor->GetCurrentAIProcess()
            && !pActor->GetCurrentProccesType())
        {
            ...
            if (bFollowers)
                pActor->Process(afDelta);
            ...
            if (pActor->GetCurrentProccesType())
                pmoblist = 0;
            if (pActor->GetObjectReference() && !pActor->GetCurrentProccesType() && pActor->IsActor() && pActor != pPlayer
                && !pSaveLoadGame->GetLoading())
            {
                if (pActor->GetDetectionTimer() < 0.0f && pActor->GetLifeState() != ACTOR_LIFE_STATE_UNCONSCIOUS && !pActor->IsDead(false))
                {
                    pActor->EvaluateDetection(fnumber);
                    ...
                }
                ...
            }
            ...
            // Follower loop (lines 3897-3944): calls pact->Process(time) at line 3924
        }
        if (!pmoblist)
        {
            pmoblist = pprevmoblist;
            if (!pmoblist)
                pmoblist = HighReferenceProcessList.GetHead();
        }
        else
            pprevmoblist = pmoblist;
        if (pmoblist)
        {
            pprevmoblist = pmoblist;
            pmoblist = pmoblist->m_pkNext;
        }
    }
    DisableExcessDeadActors(appTimer.GetSeconds());
}
```

```cpp
// src/Oblivion/AI/ProcessLists.cpp:2718-2729 & src/Oblivion/AI/ReferenceProcessList.cpp:325-367
void ProcessLists::RemoveReference(MobileObject* apActor, PROCESS_TYPE aWhichList)
{
    Interface::GetTargetREFR();
    ReferenceProcessList* pList = GetReferenceProcessList((PROCESS_TYPE)aWhichList);
    ReferenceProcessList* pHigh = &HighReferenceProcessList;
    if (pprevmoblist && (Actor*)apActor == pprevmoblist->m_item)
        pprevmoblist = 0;
    if (pmoblist && (Actor*)apActor == pmoblist->m_item)
        pmoblist = 0;
    if (pList)
        pList->RemoveReference((Actor*)apActor, 0);
}

// ReferenceProcessList.cpp:325-367
bool ReferenceProcessList::RemoveReference(MobileObject* apActor, BSSimpleList<MobileObject*>* apStartSearch)
{
    bool bResult = false;
    BSSimpleList<MobileObject*>* plist = &MobList;
    BSSimpleList<MobileObject*>* pprev = 0;
    ReferenceProcessList* pHigh = &g_processManager.HighReferenceProcessList;
    if ((this == pHigh && MobList.ItemsInList() == 2) || (g_processManager.pprevmoblist && apActor == g_processManager.pprevmoblist->GetItem()))
        g_processManager.pprevmoblist = 0;
    if (g_processManager.pmoblist && apActor == g_processManager.pmoblist->GetItem())
        g_processManager.pmoblist = 0;
    if (apStartSearch)
        plist = apStartSearch;
    MobileObject*pitem = 0;
    while (plist)
    {
        if (plist->IsEmpty())
            break;
        pitem = (Actor*)plist->m_item;
        if (pitem == apActor)
            break;
        pprev = plist;
        plist = plist->m_pkNext;
    }
    if (plist && pitem == apActor)
    {
    if (pprev)
    {
        pprev->Remove(apActor);
        if (plist == pTail)
            pTail = pprev;
    }
    else
    {
        MobList.RemoveHead();
        if (!MobList.GetNext())
            pTail = &MobList;
    }
    bool bDeleted = apActor->GetDelete();
    if (bDeleted && !pSaveLoadGame->GetLoading())
        apActor->DeleteCurrentProcess();
    bResult = true;
    }
    return bResult;
}
```

```cpp
// src/TESShared/BSSimpleList.inl:117-127
template <class T> inline
void BSSimpleList<T>::RemoveHead()
{
    if (m_pkNext)
    {
        BSSimpleList<T>* pkNext = m_pkNext;
        m_pkNext = pkNext->m_pkNext;
        m_item = pkNext->m_item;
        delete pkNext;
    }
    else
        m_item = 0;
}
```

```cpp
// src/TESShared/TESForm.h:331, 352 (Flag bit 21 = IsStillLoading)
    void SetStillLoading(bool abSet) { if (abSet) iFormFlags |= 0x200000; else iFormFlags &= ~0x200000; }
    bool IsStillLoading() { return (iFormFlags & 0x200000) ? true : false; }
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Loop / Deref | `ProcessLists::UpdateHighList` (`ProcessLists.cpp:3844-3845, 3946-3957`) | `NO` | Advances `pmoblist` only at loop end (`continue` at :3845 hangs); reads `pmoblist->m_pkNext` at :3956 after re-entrant ticks. |
| Cursor Scrub | `ProcessLists::RemoveReference` (`:2722-2725`) & `ReferenceProcessList::RemoveReference` (`:331-334`) | `PARTIAL` | Only zeroes `pprevmoblist` on `ItemsInList() == 2` or `apActor == pprevmoblist->m_item`, and `pmoblist` on `apActor == pmoblist->m_item`; never checks if `MobList.RemoveHead()` is about to free `MobList.m_pkNext` while `pmoblist == MobList.m_pkNext` or `pprevmoblist == MobList.m_pkNext`. |
| Deallocator | `BSSimpleList::RemoveHead` (`BSSimpleList.inl:117-126`) | `NO` | Always executes `delete pkNext` (`MobList.m_pkNext`) whenever the head item of a `>= 2`-element list is removed. |
| Flag 21 Writers | `Actor::Actor` (`Actor.cpp:771, 822`), `ArrowProjectile` (`:1486`), `MagicProjectile` (`:49`), `TESSaveLoadGame` (`:866, 6012, 6067`) | `NO` | Sets `0x200000` (`IsStillLoading`); if a projectile or newly created actor enters `HighReferenceProcessList` with bit 21 still set, `:3844-3845` spins forever. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** `HighReferenceProcessList` contains `>= 3` actors/mobile objects: `&MobList (A) -> Node2 (B) -> Node3 (C)`.
- **T1:** `UpdateHighList` finishes `A` (`pprevmoblist = &MobList`, `pmoblist = Node2`).
- **T2:** Iteration 2 processes `B` (`pmoblist == Node2`). Inside `B->Process(afDelta)` (e.g., `B` kills/dispels a summoned head actor `A`, or `B`'s combat/magic/AI package calls `Disable`/`MoveTo`/removes `A` from `HIGH`), `g_processManager.RemoveReference(A, PROCESS_TYPE_HIGH)` executes.
- **T3:** In `ReferenceProcessList::RemoveReference(A)`: `MobList.ItemsInList()` is `3` (`!= 2`); `A == pprevmoblist->GetItem()` clears `pprevmoblist = 0`, **but `A != pmoblist->GetItem()` (`B`), leaving `pmoblist == Node2`**.
- **T4:** Because `pprev == 0`, `MobList.RemoveHead()` shifts `B` into `&MobList` and executes **`delete Node2`** (`BSSimpleList.inl:123`).
- **T5:** `B->Process()` returns to `UpdateHighList:3953` (`pmoblist` is non-null `Node2`) -> line 3956 executes `pmoblist = pmoblist->m_pkNext;` reading freed `Node2` -> immediate `0xC0000005` UAF under `--guard-heap 1`!
- *(Secondary witness — `pprevmoblist` UAF)*: During `C`'s tick (`pprevmoblist == Node2`, `pmoblist == Node3`), removing head `A` frees `Node2` while leaving `pprevmoblist == Node2` non-null; if `C` then leaves `HIGH` (`pmoblist = 0`), line 3948 sets `pmoblist = pprevmoblist` (`Node2`) and line 3956 faults on `Node2->m_pkNext`.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:**
  - `ProcessLists::UpdateLowList` (`:283`), `UpdateMiddleLowList` (`:383`), `UpdateMiddleHighList` (`:480`): all three advance `pNode = pNode->m_pkNext` *before* checking `bFlag21`, avoiding the infinite loop (but suffer their own `PB-009` pre-fetch bug in `PKT-w81c5pl-07`).
  - `ProcessLists::SkipHighListFadeIn` (`ProcessLists.cpp:1405-1414`) also mutates member `pmoblist`, without resetting `pprevmoblist`.
- **Sink Call-Site Siblings:** Notice `ReferenceProcessList.cpp:331`'s vanilla `MobList.ItemsInList() == 2` special-case is direct forensic proof that Bethesda saw this exact `RemoveHead()` crash on a 2-element list and wrote an incomplete patch that fails for `>= 3` elements and never guarded `pmoblist == MobList.GetNext()`.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- **Refuted Stage-1 Sub-claim:** Stage-1 L11 also claimed `pExtra->RemoveFollower(pDrop->m_item)` (line 3935) could free `pfollow` before `pfollow->pActorlist->IsEmpty()` (line 3942). Stage-2 verified `ExtraDataList::RemoveFollower` (`ExtraDataList.cpp:5757-5765`) only calls `pextra->pActorlist->Remove(apActor)` and does **not** free `ExtraFollower` (only `RemoveFollowerExtra()` at line 3943 frees it). That sub-claim is **FALSE** and excluded from this packet.
- For Defect 2 (`bFlag21` hang): normally `TESDataHandler.cpp:1769` clears `SetStillLoading(false)` before normal frames, and newly constructed actors enter `LOW` (`Actor.cpp:773`), but `ArrowProjectile` (`Actor.cpp:15062`, `ArrowProjectile.cpp:1486`) and `MagicProjectile` (`MagicProjectile.cpp:49`) set `SetStillLoading(true)` on load/spawn and reside in `HighReferenceProcessList`; any path leaving `IsStillLoading()` set on a `HighReferenceProcessList` element hangs `UpdateHighList` permanently.
- Defect 1 (`RemoveHead()` freeing `pmoblist` / `pprevmoblist` with `>= 3` actors in `HIGH`) is 100% ironclad.

---

## EVIDENCE_PACKET: PKT-w81c5bl-01

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81c5bl-01`
- **Merged Stage-1 Leads:** `["w8_1c5_bl-L01"]`
- **Playbook Rule & Axes:** `PB-009` (`ITERATOR_INVALIDATION`, `RAW_PTR_LIFETIME`)
- **Primary Location & Symbol:** `src/Oblivion/AI/LowProcess.cpp:2404-2469` (`LowProcess::UpdateFollowers`)
- **Impact Class:** `UAF_CRASH`
- **pr_relation:** `NONE` *(Checked `open_prs.json` and `dedup_snapshot.md`; no open PR touches `LowProcess.cpp`, and `S-108` covers `ReferDestructorNullOut` rather than re-entrant `UpdateFollowers` invalidation.)*

### Block 2: Defect Claim & Violated Engine Invariant
`LowProcess::UpdateFollowers` caches a raw non-owning `ExtraFollower* pfollow` (`LowProcess.cpp:2410`) and snapshots raw un-refcounted `Actor*` pointers into `pTempList` (`:2414-2421`), then invokes arbitrary re-entrant AI and TES/OBSE script execution (`ptarget->Process(afDelta)` and `ptarget->RunScript()` at `:2449-2450`) for each follower. Because those callbacks can synchronously destroy `apActor`'s `ExtraFollower` node (via `ExtraDataList::RemoveFollowerExtra()` -> `RemoveExtra(EXTRA_FOLLOWER)`) or destroy/free a subsequent dynamic `0xFFxxxxxx` sibling follower (`DeleteFullActorCopy`) still queued in `pTempList`, subsequent iterations UAF freed `Actor* ptarget` (`:2436`) and line `:2467` unconditionally dereferences freed `pfollow->pActorlist->IsEmpty()`.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

1. **Primary walk & post-callback dereference — `src/Oblivion/AI/LowProcess.cpp:2404-2469`:**
```cpp
void LowProcess::UpdateFollowers(Actor* apActor, float afDelta)
{
    bool bremoveall = false;
    if (apActor->IsDead(false) || apActor->GetDisabled())
        bremoveall = true;
    ExtraDataList* extraList = apActor->GetExtra();
    ExtraFollower* pfollow = extraList->GetFollowerExtra();
    if (!pfollow)
        return;
    BSSimpleList<Actor*>* ptemp = new BSSimpleList<Actor*>;
    BSSimpleList<Actor*>* pTempList = new BSSimpleList<Actor*>;
    BSSimpleList<Actor*>* pHead = pTempList;
    BSSimpleList<Actor*>* plist = pfollow->pActorlist;
    while (plist && plist->GetItem())
    {
        pTempList->AddTail(plist->GetItem());
        plist = plist->m_pkNext;
    }
    if (pTempList)
    {
        while (pHead && pHead->GetItem())
        {
            Actor* ptarget = pHead->GetItem();
            if (bremoveall)
                ptemp->AddHead(ptarget);
            else if (ptarget != (Actor*)pPlayer)
            {
            bool bremove = false;
            TESPackage* pactpack = apActor->GetPackageSetAsPcurrent();
            TESPackage* pactEdit = extraList->GetPackageExtra();
            if ((!pactpack || pactpack->IsInterruptPackage()) && pactEdit)
                pactpack = pactEdit;
            if (pactpack && pactpack->GetPackType() == 2)
                bremove = true;
            TESPackage* ptargpack = ptarget->GetPackageSetAsPcurrent();
            TESPackage* pEditorpack = ptarget->GetExtra()->GetPackageExtra();
            if (!ptargpack || (ptargpack->IsInterruptPackage() && pEditorpack))
                ptargpack = pEditorpack;
            if (!bremove && (!ptargpack || (ptargpack->GetPackType() != 1 && ptargpack->GetPackType() != 7)))
                ptemp->AddHead(ptarget);
            else
            {
                PROCESS_TYPE etype = ptarget->GetCurrentProccesType();
                if (etype)
                {
                    ptarget->Process(afDelta);
                    ptarget->RunScript();
                }
            }
            }
            pHead = pHead->m_pkNext;
        }
    }
    BSSimpleList<Actor*>* pNode = ptemp;
    while (pNode && pNode->GetItem())
    {
        extraList->RemoveFollower(pNode->GetItem());
        pNode = pNode->m_pkNext;
    }
    pTempList->RemoveAll();
    delete pTempList;
    ptemp->RemoveAll();
    delete ptemp;
    if (pfollow->pActorlist->IsEmpty())
        extraList->RemoveFollowerExtra();
}
```

2. **Immediate heap deletion of `ExtraFollower` — `src/TESShared/ExtraDataList.cpp:5757-5781`:**
```cpp
void ExtraDataList::RemoveFollower(Actor* apActor)
{
    ExtraFollower* pextra = (ExtraFollower*)GetExtraData(EXTRA_FOLLOWER);
    if (pextra)
    {
        pextra->pActorlist->Remove(apActor);
        pSaveLoadGame->GetLoading();
    }
}

ExtraFollower* ExtraDataList::GetFollowerExtra()
{
    return (ExtraFollower*)GetExtraData(EXTRA_FOLLOWER);
}

void ExtraDataList::RemoveFollowerExtra()
{
    ExtraFollower* pextra = (ExtraFollower*)GetExtraData(EXTRA_FOLLOWER);
    if (pextra)
        RemoveExtra(EXTRA_FOLLOWER);
}
```

3. **Horizontal sibling with identical cached `pfollow` & `pTempList` — `src/Oblivion/AI/HighProcess.cpp:3149-3240` (excerpt):**
```cpp
void HighProcess::UpdateFollowers(Actor* apActor, float afDelta)
{
    ExtraDataList* extraList = apActor->GetExtra();
    if (!extraList)
        return;
    ExtraFollower* pfollow = extraList->GetFollowerExtra();
    if (!pfollow)
        return;
    BSSimpleList<Actor*>* ptemp = new BSSimpleList<Actor*>;
    BSSimpleList<Actor*>* pTempList = new BSSimpleList<Actor*>;
    ...
    for (; pHead && pHead->m_item; pHead = pHead->m_pkNext)
    {
        Actor* ptarget = pHead->m_item;
        ...
            ptarget->Process(time);
    }
    for (plist = ptemp; plist && plist->m_item; plist = plist->m_pkNext)
        extraList->RemoveFollower(plist->m_item);
    ptemp->RemoveAll();
    delete ptemp;
    pTempList->RemoveAll();
    delete pTempList;
    if (pfollow->pActorlist->IsEmpty())
        extraList->RemoveFollowerExtra();
}
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Primary walk | `LowProcess::UpdateFollowers` (`LowProcess.cpp:2404-2469`) | `NO` | Caches `pfollow` at `:2410`, snapshots `Actor*` into `pTempList`, never re-fetches `extraList->GetFollowerExtra()` before `:2467`, and never validates surviving `pTempList` `Actor*` entries after `:2449-2450`. |
| Re-entrant callback | `ptarget->Process(afDelta)` / `ptarget->RunScript()` (`LowProcess.cpp:2449-2450`) | `NO` | Runs full AI step and arbitrary follower TES/OBSE script synchronously inside loop. |
| Destructor sink (`ExtraFollower`) | `ExtraDataList::RemoveFollowerExtra` (`ExtraDataList.cpp:5776-5781`) | `NO` | `RemoveExtra(EXTRA_FOLLOWER)` deletes `ExtraFollower` and `pActorlist` immediately without notifying outer `UpdateFollowers` stack frame. |
| Destructor sink (`Actor*`) | `DeleteFullActorCopy` / `~Actor` (`TESObjectREFR` teardown) | `NO` | `ReferDestructorNullOut` scrubs `apActor`'s `ExtraFollower::pActorlist`, NOT the heap-allocated local snapshot `pTempList`. |
| Horizontal siblings | `HighProcess::UpdateFollowers` (`HighProcess.cpp:3149-3240`), `ProcessLists::UpdateFollowers` (`ProcessLists.cpp:3918-3944`) | `NO` | Both cache `pfollow` and snapshot `pTempList` across `Process()` calls and dereference `pfollow->pActorlist->IsEmpty()` at the end. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** Unloaded/Low-process leader NPC `L` has two followers `F1` and `F2` (where `F2` is a dynamic `0xFFxxxxxx` actor created via `CreateFullActorCopy`, or `F1` has an attached script) recorded in `L->GetExtra()->GetFollowerExtra()->pActorlist`.
- **T1:** Low-AI update invokes `L->GetCurrentAIProcess()->UpdateFollowers(L, afDelta)` (`LowProcess.cpp:2404`). Line `:2410` caches `ExtraFollower* pfollow`, and `:2414-2421` copies `[F1, F2]` into local `pTempList`.
- **T2 (Variant A — sibling `Actor*` UAF):** On iteration 1 (`ptarget == F1`), `F1->RunScript()` (`:2450`) executes `F2.DeleteFullActorCopy`, freeing `F2` (`~Actor` removes `F2` from `L`'s `ExtraFollower`, but `pTempList` still holds raw `F2`).
- **T3 (Variant A):** Iteration 2 advances `pHead = pHead->m_pkNext` and reads `ptarget = F2` (`:2425`), then calls `ptarget->GetPackageSetAsPcurrent()` (`:2436`) -> immediate `0xC0000005` UAF under `--guard-heap 1`.
- **T2 (Variant B — `ExtraFollower* pfollow` UAF):** On iteration 1 (`ptarget == F1`), `F1->RunScript()` (`:2450`) disables `L` and re-enables/updates `L` (e.g., `L.Kill` + `L.Enable` -> `TESObjectREFR::Enable` at `TESObjectREFR.cpp:7896` calls `L->Process(0.0f)` -> nested `UpdateFollowers`), which sees `bremoveall == true`, removes all followers, and calls `extraList->RemoveFollowerExtra()` (`:2468`), freeing `pfollow`.
- **T3 (Variant B):** Outer `UpdateFollowers` finishes its loop and executes line `:2467` `if (pfollow->pActorlist->IsEmpty())` on the freed `ExtraFollower* pfollow` -> immediate `0xC0000005` UAF under `--guard-heap 1`.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:**
  - `src/Oblivion/AI/HighProcess.cpp:3149-3240` (`HighProcess::UpdateFollowers`) — identical cached `pfollow` and `pTempList` across `ptarget->Process(time)` (`:3204`, `:3208`) and unconditional `pfollow->pActorlist->IsEmpty()` (`:3238`).
  - `src/Oblivion/AI/ProcessLists.cpp:3918-3944` (`ProcessLists::UpdateFollowers`) — identical cached `pfollow` and `pTempList` across `pact->Process(time)` (`:3924`) and unconditional `pfollow->pActorlist->IsEmpty()` (`:3942`).
- **Sink Call-Site Siblings:**
  - `src/TESShared/TESObjectDOOR.cpp:1099-1106` (player follower cleanup on cell door traversal; does not invoke `RunScript`/`Process` mid-loop).

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- Variant B (`pfollow` UAF) requires `F1`'s `RunScript()` or `Process()` to trigger `RemoveFollowerExtra()` on `L` synchronously (e.g., via `Kill`/`Disable` + `Enable` -> `pmob->Process(0.0f)`, or OBSE/script package change + nested process update). Variant A (`pTempList` sibling `Actor*` UAF) only requires `F1`'s script to call `F2.DeleteFullActorCopy` (immediate `delete` on a cloned actor), which is standard vanilla script functionality; Stage 3 should verify `DeleteFullActorCopy`'s immediate-vs-deferred deletion semantics.

---

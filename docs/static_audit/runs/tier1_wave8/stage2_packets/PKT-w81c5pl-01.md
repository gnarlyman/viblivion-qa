## EVIDENCE_PACKET: PKT-w81c5pl-01

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81c5pl-01`
- **Merged Stage-1 Leads:** `["w8_1c5_pl-L05"]` *(related ripple `RIP-302`)*
- **Playbook Rule & Axes:** `PB-009` (`ITERATOR_INVALIDATION`, `RAW_PTR_LIFETIME`)
- **Primary Location & Symbol:** `src/Oblivion/AI/ProcessLists.cpp:867-898` (`ProcessLists::MoveActorsToReference`)
- **Impact Class:** `UAF_CRASH`
- **`pr_relation`:** `NONE` *(Distinct from `S-132`, which tracks null `pCurrentProcess`/`Animation*` derefs inside `Actor::MoveActorAndFollowers`; PR `#115` and `fork#16` do not touch `MoveActorsToReference`.)*

### Block 2: Defect Claim & Violated Engine Invariant
Traversing a `BSSimpleList<MobileObject*>` process list must not dereference a pre-fetched `m_pkNext` node after a loop-body call can remove the current head node (which frees `m_pkNext` via shift-delete `RemoveHead()`) or remove the next actor's node directly. `ProcessLists::MoveActorsToReference` pre-fetches `plist = plist->m_pkNext` at line 884 across `HIGH`/`MIDDLE_HIGH`/`MIDDLE_LOW`/`LOW` and then calls `pactor->MoveActorAndFollowers(apMarker)` (line 896), which synchronously invokes `TESObjectREFR::MoveRefToNewSpace` -> `TESObjectCELL::AddReference` -> `Actor::MovetoHigh()` -> `ReferenceProcessList::RemoveReference` on both `pactor` and its followers, freeing the pre-fetched `plist` node and causing an immediate `0xC0000005` UAF at line 880 (`plist->GetItem()`).

### Block 3: Verbatim Primary & Multi-Hop Code Slices

```cpp
// src/Oblivion/AI/ProcessLists.cpp:867-898
void ProcessLists::MoveActorsToReference(TESObjectREFR* apMarker)
{
    if (!apMarker
#if OBLIVION_VERSION >= OBLIVION_1_2_0214  // Shivering Isles (1.2)
        || pPlayer->bInSEWorld
#endif
        )
        return;
    for (SInt32 i = 0; i < 4; i++)
    {
        ReferenceProcessList* pList;
        if (i == 0)
            pList = GetReferenceProcessList(PROCESS_TYPE_HIGH);
        else if (i == 1)
            pList = GetReferenceProcessList(PROCESS_TYPE_MIDDLE_HIGH);
        else if (i == 2)
            pList = GetReferenceProcessList(PROCESS_TYPE_MIDDLE_LOW);
        else
            pList = GetReferenceProcessList(PROCESS_TYPE_LOW);
        BSSimpleList<MobileObject*>* plist = pList->GetHead();
        while (plist && plist->GetItem())
        {
            Actor* pactor = 0;
            if (plist->m_item->IsActor())
                pactor = (Actor*)plist->m_item;
            plist = plist->m_pkNext;
            if (!pactor)
                continue;
            if (pactor->GetCurrentAIProcess())
            {
                TESPackage* ppack = pactor->GetCurrentAIProcess()->GetPackageThatIsRunning();
                if (ppack && ppack->GetPackType() == 0x16)
                    pactor->PlaceActorOnHorse(pactor->GetHorse());
            }
            if (!pactor->IsDead(false) && pPlayer->IsActorFollowingEscortingPlayer(pactor, 0))
            {
                pactor->EndInterruptPackage();
                pactor->MoveActorAndFollowers(apMarker);
            }
        }
    }
}
```

```cpp
// src/Oblivion/AI/Actor.cpp:9243-9297 (MoveActorAndFollowers calls MoveRefToNewSpace on actor + followers)
void Actor::MoveActorAndFollowers(TESObjectREFR* apMarker)
{
    Actor* pactor = this;
    BSSimpleList<Actor*>* plist = 0;
    while (pactor)
    {
        if (!pactor->IsDead(false) && (PathAvoider::GetActorUsesSmartAvoidance(pactor) || !pPlayer->bTravelUseDoor))
        {
            ...
            TESObjectCELL* ptelcell = apMarker->GetParentCell();
            TESWorldSpace* ptelworld = apMarker->GetWorldSpace();
            pactor->SetLocationOnReference(apMarker->GetLocationOnReference());
            ...
            TESObjectREFR::MoveRefToNewSpace(pactor, ptelcell, ptelworld);
        }
        if (pactor == this)
        {
            ExtraFollower* pfollow = m_Extra.GetFollowerExtra();
            if (!pfollow)
                return;
            pactor = pfollow->pActorlist->m_item;
            plist = pfollow->pActorlist->m_pkNext;
        }
        else
        {
            if (!plist)
                return;
            pactor = plist->m_item;
            plist = plist->m_pkNext;
        }
    }
}
```

```cpp
// src/TESShared/TESObjectCELL.cpp:5157-5191 (called from TESObjectREFR::MoveRefToNewSpace:531,558)
    if (!pDataHandler->GetSaveLoad() && !apRef->GetTemporary() && !apRef->GetDisabled())
    {
    NiNode* p3D = (NiNode*)apRef->Get3D();
    if (tes->IsCellLoaded(this, false))
    {
        bool bload = false;
        if (p3D)
        {
            AttachReference3DToQuad(apRef);
            ...
        }
        else
        {
            Actor* pactor = dynamic_cast<Actor*>(apRef);
            if (!pactor || GetAttached() || cCellState == 5)
                bload = true;
            if ((!apRef->IsActor() || !pPlayer->IsSleepingorResting()) && bload)
            {
                if (apRef->IsActor() && (!pSaveLoadGame->GetLoading() || pSaveLoadGame->GetPositioning()))
                    static_cast<Actor*>(apRef)->MovetoHigh();
                pModelLoader->QueueReference(apRef, tes->GetCellPriority(this, 0));
                apRef->AddLight(false);
                return;
            }
        }
```

```cpp
// src/Oblivion/AI/ReferenceProcessList.cpp:351-365 & src/TESShared/BSSimpleList.inl:117-127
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

// BSSimpleList.inl:117-127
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

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Caller | `PlayerCharacter::FastTravel` (`PlayerCharacter.cpp:8005`) | `NO` | Calls `g_processManager.MoveActorsToReference(apRef)` after moving player to loaded destination cell (`apMarker`). |
| Loop / Deref | `ProcessLists::MoveActorsToReference` (`ProcessLists.cpp:880-897`) | `NO` | Pre-fetches `plist = plist->m_pkNext` before `MoveActorAndFollowers`; zero restart or cursor tracking on list mutation. |
| Mutator | `Actor::MoveActorAndFollowers` -> `TESObjectREFR::MoveRefToNewSpace` -> `TESObjectCELL::AddReference` (`Actor.cpp:9281`, `TESObjectREFR.cpp:531,558`, `TESObjectCELL.cpp:5185`) | `NO` | Calls `static_cast<Actor*>(apRef)->MovetoHigh()` for any non-3D (`MIDDLE_LOW`/`LOW`/unloaded `MIDDLE_HIGH`) actor or follower moved into a loaded cell. |
| Deallocator | `Actor::MovetoHigh` -> `g_processManager.RemoveReference` -> `ReferenceProcessList::RemoveReference` -> `MobList.RemoveHead()` / `pprev->Remove()` (`Actor.cpp:5895`, `ReferenceProcessList.cpp:353-359`, `BSSimpleList.inl:123`) | `NO` | Removing head deletes `m_pkNext` (exact pre-fetched `plist` on iter 1); removing follower at `plist` deletes `plist` directly. |
| Thread | Main Thread | `N/A` | Single-threaded synchronous re-entrant list mutation. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** Player has a follower/escort NPC `A` currently in `MIDDLE_LOW` or `LOW` process (no 3D loaded), sitting at the head of `LowReferenceProcessList` (or `MiddleLowReferenceProcessList`) with at least one more actor `B` at `MobList.m_pkNext` (`Node2`).
- **T1:** Player fast-travels to an exterior/interior marker `apMarker` whose cell is loaded (`PlayerCharacter.cpp:8005` calls `g_processManager.MoveActorsToReference(apMarker)`).
- **T2:** At `i == 3` (`PROCESS_TYPE_LOW`), `MoveActorsToReference` reads `pactor = A` (`ProcessLists.cpp:883`) and pre-fetches `plist = Node2` (line 884).
- **T3:** Line 896 calls `A->MoveActorAndFollowers(apMarker)` -> `MoveRefToNewSpace(A, ptelcell, ptelworld)` -> `apInterior->AddReference(A)`. Because `A` has no 3D (`!p3D`) and `apMarker`'s cell is loaded, `TESObjectCELL.cpp:5185` synchronously calls `A->MovetoHigh()`.
- **T4:** `A->MovetoHigh()` calls `g_processManager.RemoveReference(A, PROCESS_TYPE_LOW)` -> `ReferenceProcessList::RemoveReference` -> `MobList.RemoveHead()`, which shifts `B` into `&MobList` and executes `delete Node2` (`BSSimpleList.inl:123`).
- **T5:** Control returns to `MoveActorsToReference:880`; `while (plist && plist->GetItem())` reads `Node2->m_item` from freed memory -> immediate `0xC0000005` UAF under `--guard-heap 1` (and even if `A` was not head, if `A`'s follower is `B` at `Node2`, `pprev->Remove(B)` deletes `Node2` directly).

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:**
  - `ProcessLists::MoveFollowersOnToPlayer` (`ProcessLists.cpp:718-731`) uses the same pre-fetch pattern on `PROCESS_TYPE_HIGH` before calling `pactor->MoveActorAndFollowers(pPlayer)` (lower risk because `pactor` already has 3D in `HIGH`, unless a `HIGH` follower lacks 3D or `MoveActorAndFollowers` moves a non-3D `HIGH` follower).
  - `ProcessLists::MoveActorsToJailMarker` (`ProcessLists.cpp:3354-3368`) caches `phead` and resets `plist = phead` when `pactor->GetCurrentProccesType() != i` (and `WaitforPlayerAtJailMarker` does not move followers), mitigating the `i=1..3` case.
- **Sink Call-Site Siblings:** `TESObjectCELL::AddReference` (`TESObjectCELL.cpp:5185`) is also called by `ProcessLists::Update3DAfterResting` (`ProcessLists.cpp:3470`), which explicitly restarts `plist = pheadlist` on line 3472 (`// Adding the reference can change the list, so start over.`)—confirming the exact hazard `MoveActorsToReference` forgot to handle.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- `MovetoHigh()` at `TESObjectCELL.cpp:5185` requires `!p3D && tes->IsCellLoaded(this, false) && (GetAttached() || cCellState == 5) && !pPlayer->IsSleepingorResting()`. All four conditions hold during standard `FastTravel` for any `LOW`/`MIDDLE_LOW` follower (or follower of a follower) whose destination cell is the player's newly loaded destination cell.
- Note that if `pactor` is NOT at head AND has no followers in the same list at `plist`, the pre-fetched `plist` survives (removing a non-head node `pactor` deletes `pactor`'s own node, not `pactor->m_pkNext`). The crash deterministically triggers whenever the moving follower is at head (`MobList.RemoveHead()` frees `Node2`) OR has a sub-follower occupying `plist`.

---

## EVIDENCE_PACKET: PKT-w81c5pl-07

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81c5pl-07`
- **Merged Stage-1 Leads:** `["w8_1c5_pl-L12"]`
- **Playbook Rule & Axes:** `PB-009` (`ITERATOR_INVALIDATION`, `RAW_PTR_LIFETIME`)
- **Primary Location & Symbol:** `src/Oblivion/AI/ProcessLists.cpp:275-353, 367-456, 471-550` (`ProcessLists::UpdateLowList`, `UpdateMiddleLowList`, `UpdateMiddleHighList`)
- **Impact Class:** `UAF_CRASH`
- **`pr_relation`:** `OVERLAPS_OPEN_PR(gnarlyman/viblivion#16)_STILL_PRESENT` *(`fork#16` inserts `VIBLIVION_PREFETCH` hints at `UpdateLowList:284-301` right after `pNode = pNode->m_pkNext`, leaving the pre-fetch UAF and `bContinue` latch completely unfixed.)*

### Block 2: Defect Claim & Violated Engine Invariant
All three lower process-list update loops (`UpdateLowList`, `UpdateMiddleLowList`, `UpdateMiddleHighList`) pre-fetch `pNode = pNode->m_pkNext` before executing `pActor->Process(afDelta)` and `pActor->RunScript()`, which can synchronously remove or promote/demote any actor in the same list via `ReferenceProcessList::RemoveReference`. Their sole mutation guard (`if (bContinue)`) only checks whether the list head changed, and permanently latches `bContinue = false` on the very first iteration where the head is unchanged. Any subsequent removal of the pre-fetched `pNode` (either directly via `pprev->Remove(nextActor)` or via `MobList.RemoveHead()` when `pNode` is node 2) leaves `pNode` dangling and causes an immediate `0xC0000005` UAF at `pNode->IsEmpty()` on the next loop pass.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

```cpp
// src/Oblivion/AI/ProcessLists.cpp:275-354 (UpdateLowList)
void ProcessLists::UpdateLowList(float afDelta, bool abSleeping)
{
    ReferenceProcessList* pLowList = GetReferenceProcessList(PROCESS_TYPE_LOW);
    BSSimpleList<MobileObject*>* pNode = pLowList->GetHead();
    Actor* pActor = (Actor*)pNode->m_item;
    BSSimpleList<Actor*>* pRemove = new BSSimpleList<Actor*>;
    if (pActor)
    {
        bool bContinue = true;
        do
        {
            if (pNode->IsEmpty())
                break;
            pActor = (Actor*)pNode->m_item;
            pNode = pNode->m_pkNext;
            ...
            else
            {
                float flastprocesstime = pActor->GetLastTimeProcessed();
                float fhour = appCalendar.GetHour();
                if (flastprocesstime == -1.0f)
                    pActor->InitLastTimeProcessed();
                else if (fhour - flastprocesstime >= 1.0f || flastprocesstime > fhour || afDelta != 0.0f)
                {
                    pActor->Process(afDelta);
                    if (Script::GetProcessScripts())
                        pActor->RunScript();
                    if (pActor->IsActor() && pActor->GetLifeState() == ACTOR_LIFE_STATE_DYING)
                    {
                        pLowList->RemoveReference(pActor, 0);
                        pLowList->AddReference(pActor, true, false, 0);
                        pNode = 0;
                        bContinue = false;
                    }
                    if (pActor->GetCurrentProccesType() != PROCESS_TYPE_LOW)
                        pNode = 0;
                }
            }
            if (bContinue)
            {
                if (pLowList->GetHead() && (pLowList->GetHead()->IsEmpty() || pLowList->GetHead()->m_item != pActor || pLowList->GetHead()->m_pkNext != pNode))
                    pNode = pLowList->GetHead();
                else
                    bContinue = false;
            }
        } while (pNode);
```

```cpp
// src/Oblivion/AI/ProcessLists.cpp:449-456 (UpdateMiddleLowList) & 543-550 (UpdateMiddleHighList)
        if (bContinue)
        {
            if (pList->GetHead() && (pList->GetHead()->IsEmpty() || pList->GetHead()->m_item != pActor || pList->GetHead()->m_pkNext != plowListOfMobileObjects))
                plowListOfMobileObjects = pList->GetHead();
            else
                bContinue = false;
        }
    } while (plowListOfMobileObjects);

// UpdateMiddleHighList:543-550
            if (bContinue)
            {
                if (pList->GetHead() && (pList->GetHead()->IsEmpty() || pList->GetHead()->m_item != pActor || pList->GetHead()->m_pkNext != pNode))
                    pNode = pList->GetHead();
                else
                    bContinue = false;
            }
        } while (pNode);
```

```cpp
// src/TESShared/TESObjectREFR.cpp:6054-6075 & src/Oblivion/AI/ReferenceProcessList.cpp:351-361
// Any script calling `otherActor.Disable` or `otherActor.MoveTo player` synchronously mutates ProcessLists:
// - `MoveTo` -> TESObjectREFR::MoveRefToNewSpace -> TESObjectCELL::AddReference -> MovetoHigh() -> RemoveReference
// - `otherActor.Disable` / `ChangeProcessLevel` -> RemoveReference -> pprev->Remove(otherActor) -> delete pkSecond
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Loops | `UpdateLowList` (`:280-353`), `UpdateMiddleLowList` (`:380-456`), `UpdateMiddleHighList` (`:477-550`) | `NO` | Pre-fetch `pNode = pNode->m_pkNext`; `bContinue` latches `false` after iter 1; even when `true`, only checks head node, never non-head `pNode`. |
| Re-entrant Callbacks | `pActor->Process(afDelta)` & `pActor->RunScript()` (`:331-333, 431-434, 527-529`) | `NO` | Object scripts on LOW/MIDDLE_LOW/MIDDLE_HIGH actors can invoke `MoveTo` (loaded cell -> `MovetoHigh()`), `Disable`, `Enable`, `Kill`, or `Resurrect` on any other actor (including `pNode->m_item` or head). |
| Deallocator | `ReferenceProcessList::RemoveReference` (`ReferenceProcessList.cpp:353-359`) | `NO` | Frees `pNode` via `pprev->Remove(nextActor)` (`delete pkSecond`) or `MobList.RemoveHead()` (`delete pkNext`). |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** `LowReferenceProcessList` (or `MiddleLow`/`MiddleHigh`) holds `[Head(A) -> Node2(B) -> Node3(C)]`. Actor `B` carries a vanilla/mod object script (executed via `pActor->RunScript()`).
- **T1:** Iteration 1 processes `A` (`pNode = Node2`). Head is unchanged -> `bContinue` latches **`false`** permanently (`ProcessLists.cpp:351`).
- **T2:** Iteration 2 loads `pActor = B` and pre-fetches `pNode = Node3 (C)`.
- **T3:** `B->RunScript()` runs `C.MoveTo player` (moving `C` into the player's loaded cell -> `TESObjectCELL::AddReference` -> `C->MovetoHigh()` -> `g_processManager.RemoveReference(C, PROCESS_TYPE_LOW)`).
- **T4:** `ReferenceProcessList::RemoveReference(C)` calls `pprev->Remove(C)` -> `delete Node3`.
- **T5:** `bContinue` is `false` (and even if `true`, head `A` didn't change). Loop repeats `while (pNode)` -> `if (pNode->IsEmpty())` (`ProcessLists.cpp:280`) reads freed `Node3` -> immediate `0xC0000005` UAF under `--guard-heap 1`.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** All three lower list loops (`UpdateLowList`, `UpdateMiddleLowList`, `UpdateMiddleHighList`) share the identical broken pattern; `UpdateHighList` uses `pmoblist`/`pprevmoblist` (covered separately in `PKT-w81c5pl-06`).
- **Sink Call-Site Siblings:** `TESObjectCELL::RunScripts` had the exact same pre-fetched `BSSimpleList` UAF tracked under `S-102`.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- Notice why `bContinue` was written: on iteration 1 (`pActor` is head), `pLowList->GetHead()->m_item != pActor || pLowList->GetHead()->m_pkNext != pNode` only makes sense while `pActor` IS the head node; once advancing to node 2, `GetHead()->m_item` is ALWAYS `!= pActor`, which is why the author set `bContinue = false` after iteration 1! That confirms **zero** mutation protection exists for iterations `2..N` (nor for non-head node removals on iteration 1).
- Reachability requires an actor in `LOW`/`MIDDLE_LOW`/`MIDDLE_HIGH` whose `Process()` or `RunScript()` triggers `RemoveReference` on the immediately adjacent actor `pNode->m_item` (or head while `pNode` is node 2)—realistic for quest/mod scripts calling `MoveTo` on companion/quest NPCs in the same list.

---

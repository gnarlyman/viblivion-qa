## EVIDENCE_PACKET: PKT-w81c4cc-06

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81c4cc-06`
- **Merged Stage-1 Leads:** `["w8_1c4_cc-L09"]`
- **Playbook Rule & Axes:** `PB-012` (`RAW_PTR_LIFETIME`)
- **Primary Location & Symbol:** `src/Oblivion/AI/CombatController.cpp:5059-5152` (`CombatController::RecalculateTargetPriority`) & `src/Oblivion/AI/Actor.cpp:5352-5362` (`Actor::StartCombat`)
- **Impact Class:** `NULL_DEREF_CRASH`
- **`pr_relation`:** `NONE` *(No open upstream or fork PR fixes `RecalculateTargetPriority` or `Actor::StartCombat:5359-5360`; distinct from all `G-*` and `S-*`.)*

### Block 2: Defect Claim & Violated Engine Invariant
`CombatController::RecalculateTargetPriority` searches `pTargetList` for `apActor` (`:5061-5069`), leaving `ptarg == nullptr` whenever `apActor` is not present. While the same-process-level branch explicitly guards `if (ptarg && !ptarg->bHighPriority)` (`:5079`), both `else` branches (`:5143` when process levels differ, and `:5148` when `apActor->GetCurrentAIProcess() == nullptr`) unconditionally dereference `ptarg->SetPriority(...)`. Contrary to an `FP-004` assumption, `Actor::StartCombat` (`Actor.cpp:5359-5360`) calls `AddTarget(apTarget, ...)` immediately followed by `RecalculateTargetPriority(apTarget)` without verifying that `AddTarget` actually inserted `apTarget`. Whenever `AddTarget` (`CombatController.cpp:7597-7615`) returns early (e.g., `pAttacker` has `Speed == 0` and `apTarget` is beyond reach, or `apTarget` is commanded by `pAttacker`), and `apTarget` has `pCurrentProcess == nullptr` (disabled) or a different process level (`MIDDLE_HIGH`/`MIDDLE_LOW`/`LOW`), `RecalculateTargetPriority` deterministically crashes with a `0xC0000005` null pointer dereference.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

```cpp
// src/Oblivion/AI/Actor.cpp:5352-5362 (Reachable caller: StartCombat)
    else if (GetCombatController())
    {
        if (!apTarget)
            return;
        if (GetCombatController()->GetTarget() != apTarget)
        {
            fTargetPriorityTimer = 5.0f;
            GetCombatController()->AddTarget(apTarget, icombatLevel, bhighPriority, 0, 0);
            GetCombatController()->RecalculateTargetPriority(apTarget);
        }
    }
```

```cpp
// src/Oblivion/AI/CombatController.cpp:7597-7616 (AddTarget early returns leaving apTarget absent from pTargetList)
void CombatController::AddTarget(Actor* apTarget, SInt32 iPriority, bool abHighPriority, float afDamageDone, float afDamageTaken)
{
    if (!apTarget)
        return;
    Actor* pActor = pAttacker;
    if (apTarget == pActor)
        return;
    BaseProcess* pProcess = apTarget->GetCurrentAIProcess();
    if (pProcess && pProcess->GetCommandingActor() == pActor)
        return;
    if (!pAttacker->GetActorValue(ActorValue::SPEED))
    {
        float ffudge = pAttacker->GetReach() * 0.25;
        float fdistance = pAttacker->GetDistanceFromReference(apTarget, false);
        if (fdistance > pAttacker->GetReach() + ffudge)
            return;
    }
    if (IsActoraCombatTarget(apTarget))
        return;
```

```cpp
// src/Oblivion/AI/CombatController.cpp:2208-2211 (1-arg wrapper)
void CombatController::RecalculateTargetPriority(Actor* apActor)
{
    RecalculateTargetPriority(apActor, apActor == GetTarget() ? !CanReachTarget() : true, 1);
}
```

```cpp
// src/Oblivion/AI/CombatController.cpp:5059-5152 (Null deref at :5143 and :5148)
void CombatController::RecalculateTargetPriority(Actor* apActor, bool abCantReachTarget, bool abSort)
{
    CombatTarget* ptarg = 0;
    for (BSSimpleList<CombatTarget*>* pNode = pTargetList; pNode; pNode = pNode->m_pkNext)
    {
        if (pNode->IsEmpty())
            break;
        ptarg = pNode->m_item;
        if (ptarg->pTargetActor == apActor)
            break;
        ptarg = 0;
    }
    BaseProcess* pAttackerProcess = 0;
    BaseProcess* pTargetProcess = apActor->GetCurrentAIProcess();
    if (pTargetProcess)
    {
    pAttackerProcess = pAttacker->GetCurrentAIProcess();
    if (pTargetProcess->GetProcessLevel() == pAttackerProcess->GetProcessLevel())
    {
        bool bcanmove = true;
        if (!apActor->GetActorValue(ActorValue::SPEED))
            bcanmove = false;
        float fdistance = 0.0f;
        if (ptarg && !ptarg->bHighPriority)
        {
            switch (eCurrentStrategy)
            {
            case CombatController::HANDTOHAND:
            case CombatController::MELEE_WEAPON:
            case CombatController::MELEE_MAGIC:
                if (apActor == GetTarget())
                    fdistance = 100.0f;
                else
                    fdistance = pAttacker->GetDistanceFromReference(apActor, 0);
                break;
            case CombatController::RANGED_WEAPON:
            case CombatController::RANGED_MAGIC:
                if (pAttacker->LineOfSight(0, apActor, 1, 0, 0))
                    fdistance = pAttacker->GetDistanceFromReference(apActor, 0);
                else
                    fdistance = pAttacker->GetDistanceFromReference(apActor, 0) + 150.0f;
                break;
            }
            if (!bcanmove && fdistance > GetCurrentAttackReach())
            {
                ptarg->SetPriority(-1);
            }
            else
            {
                float fpriority = CombatFormulas::GetInitialTargetValue(apActor->GetBaseActorFloatValue(ActorValue::HEALTH), (float)apActor->GetActorValue(ActorValue::HEALTH),
                    (float)(SInt32)pAttacker->GetActorBase(0)->GetHealth(), ptarg->fDamageDone, fdistance);
                ptarg->iPriority = (SInt32)fpriority;
                if ((UInt8)abCantReachTarget)
                {
                    ptarg->bHighPriority = 0;
                    SInt32 iPriority = ptarg->GetPriority();
                    ptarg->SetPriority((SInt32)(iPriority * *fAICombatTargetUnreachablePriorityMult.GetFloatPtr()));
                }
            }
            if (GetTarget() == apActor)
            {
                BSSimpleList<TESObjectREFR*>* ptestlist = g_processManager.IsActorTargetingREFinPackage(apActor, PTYPE_COMBAT, 1);
                if (ptestlist)
                {
                    SInt32 iCount = ptestlist->CountItems();
                    ptestlist->RemoveAll();
                    delete ptestlist;
                    if (iCount > 2)
                    {
                        BSSimpleList<CombatTarget*>* pTargets = pTargetList;
                        if (((BSSimpleList<CombatTarget*>*)pTargets)->CountItems() > 1)
                        {
                            CombatTarget* pSecond = pTargets->m_pkNext->m_item;
                            SInt32 iSecond = pSecond->GetPriority();
                            if ((float)iSecond != -1.0f)
                                pSecond->iPriority += iCombatCurrentTargetBonus.uValue.i;
                        }
                    }
                }
            }
        }
    }
    else
    {
        ptarg->SetPriority((SInt32)ptarg->GetPriority() / 2);
    }
    }
    else
    {
        ptarg->SetPriority(0);
    }
    if ((UInt8)abSort)
        SortTargetPriorities();
}
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Caller #1 (Unsafe) | `Actor::StartCombat` (`Actor.cpp:5359-5360`) | `NO` | Calls `AddTarget` (which can early-return without inserting) then unconditionally calls `RecalculateTargetPriority(apTarget)`. |
| Caller #2 (Safe) | `CombatController::CalculateTargetPriorities` (`CombatController.cpp:3803`) | `YES` | Walks `pTargetList` when `apActor == 0` (note: sole external call `Actor.cpp:4486` passes `(Actor*)iprocess` where `iprocess == 0`). |
| Caller #3 (Safe) | `CombatController::TakeHit` (`CombatController.cpp:5681`) | `YES` | Guarded by `else` of `if (!IsActoraCombatTarget(apAttacker))`. |
| Sink | `CombatController::RecalculateTargetPriority` (`CombatController.cpp:5143,5148`) | `NO` | Unchecked `ptarg->SetPriority(...)` on `nullptr` when `pTargetProcess == nullptr` (`:5148`) or process levels differ (`:5143`). |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** Launch `Oblivion64.exe` from any save with a nearby NPC `A` (in `HIGH` process) and any distant/different-cell or disabled NPC `B` (e.g., an NPC in another cell in `LOW`/`MIDDLE_HIGH` process, or a nearby NPC disabled via `disable` so `pCurrentProcess == nullptr`).
- **T1:** Put `A` into combat with the player (`<A>.startcombat player`) so `A->GetCombatController()` is created with `GetTarget() == pPlayer`.
- **T2:** Reduce `A`'s Speed to `0` (`<A>.setav speed 0`, or via vanilla Damage/Drain Speed spell/poison in gameplay).
- **T3:** Issue `<A>.startcombat <B>` (or trigger AI alarm/script `StartCombat` against distant/disabled actor `B`).
- **T4:** `Actor::StartCombat` (`Actor.cpp:5352-5360`) sees `GetCombatController() != nullptr` and `GetTarget() != B`, calls `AddTarget(B, ...)` (`CombatController.cpp:7607-7613`), which sees `!pAttacker->GetActorValue(ActorValue::SPEED)` and `fdistance > reach + fudge`, returning early WITHOUT inserting `B` into `pTargetList`.
- **T5:** `Actor.cpp:5360` immediately calls `RecalculateTargetPriority(B)` (`CombatController.cpp:5059`). Loop `:5062-5069` leaves `ptarg == nullptr`. Because `B` has `pTargetProcess == nullptr` (`:5148`) or a different process level from `A` (`:5143`), `ptarg->SetPriority(...)` dereferences `nullptr` (`0x0`) -> **deterministic `0xC0000005` crash**.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `CombatController::StartCombat` (`Actor.cpp:5359-5360`) is the only caller of `RecalculateTargetPriority(Actor*)`. A secondary `AddTarget` early-return trigger (`CombatController.cpp:7605`: `pProcess->GetCommandingActor() == pActor`) also hits `:5143` if a combatant's commanded/summoned actor is in `MIDDLE_HIGH`/`LOW` process when `StartCombat` is called against it.
- **Sink Call-Site Siblings:** Notice `CombatController::CalculateTargetPriorities` (`CombatController.cpp:3798`) dereferences `GetCombatTarget(GetTarget())->bHighPriority`, which is safe because `GetTarget()` returns `pTargetList->m_item->pTargetActor` and is checked non-null at `:3795` when `apActor == 0`.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- Verify in `Actor::StartCombat` (lines prior to `Actor.cpp:5352`, not included above) whether `StartCombat` early-returns on `apTarget->GetDisabled()` or `apTarget->GetCurrentAIProcess() == nullptr` before reaching line `5352`. Even if `StartCombat` rejects disabled actors (blocking `:5148`), a live, enabled actor `B` in `MIDDLE_HIGH`/`MIDDLE_LOW`/`LOW` process (e.g., an exterior/adjacent-cell NPC) passes enabled/alive checks and has `pTargetProcess != nullptr` with `pTargetProcess->GetProcessLevel() != pAttackerProcess->GetProcessLevel()`, hitting **`ptarg->SetPriority((SInt32)ptarg->GetPriority() / 2)` at line `5143`**. Stage-3 should note checking `Actor::StartCombat` prologue guards during Stage-4 repro verification.

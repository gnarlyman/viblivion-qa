## EVIDENCE_PACKET: PKT-w81c6a-01

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81c6a-01`
- **Merged Stage-1 Leads:** `["w8_1c6_a-L02"]`
- **Playbook Rule & Axes:** `PB-001`, `PB-002` (`RAW_PTR_LIFETIME`, `TEARDOWN_ORDER`)
- **Primary Location & Symbol:** `src/Oblivion/AI/Character.cpp:1208-1296` (`Character::TrespassAlarm`) & `src/Oblivion/AI/ProcessLists.cpp:2630-2650` (`ProcessLists::AddtoGlobalCrimeList`)
- **Impact Class:** `UAF_CRASH`
- **`pr_relation`:** `NONE` *(Untouched by all open PRs and absent from `G-154..G-189` / `S-1..S-151`.)*

### Block 2: Defect Claim & Violated Engine Invariant
Every `Crime*` stored in `g_processManager.GlobalCrimeListArray[6]` must remain alive until explicitly unlinked from the list before `delete`. When `Character::TrespassAlarm` is invoked with `aiCrime != -1` (re-alarming an existing trespass crime from `MiddleHighProcess.cpp:4195`), it fetches the live list-owned `Crime* pcrime` via `GetCrimeinGlobalCrimeList` without unlinking it, and then **every single exit path (all 4 exits)** deletes `pcrime` while leaving its dangling pointer inside `GlobalCrimeListArray[CRIME_TYPE_TRESPASS]`: the 3 abort paths execute `delete pprevcrime;` directly (`:1229, :1239, :1293`), and the **normal success path** calls `g_processManager.AddtoGlobalCrimeList(pcrime)` (`:1282`), which on 1.2+ executes `else delete apCrime;` (`ProcessLists.cpp:2649`) because `pcrime` is already in the list — followed immediately by a UAF read `return pcrime->GetCrimeNumber();` at `Character.cpp:1284` and subsequent UAF/double-free across `MiddleHighProcess`, `SaveGame`, `GetSaveSize`, `Revert`, and `NullOutActorInCrimeList`.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

#### 1. `src/Oblivion/AI/Character.cpp:1208-1296` (`Character::TrespassAlarm`)
```cpp
SInt32 Character::TrespassAlarm(TESObjectREFR* apRef, TESForm* apOwnership, SInt32 aiCrime)
{
    char string[300];
    if (!GetRace()->GetPlayable())
        return -1;
    Crime* pcrime;
    if (aiCrime == -1)
        pcrime = new Crime(TESPackage::CRIME_TYPE_TRESPASS, apRef, this, 0, 0, apOwnership);
    else
        pcrime = g_processManager.GetCrimeinGlobalCrimeList(TESPackage::CRIME_TYPE_TRESPASS, aiCrime);
    if (!pcrime)
        return -1;
    BSSimpleList<TESObjectREFR*>* pRefList;
    BSSimpleList<TESObjectREFR*>* pTemp;
    Crime* pprevcrime;
    if (this != pPlayer && GetActorValue(ActorValue::SNEAK) == 100 && IsSneaking())
    {
        pprevcrime = g_processManager.GetCrimeinGlobalCrimeList(TESPackage::CRIME_TYPE_TRESPASS, aiCrime);
        if (pprevcrime != pcrime)
            delete pcrime;
        else
            delete pprevcrime;
        return -1;
    }
    pRefList = g_processManager.SendCrimetoHighList(pcrime);
    if (!pRefList)
    {
        pprevcrime = g_processManager.GetCrimeinGlobalCrimeList(TESPackage::CRIME_TYPE_TRESPASS, aiCrime);
        if (pprevcrime != pcrime)
            delete pcrime;
        else
            delete pprevcrime;
        return -1;
    }
    BSSimpleList<TESObjectREFR*>* pIter;
    for (pTemp = pRefList; pTemp; pTemp = pIter)
    {
        Actor* pactor = (Actor*)pTemp->m_item;
        if (!pactor)
            break;
        bool bpers = false;
        if (pactor == pcrime->GetCrimeTarget() || pcrime->GetCrimeTarget()->GetOwner() == pactor)
            bpers = true;
        if (apRef->IsPartofEvilFaction() && !pactor->IsPartofEvilFaction())
        {
            pIter = pTemp->m_pkNext;
            continue;
        }
        float dispostionmod = (float)pcrime->GetDispositionModforCrime(pactor, bpers);
        if (!pactor->IsActoraGuard())
            pactor->ModifyDispositionTowardActor(pcrime->GetCriminal(), dispostionmod);
        if (pcrime->DoesActorCareAboutCrime(pactor->GetDisposition(this), pactor))
        {
            pactor->InitiateAlarm(pcrime, 0, 1, 0);
            if (!IsPartofEvilFaction())
                pcrime->AddtoActorKnowList(this);
        }
        else
        {
            Script::SetCrimeVictim(apOwnership);
            pactor->SetDialogueItemTarget(pcrime->GetCriminal());
            TESTopic* pTopic = TESTopic::GetTopic(DT_COMBAT, 0xF);
            if (pcrime->GetCriminal() && pactor->GetShouldAttackActor(pcrime->GetCriminal()))
                pactor->StartCombat(pcrime->GetCriminal(), 0, 0, 0, 0, 1);
            else
                pactor->GetCurrentAIProcess()->ProcessGreet(pactor, pTopic, 0, 0, 1);
            Script::SetCrimeVictim(0);
        }
        sprintf(string, "alarm Trespass sent to  %s ", pactor->GetFullName());
        Interface::PrintLine(string);
        pIter = pTemp->m_pkNext;
    }
    pRefList->RemoveAll();
    delete pRefList;
    if (pcrime->GetRefCount())
    {
        g_processManager.AddtoGlobalCrimeList(pcrime);
        delete pTemp;
        return pcrime->GetCrimeNumber();
    }
    {
        pprevcrime = g_processManager.GetCrimeinGlobalCrimeList(TESPackage::CRIME_TYPE_TRESPASS, aiCrime);
        if (pprevcrime != pcrime)
            delete pcrime;
        else
            delete pprevcrime;
        return -1;
    }
}
```

#### 2. `src/Oblivion/AI/ProcessLists.cpp:2629-2651` (`ProcessLists::AddtoGlobalCrimeList`, active 1.2+ branch)
```cpp
void ProcessLists::AddtoGlobalCrimeList(Crime* apCrime)
{
    if (!apCrime || (SInt32)apCrime->GetCrimeType() <= TESPackage::CRIME_TYPE_NONE || (SInt32)apCrime->GetCrimeType() >= TESPackage::CRIME_TYPE_COUNT)
        return;
    BSSimpleList<Crime*>* pGlobalCrimeList = GlobalCrimeListArray[apCrime->GetCrimeType()];
#if OBLIVION_VERSION < OBLIVION_1_2_0214
    // 1.0/1.1 store the list after the add and leak a duplicate crime.
    if (!pGlobalCrimeList)
        pGlobalCrimeList = new BSSimpleList<Crime*>();
    if (!pGlobalCrimeList->IsInList(apCrime))
        pGlobalCrimeList->AddHead(apCrime);
    this->GlobalCrimeListArray[apCrime->ecrime] = pGlobalCrimeList;
#else
    if (!pGlobalCrimeList)
    {
        pGlobalCrimeList = new BSSimpleList<Crime*>();
        this->GlobalCrimeListArray[apCrime->GetCrimeType()] = pGlobalCrimeList;
    }
    if (!pGlobalCrimeList->IsInList(apCrime))
        pGlobalCrimeList->AddHead(apCrime);
    else
        delete apCrime;
#endif
}
```

#### 3. `src/Oblivion/AI/MiddleHighProcess.cpp:4186-4203` (Reachable caller passing `aiCrime != -1`)
```cpp
        if ((!pTresPack->GetWarningMaxLevel() || (pTresPack->GetWarning() > pTresPack->GetWarningMaxLevel() && pTresPack->fwarningtimer <= 0.0f)) && pact)
        {
            if (apActor->IsActoraGuard())
            {
                if (pTresPack->GetCrimeNumber() != -1)
                {
                    Crime* pcrime = g_processManager.GetCrimeinGlobalCrimeList(TESPackage::CRIME_TYPE_TRESPASS, pTresPack->GetCrimeNumber());
                    if (pcrime && !pcrime->GetGuardResponding())
                        ptargetactor->TrespassAlarm(apActor, pTresPack->pOwner, pTresPack->GetCrimeNumber());
                }
                else
                    pTresPack->iCrimeNumber = ptargetactor->TrespassAlarm(apActor, pTresPack->pOwner, -1);
                return;
            }
            apActor->GetCurrentAIProcess()->EnterCombat(apActor, ptargetactor, 0, 0, 0, 0, 0, 0, 0, 1);
            return;
        }
```

#### 4. `src/Oblivion/AI/ProcessLists.cpp:1429-1447` (`GetCrimeinGlobalCrimeList` does not unlink) & `src/Oblivion/AI/AlarmPackage.cpp:238-243` (`Crime::~Crime` does not unlink)
```cpp
Crime* ProcessLists::GetCrimeinGlobalCrimeList(TESPackage::CRIME_TYPE aeType, SInt32 aiCrime)
{
    if ((SInt32)aeType > TESPackage::CRIME_TYPE_NONE && (SInt32)aeType <= TESPackage::CRIME_TYPE_COUNT)
    {
        BSSimpleList<Crime*>* pGlobalCrimeList = GlobalCrimeListArray[aeType];
        Crime* preturncrime = 0;
        while (pGlobalCrimeList)
        {
            Crime* pcrime = pGlobalCrimeList->m_item;
            if (!pcrime || preturncrime)
                break;
            pGlobalCrimeList = pGlobalCrimeList->m_pkNext;
            if (pcrime->GetCrimeNumber() == aiCrime)
                preturncrime = pcrime;
        }
        return preturncrime;
    }
    return 0;
}
```
```cpp
Crime::~Crime()
{
    if (pDataHandler && !pDataHandler->GetClearingData())
        g_processManager.GetActorsProcessCrimeAlarm(this, true);
    pActorsknowofCrime.RemoveAll();
}
```

#### 5. `src/Oblivion/AI/ProcessLists.cpp:1256-1299` (Downstream UAF / double-free sinks on `GlobalCrimeListArray`)
```cpp
UInt16 ProcessLists::GetSaveSize()
{
    UInt16 isize = 4;
    for (UInt32 i = 0; i < 6; i++)
    {
        isize += 2;
        for (BSSimpleList<Crime*>* plist = GlobalCrimeListArray[i]; plist; plist = plist->m_pkNext)
        {
            if (plist->IsEmpty())
                break;
            isize += plist->m_item->GetSaveSize();
        }
    }
    return isize;
}
...
void ProcessLists::Revert()
{
    for (UInt32 i = 0; i < 6; i++)
    {
        BSSimpleList<Crime*>* pGlobalCrimeList = GlobalCrimeListArray[i];
        Crime* pCrime;
        while (pGlobalCrimeList && (pCrime = pGlobalCrimeList->m_item) != 0)
        {
            delete pCrime;
            pGlobalCrimeList->RemoveHead();
        }
    }
}
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Caller (`aiCrime != -1`) | `MiddleHighProcess.cpp:4191-4196` | `NO` | Passes live `pTresPack->GetCrimeNumber()` from `GlobalCrimeListArray[CRIME_TYPE_TRESPASS]` whenever `pcrime && !pcrime->GetGuardResponding()`. |
| Lookup | `ProcessLists::GetCrimeinGlobalCrimeList` (`ProcessLists.cpp:1429-1447`) | `NO` | Read-only walk; leaves `Crime*` linked in `GlobalCrimeListArray[CRIME_TYPE_TRESPASS]`. |
| Free Sink (Abort 1-3) | `Character::TrespassAlarm` (`Character.cpp:1225-1230, 1235-1240, 1289-1294`) | `NO` | Deletes `pcrime` (`pprevcrime == pcrime`) without removing it from `GlobalCrimeListArray[CRIME_TYPE_TRESPASS]`. |
| Free Sink (Success) | `ProcessLists::AddtoGlobalCrimeList` (`ProcessLists.cpp:2646-2649`) | `NO` | Because `pGlobalCrimeList->IsInList(apCrime)` is true, executes `delete apCrime;` without unlinking from `GlobalCrimeListArray`! |
| Immediate UAF Read | `Character::TrespassAlarm` (`Character.cpp:1284`) | `NO` | Executes `return pcrime->GetCrimeNumber();` on the `Crime*` just deleted on line 1282. |
| Destructor | `Crime::~Crime` (`AlarmPackage.cpp:238-243`) | `NO` | Clears `AlarmPackage` references via `GetActorsProcessCrimeAlarm(this, true)` and `pActorsknowofCrime`, but never removes `this` from `GlobalCrimeListArray`. |
| Downstream UAF / Double-Free | `MiddleHighProcess.cpp:4193`, `ProcessLists::GetSaveSize:1264`, `ProcessLists::Revert:1295`, `ProcessLists::NullOutActorInCrimeList:1227` | `NO` | Dereferences or double-frees the dangling `Crime*` left in `GlobalCrimeListArray[CRIME_TYPE_TRESPASS]`. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..T5`)
- **T0:** Player (or NPC) trespasses in a guard-patrolled restricted interior/cell where a guard initiates a `TrespassPackage` (`MiddleHighProcess.cpp:4186-4199`), and `pTresPack->iCrimeNumber == -1`.
- **T1:** Warning timer expires; `MiddleHighProcess.cpp:4198` calls `ptargetactor->TrespassAlarm(apActor, pTresPack->pOwner, -1)`. A non-guard witness cares (or guards hit `iNumberGuardsCrimeResponse` at `Character.cpp:1761`, leaving `pcrime->bguardrespond == false` while `pcrime->GetRefCount() > 0`). `AddtoGlobalCrimeList(pcrime)` links `pcrime` into `GlobalCrimeListArray[CRIME_TYPE_TRESPASS]` and stores `pcrime->GetCrimeNumber()` in `pTresPack->iCrimeNumber`.
- **T2:** On the next AI tick of the guard's `TrespassPackage`, `MiddleHighProcess.cpp:4191-4195` sees `pTresPack->GetCrimeNumber() != -1`, looks up `pcrime` in `GlobalCrimeListArray`, sees `!pcrime->GetGuardResponding()`, and calls `ptargetactor->TrespassAlarm(apActor, pTresPack->pOwner, pTresPack->GetCrimeNumber())`.
- **T3:** Inside `Character::TrespassAlarm:1217`, `pcrime` is fetched from `GlobalCrimeListArray[CRIME_TYPE_TRESPASS]` without unlinking.
- **T4:** Regardless of outcome:
  - If no witness detects the trespasser (`!pRefList`, `:1233`) or NPC has Sneak 100 (`:1223`) or `!pcrime->GetRefCount()` (`:1287`), `delete pprevcrime;` frees `pcrime` while leaving it in `GlobalCrimeListArray[CRIME_TYPE_TRESPASS]`.
  - If `pcrime->GetRefCount() > 0` (`:1280`), `AddtoGlobalCrimeList(pcrime)` (`ProcessLists.cpp:2648-2649`) takes `else delete apCrime;` (since `IsInList(pcrime)` is true!), freeing `pcrime` while leaving it in `GlobalCrimeListArray[CRIME_TYPE_TRESPASS]`, and line `1284` immediately faults reading `pcrime->GetCrimeNumber()` under `--guard-heap 1`!
- **T5:** On any abort exit, the very next AI tick (`MiddleHighProcess.cpp:4193`), `save` (`ProcessLists::GetSaveSize:1264`), or `load`/`Revert` (`ProcessLists.cpp:1295`) hits deterministic `0xC0000005` UAF or double-free on the dangling `Crime*` node in `GlobalCrimeListArray[CRIME_TYPE_TRESPASS]`.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** Other `Character::*Alarm` methods (`AttackAlarm`, `MurderAlarm`, `StealHorseAlarm`, `StealAlarm`, `PickpocketAlarm`) always construct a fresh `new Crime(...)` (none accept an existing `aiCrime` ID), so only `TrespassAlarm` hits the duplicate-in-list `AddtoGlobalCrimeList` `else delete apCrime;` trap and `pprevcrime == pcrime` unlinked delete.
- **Sink Call-Site Siblings:** `ProcessLists::AddtoGlobalCrimeList` (`ProcessLists.cpp:2646-2649`) deletes any already-listed `apCrime` without removing it from `GlobalCrimeListArray` (a 1.2 patch regression intended to prevent leaks on duplicate-ID objects, which instead turns duplicate pointer re-insertion into a UAF). Check all other callers of `AddtoGlobalCrimeList` in `w8_1c5_pl` / `Character.cpp`.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- Reproducing `MiddleHighProcess.cpp:4195` requires `pTresPack->iCrimeNumber != -1` **and** `!pcrime->GetGuardResponding()` after the first `TrespassAlarm(..., -1)` call. If the warning guard itself is in `SendCrimetoHighList` and immediately responds (`InitiateAlarm` sets `apCrime->bguardrespond = true` at `Character.cpp:1787` or `:1846`), `pcrime->GetGuardResponding()` becomes `true` and line 4195 is skipped. However, `bguardrespond` remains `false` whenever (a) `iNumberGuardsCrimeResponse` guards are already arresting the criminal (`Character.cpp:1761-1774` returns without setting `bguardrespond = true`), (b) the warning guard is in combat/fleeing/dead (`Character.cpp:1804-1822` returns without setting `bguardrespond = true`), or (c) only a non-guard witness detects the trespass on the first call (e.g., player/NPC breaks line-of-sight from the guard while seen by a citizen). Once line 4195 is entered, **100% of paths** through `TrespassAlarm` delete the live `GlobalCrimeListArray` entry without unlinking it.

---

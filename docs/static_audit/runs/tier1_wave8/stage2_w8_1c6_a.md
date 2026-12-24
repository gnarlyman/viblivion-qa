### Part 1: Disposition Summary Fence (`stage2_decisions.json`)

```json
{
  "cluster_id": "w81c6a",
  "killed_leads": [
    {
      "lead_id": "w8_1c6_a-L01",
      "status": "KILLED_STAGE2",
      "reason": "DUPLICATE_EXISTING_G(G-167)",
      "fp_filter_id": "FP-004",
      "dormant_shunt": true,
      "kill_proof": "RIP-007 (MobileObject.cpp:1041 player RemoveHeadTrackTarget omitting EXTRA_HEAD_TRACK_TARGET) duplicates tracked runtime-confirmed G-167 (S-4). Shadowed HighProcess::HeadTrackingTargets[0..4] slots missed by GetHeadingTarget()==this at MobileObject.cpp:1000-1001 during SetDelete(true) do not cause a UAF after free because ~TESObjectREFR -> ProcessLists::ReferDestructorNullOut (ProcessLists.cpp:3574-3575) calls HighProcess::RemoveHeadTrackTarget(apActor) (HighProcess.cpp:1122-1131, scanning all 5 slots) on every PROCESS_TYPE_HIGH actor prior to freeing. Unguarded pPlayer->pCurrentProcess->GetDesiredTarget() at MobileObject.cpp:1046 is dormant (FP-004): CleanUpOtherMobileObjects is only invoked from live SetDelete/projectile teardown where pPlayer holds a live HighProcess."
    },
    {
      "lead_id": "w8_1c6_a-L06",
      "status": "KILLED_STAGE2",
      "reason": "GUARD_PROVEN",
      "fp_filter_id": "FP-004",
      "dormant_shunt": false,
      "kill_proof": "BaseProcess::Copy(BaseProcess* apProcess) explicitly guards 'if (!apProcess) return;' at src/Oblivion/AI/BaseProcess.cpp:175-178, so DeleteCurrentProcess() nulling this->pCurrentProcess inside ReferenceProcessList::RemoveReference (ReferenceProcessList.cpp:362-364) does NOT crash pNewProcess->Copy(this->pCurrentProcess) at MobileObject.cpp:254. Moreover, Actor and ArrowProjectile override MovetoHigh(); every caller reaching MobileObject::MovetoHigh() (MobileObject.cpp:166-167, 281-284) already guarantees pCurrentProcess != nullptr before line 251."
    },
    {
      "lead_id": "w8_1c6_a-L10",
      "status": "KILLED_STAGE2",
      "reason": "GUARD_PROVEN",
      "fp_filter_id": "FP-001",
      "dormant_shunt": false,
      "kill_proof": "Character::~Character (Character.cpp:347-368) and Creature::~Creature (Creature.cpp:111-124) symmetrically clear the peer's pHorseRider before freeing themselves (phorse->SetRider(0) / pHorseRider->SetHorse(0)), preventing cross-destructor dangling pointers. Character::SetHorse(0) calling AttachReference3DToQuad(this) on a still-valid TESObjectREFR is immediately undone by TESObjectREFR::Set3D(0) at Character.cpp:363, and the shadowed GetOffHorseQuick() check is benign dead code. Unswizzled Actor::pHorseRider between Actor::LoadGame:6129 and Actor::InitLoadGame:3654 is a standard valid two-phase FormID swizzle (FP-001)."
    },
    {
      "lead_id": "w8_1c6_a-L11",
      "status": "KILLED_STAGE2",
      "reason": "GUARD_PROVEN",
      "fp_filter_id": "FP-004",
      "dormant_shunt": true,
      "kill_proof": "All 11 callers of Character::InitiateAlarm audited: the only 2 callers passing apCrime == nullptr (HighProcess.cpp:10710, 11004) both pass abSendAlarm == 0 (false), making Character.cpp:1820 (apCrime->GetReportedflag() inside 'if ((UInt8)abSendAlarm)') unreachable with null apCrime. All 9 callers passing abSendAlarm == 1 pass a live non-null Crime* whose criminal is active, and ProcessLists::NullOutActorInCrimeList (ProcessLists.cpp:1227-1231) deletes the Crime rather than nulling Crime::pcriminal."
    },
    {
      "lead_id": "w8_1c6_a-L12",
      "status": "KILLED_STAGE2",
      "reason": "GUARD_PROVEN",
      "fp_filter_id": "FP-004",
      "dormant_shunt": true,
      "kill_proof": "100% of reachable callers of Character::InitiateDialogue guarantee apTarget != nullptr prior to line 908: HighProcess.cpp:5401 (dereferenced :5395-5399), HighProcess.cpp:9743 (dereferenced :9737-9741), DialogMenu.cpp:881 (pPlayer), TESNPC.cpp:1277 (pPlayer), TESNPC.cpp:1330 (dereferenced :1304,1320,1324), TESNPC.cpp:1383 (dereferenced :1372,1382), and TESScriptFunctions.cpp:2925 (guarded 'if (!pSpeaker || !ptarget) return true;' at :2916)."
    },
    {
      "lead_id": "w8_1c6_a-L13",
      "status": "KILLED_STAGE2",
      "reason": "GUARD_PROVEN",
      "fp_filter_id": "FP-004",
      "dormant_shunt": false,
      "kill_proof": "Actor::IsActoraGuard() (src/Oblivion/AI/Actor.cpp:7780-7790) begins with 'if (!IsNPC()) return false;', so no non-TESNPC/creature can bypass the IsNPC() check at Character.cpp:1518-1525; thus dynamic_cast<TESNPC*>(pactorbase) at Character.cpp:1599 is always non-null. All 3 callers of PickpocketAlarm (ContainerMenu.cpp:936, 1205; TESNPC.cpp:1305) pass a non-null Actor* already dereferenced prior to the call."
    },
    {
      "lead_id": "w8_1c6_a-L14",
      "status": "KILLED_STAGE2",
      "reason": "GUARD_PROVEN",
      "fp_filter_id": "FP-004",
      "dormant_shunt": false,
      "kill_proof": "Every runtime mutator calling ModifierList::AddModifier deduplicates by 8-bit key first: SetModifier (ModifierList.cpp:452-458) and AdjustModifier (ModifierList.cpp:1018-1025) check GetModifierItem(acKey) before calling AddModifier, and SetAllModifiers (ModifierList.cpp:227-280) calls DeleteAllModifiers() before copying unique entries. With at most 72 actor values (<= 52 in entries; <= 236 distinct 8-bit keys outside the 20 fast/dedicated slots), GetSaveSize() is bounded <= 1,282 bytes (<< 65,535). Crafted >13,106-entry .ess payloads are already capped by TESSaveLoadGame's UInt16 record header (tracked in S-59/S-138)."
    }
  ],
  "survived_packets": [
    "PKT-w81c6a-01",
    "PKT-w81c6a-02",
    "PKT-w81c6a-03",
    "PKT-w81c6a-04",
    "PKT-w81c6a-05"
  ]
}
```

---

### Part 2: Self-Contained 7-Block Evidence Packets

---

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

## EVIDENCE_PACKET: PKT-w81c6a-02

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81c6a-02`
- **Merged Stage-1 Leads:** `["w8_1c6_a-L03", "w8_1c6_a-L04"]`
- **Playbook Rule & Axes:** `PB-012` (`RAW_PTR_LIFETIME`)
- **Primary Location & Symbol:** `src/Oblivion/AI/MobileObject.cpp:652-654` (`MobileObject::MoveHavok`) & `src/Oblivion/AI/MobileObject.cpp:822-871` (`MobileObject::Move`)
- **Impact Class:** `NULL_DEREF_CRASH`
- **`pr_relation`:** `OVERLAPS_OPEN_PR(#115, gnarlyman/viblivion#16)_STILL_PRESENT` *(PR `#115` and `gnarlyman/viblivion#16` edit `MobileObject.cpp:920-930` quadruped pitch math only, leaving `:652-654` and `:847-871` untouched. `MoveHavok:653` is a horizontal sibling of `S-124` `Actor.cpp:5730`; `Move:855` directly closes `RIP-289` from `S-128`.)*

### Block 2: Defect Claim & Violated Engine Invariant
`MobileObject` Havok helpers must guard nullable `bhkCharacterController*`, `hkCharacterProxy*`, `hkShapePhantom*`, and `NiAVObject*` (`Get3D()`) pointers before dereferencing them.
1. In `MobileObject::MoveHavok` (`MobileObject.cpp:652-654`), `(hkObject ? hkObject->getShapePhantom() : 0)->getWorld()` chains `hkWorldObject::getWorld()` (which reads `m_world` with no `if (this)` check, as established in `S-124`) directly onto the `: 0` ternary branch, guaranteeing a `0xC0000005` null dereference whenever `phkObject == nullptr` or `getShapePhantom() == nullptr`.
2. In `MobileObject::Move` (`MobileObject.cpp:847-871`), when `iHavokSkipFrameCountTEST:Havok` is non-zero (configurable via `Oblivion.ini` or console `SetINISetting`), line `855` unconditionally dereferences `pcon->QSupported()` before the function's own `if (pcon && ...)` null guard at line `871`, and lines `860-866` unconditionally dereference `Get3D()->GetLocalTransform()` / `SetTranslate()`.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

#### 1. `src/Oblivion/AI/MobileObject.cpp:630-660` (`MobileObject::MoveHavok`)
```cpp
void MobileObject::MoveHavok(bool abForceRec)
{
    bhkCharacterController* pcon = GetCharController();
    if (!pcon)
        return;
    Actor* pactor = IsActor() ? (Actor*)this : 0;
    bool bdead;
    if (pactor && pactor->GetLifeState() == ACTOR_LIFE_STATE_DEAD)
        bdead = true;
    else
        bdead = false;
    TESObjectCELL* pcell = GetParentCell();
    bhkWorld* pw;
    if (pcell)
    {
        if (pcell->GetInterior())
            pw = (bhkWorld*)pcell->GetExtra()->GetBHKWorld();
        else
            pw = TESObjectCELL::ExteriorWorld();
    }
    else
        pw = 0;
    hkCharacterProxy* hkObject = (hkCharacterProxy*)pcon->GethkObject();
    ahkWorld* worldObject = (ahkWorld*)(hkObject ? hkObject->getShapePhantom() : 0)->getWorld();
    bhkWorld* poldW;
    if (worldObject)
        poldW = (bhkWorld*)worldObject->getUserData();
    else
        poldW = 0;
```

#### 2. `src/BSHavok/bhkCharacterController.cpp:858-866` (Proof `phkObject` and `getShapePhantom()` are nullable)
```cpp
bool bhkCharacterController::SetShape(bhkShape* apShape, const hkVector4& arPos)
{
    if (!this || !phkObject)
        return false;
    hkShapePhantom* pp = static_cast<ahkCharacterProxy*>(phkObject)->getShapePhantom();
    if (!pp)
        return false;
```

#### 3. `src/Oblivion/AI/MobileObject.cpp:820-874` (`MobileObject::Move`)
```cpp
bhkCharacterController* MobileObject::Move(float afDeltaTime, NiPoint3& arDeltaMove, UInt32 aiMoveDir)
{
    bhkCharacterController* pcon = GetCharController();
    bool bisProjectile = IsProjectile();
    ...
    NiPoint3 newPos;
    NiPoint3 current;
    if (iHavokSkipFrameCount.uValue.u)
    {
        if (iLastFrameCounter != Main::iFrameCounter)
        {
            UInt32 iFrameCounter = Main::iFrameCounter % (iHavokSkipFrameCount.uValue.u + 1);
            iLastFrameCounter = Main::iFrameCounter;
            bSkipHavokThisFrame = iFrameCounter != 0;
        }
        if (bSkipHavokThisFrame && pcon->QSupported())
        {
            NiMatrix3 rot;
            rot.MakeZRotation(data.Angle.z);
            arDeltaMove = rot * arDeltaMove;
            NiPoint3 translate = arDeltaMove + Get3D()->GetLocalTransform().m_Translate;
            Get3D()->SetTranslate(translate);
            return pcon;
        }
        NiNode* node = (NiNode*)Get3D();
        NiPoint3* refPos = (NiPoint3*)&GetLocationOnReference();
        NiPoint3 offset = node->GetLocalTransform().m_Translate - *refPos;
        NiMatrix3 rot;
        rot.MakeZRotation(data.Angle.z);
        arDeltaMove += rot.Inverse() * offset;
    }
    if (pcon && !static_cast<TESObjectREFR*>(this)->IsDead(true))
```
*(Setting declaration at `src/Oblivion/AI/MobileObject.cpp:116`: `SettingT<INISettingCollection> iHavokSkipFrameCount("iHavokSkipFrameCountTEST:Havok", 0);`)*

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Sink 1 | `MobileObject::MoveHavok` (`MobileObject.cpp:652-654`) | `NO` | Evaluates `(hkObject ? hkObject->getShapePhantom() : 0)->getWorld()` without checking the result of the ternary before calling `->getWorld()`. |
| Sink 2 | `MobileObject::Move` (`MobileObject.cpp:855, 860-866`) | `NO` | Dereferences `pcon->QSupported()` before `if (pcon && ...)` at `:871`, and dereferences `Get3D()` without null checks whenever `iHavokSkipFrameCountTEST:Havok != 0`. |
| Nullable Proof | `bhkCharacterController::SetShape` (`bhkCharacterController.cpp:860-865`) & `bhkCharacterController.h:568` | `YES` | Explicitly guards both `!phkObject` and `!getShapePhantom()`. |
| Nullable Proof (`pcon`) | `MobileObject::Move` (`MobileObject.cpp:871, 975-982`) | `YES` | Line `:871` explicitly handles `pcon == nullptr` via the non-Havok fallback path (`:975-982`), proving `Move()` is reachable with `pcon == nullptr`. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..T3`)
- **Path A (`MoveHavok:653`):**
  - **T0:** An actor or mobile object has a `bhkCharacterController` whose `phkObject` or `getShapePhantom()` is null (e.g., mid-load/uninitialized controller or unloaded interior cell transition, identical precondition to `S-124`).
  - **T1:** `MobileObject::InitHavok()` (`MobileObject.cpp:1143`) or `MobileObject::MovetoHigh()` (`:259`) invokes `MoveHavok(0)`.
  - **T2:** Line `653` evaluates `(hkObject ? hkObject->getShapePhantom() : 0)->getWorld()` on `nullptr` -> immediate `0xC0000005` read AV.
- **Path B (`Move:855, 860-866`, zero mods):**
  - **T0:** Launch `Oblivion64.exe` with `iHavokSkipFrameCountTEST=1` in `[Havok]` of `Oblivion.ini` (or run console `SetINISetting "iHavokSkipFrameCountTEST:Havok" 1`).
  - **T1:** Any `MobileObject` (e.g., an NPC in `MiddleHighProcess` without 3D/controller, or a projectile/actor moving before `InitHavok()` / after `DetachCharController()`) calls `MobileObject::Move(...)`.
  - **T2:** On a skipped frame (`bSkipHavokThisFrame == true`), line `855` dereferences `pcon->QSupported()` with `pcon == nullptr` (or line `860` dereferences null `Get3D()`) -> immediate `0xC0000005`. On a non-skipped frame, line `866` dereferences null `Get3D()` -> immediate `0xC0000005`.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:**
  - `Actor::FinishInitLoadGame` (`src/Oblivion/AI/Actor.cpp:5730`) has the exact same `(ahkWorld*)(hkObject ? hkObject->getShapePhantom() : 0)->getWorld()` bug (already tracked as `S-124`).
  - `Actor::Resurrect` (`src/Oblivion/AI/Actor.cpp:10541`) is `S-128` (`RIP-289` parent).
  - `Character::InitiateMountHorsePackage` (`src/Oblivion/AI/Character.cpp:2023-2024`) is tracked in `PKT-w81c6a-03` (`RIP-289` sibling).
  - All other `GetCharController()` callers in `MobileObject.cpp` (`:632`, `:1103`, `:1191`, `:1201`, `:1212`) are properly null-checked.
- **Sink Call-Site Siblings:** `bhkCharacterController.cpp:911` (`InitFrontBack`) also loads `hkShapePhantom* pp = phkObject ? ... : 0;` (audit in BSHavok wave).

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- For Path B (`MobileObject::Move:855-866`), `iHavokSkipFrameCountTEST:Havok` defaults to `0`, so default-INI vanilla sessions do not enter lines `847-870`; however, it is a live `INISettingCollection` setting exposed to `Oblivion.ini` and `SetINISetting` (and matches `RIP-289` explicitly).
- For Path A (`MobileObject::MoveHavok:653`), `bhkCharacterController::Init` normally allocates `phkObject` and its `hkShapePhantom` on construction; `phkObject == nullptr` requires either a controller constructed with incomplete/failed `Init` or post-load/detached state (same risk profile already adjudicated `HIGH` in `S-124`).

---

## EVIDENCE_PACKET: PKT-w81c6a-03

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81c6a-03`
- **Merged Stage-1 Leads:** `["w8_1c6_a-L05"]`
- **Playbook Rule & Axes:** `PB-012` (`RAW_PTR_LIFETIME`)
- **Primary Location & Symbol:** `src/Oblivion/AI/Character.cpp:1977-2028` (`Character::InitiateMountHorsePackage`)
- **Impact Class:** `NULL_DEREF_CRASH`
- **`pr_relation`:** `NONE` *(Untouched by open PRs; horizontal sibling of `S-128`/`RIP-289` and `S-125`.)*

### Block 2: Defect Claim & Violated Engine Invariant
`Character::InitiateMountHorsePackage` must null-guard `GetCharController()` before invoking `pcon->SetCollisionGroup(igroup)` (as `MobileObject.cpp:632, 1191, 1201, 1212` do) and must null-guard `pCurrentProcess` across all uses (especially after synchronous `MagicTarget::Dispel` calls at lines `1981-1985` and `StealHorseAlarm` at line `2017`). Instead, lines `2023-2024` unconditionally dereference `GetCharController()->SetCollisionGroup(igroup)` for any non-player NPC mounting a horse in `SIT_SLEEP_WAITING_FOR_SIT_ANIM` when the horse is in `ANIM_ACTION_WAIT_FOR_SPECIAL_IDLE`, and lines `2007, 2011, 2027` dereference `pCurrentProcess` without checking non-null despite line `1988` explicitly guarding `if (pCurrentProcess && ...)`.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

#### 1. `src/Oblivion/AI/Character.cpp:1977-2028` (`Character::InitiateMountHorsePackage`)
```cpp
void Character::InitiateMountHorsePackage(Creature* apHorse)
{
#if OBLIVION_VERSION >= OBLIVION_1_1_425
    MagicCaster* caster = 0;
    MagicTarget::Dispel(MagicSystem::BOUND_AXE, caster);
    MagicTarget::Dispel(MagicSystem::BOUND_BOW, caster);
    MagicTarget::Dispel(MagicSystem::BOUND_DAGGER, caster);
    MagicTarget::Dispel(MagicSystem::BOUND_MACE, caster);
    MagicTarget::Dispel(MagicSystem::BOUND_SWORD, caster);
#endif
    SetHorse(apHorse);
    if (pCurrentProcess && pCurrentProcess->GetAnimAction() == ANIM_ACTION_BLOCK)
        Actor::SetBlock(0);
    SetWantWeaponDrawn(0);
    apHorse->SetRider(this);
    TESPackage* ppack = new TESPackage;
    ppack->SetPackType(PTYPE_MOUNT_HORSE);
    ppack->SetMustReachLocation(false);
    ppack->SetMustComplete(true);
    PackageLocation* ploc = new PackageLocation;
    ploc->SetLocType(PLT_REFERENCE);
    ploc->SetLocReference(apHorse);
    ppack->SetPackageLocation(ploc);
    delete ploc;
    PackageTarget* pnew = new PackageTarget;
    ppack->SetPackageTarget(pnew);
    delete pnew;
    ppack->CalculateProcedureType();
    ppack->GetPackageTarget()->SetTargType(PTT_REFERENCE);
    ppack->GetPackageTarget()->SetTargReference(apHorse);
    if ((SInt32)this->pCurrentProcess->GetProcessLevel() < PROCESS_TYPE_MIDDLE_LOW)
        PutCreatedPackage(ppack, true, true);
    else
        PutCreatedPackage(ppack, false, true);
    NiPoint3* ridePos = (NiPoint3*)pCurrentProcess->GetFurnitureMarker();
    if (ridePos)
        *ridePos = apHorse->GetEntryPoint();
    apHorse->SetScale(GetScale());
    if (!apHorse->IsAnOwner(this, true) && apHorse->GetOwner())
        StealHorseAlarm(apHorse);
    if (this == pPlayer || GetSitSleepState() != SIT_SLEEP_WAITING_FOR_SIT_ANIM)
        return;
    if (apHorse->GetAnimAction() == ANIM_ACTION_WAIT_FOR_SPECIAL_IDLE)
    {
        UInt32 igroup = apHorse->GetCollisionFilter().GetGroup();
        NiNode* pav = (NiNode*)Get3D();
        bhkCharacterController* pcon = GetCharController();
        pcon->SetCollisionGroup(igroup);
        bhkWorld::SetGroup(pav, igroup, true, false);
    }
    pCurrentProcess->AddToProcedureIndexRunning(this, 1);
}
```

#### 2. `src/Oblivion/AI/HighProcess.cpp:8025-8042` & `src/Oblivion/AI/LowProcess.cpp:2318-2344` (Callers without `GetCharController()` check)
```cpp
            if (!this->pRunOncePackage)
            {
                switch (GetSitSleepState())
                {
                case SIT_SLEEP_WANT_TO_STAND:
                case SIT_SLEEP_WANT_TO_WAKE:
                    if (apActor->GetHorse())
                        apActor->InitiateDisMountHorsePackage();
                    else
                        apActor->InitiateGetUpPackage();
                    break;
                case SIT_SLEEP_WANT_TO_SIT:
                case SIT_SLEEP_WAITING_FOR_SIT_ANIM:
                    if (apActor->GetHorse())
                        apActor->InitiateMountHorsePackage((Creature*)apActor->GetHorse());
                    break;
                }
            }
```
```cpp
    if (apActor->GetHorse() && apActor->Get3D() && apActor->GetHorse()->Get3D())
    {
        apActor->GetHorse()->StopCombat(0);
        apActor->GetHorse()->InitiateDoNothingPackage();
        apActor->InitiateMountHorsePackage((Creature*)apActor->GetHorse());
        state1 = true;
    }
    return state1;
}
...
bool LowProcess::EvaluateReferenceforHorse(TESObjectREFR* apRef, intptr_t aiFilterData)
{
    if (!apRef || apRef->GetDelete() || apRef->GetTemporary() || apRef->GetDisabled())
        return false;
    Actor* actor = (Actor*)aiFilterData;
    if (!actor)
        return false;
    if (apRef->IsHorse() && !apRef->IsDead(false) && !((Actor*)apRef)->GetRider() && apRef->IsAnOwner(actor, true))
    {
        actor->InitiateMountHorsePackage((Creature*)apRef);
        return true;
    }
    return false;
}
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Caller 1 | `HighProcess.cpp:8037-8039` | `NO` | Explicitly enters on `SIT_SLEEP_WAITING_FOR_SIT_ANIM` without verifying `apActor->GetCharController() != nullptr`. |
| Caller 2 | `LowProcess.cpp:2322, 2340` | `NO` | Runs on `LowProcess`/`MiddleLowProcess` (where `GetCharController()` is always `nullptr`) and `MiddleHighProcess`/`HighProcess` without checking `GetCharController()`. |
| Caller 3 | `TESCreature.cpp:1038` | `NO` | Activates horse mount without checking `pactor->GetCharController()` or `pactor->GetCurrentAIProcess()`. |
| Sink (`pcon`) | `Character::InitiateMountHorsePackage` (`Character.cpp:2023-2024`) | `NO` | `pcon->SetCollisionGroup(igroup)` dereferences `GetCharController()` unconditionally (no `if (pcon)` guard). |
| Sink (`pCurrentProcess`) | `Character::InitiateMountHorsePackage` (`Character.cpp:2007, 2011, 2027`) | `NO` | Dereferences `pCurrentProcess` unconditionally despite line `1988` guarding `if (pCurrentProcess && ...)` and `MagicTarget::Dispel` (`:1981-1985`) running immediately prior. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..T3`)
- **T0:** A non-player mounted/mounting NPC (e.g., Imperial Legion Forester) is in `SIT_SLEEP_WAITING_FOR_SIT_ANIM` with its horse in `ANIM_ACTION_WAIT_FOR_SPECIAL_IDLE` while the NPC's `bhkCharacterController` is absent (`LowProcess`/`MiddleLowProcess` via `LowProcess.cpp:2340`, or `HighProcess` after `DetachCharController` / `resurrect` / cell transition before `InitHavok()`).
- **T1:** `HighProcess.cpp:8039` (or `LowProcess.cpp:2322, 2340`) calls `InitiateMountHorsePackage(apHorse)`.
- **T2:** Line `2019` passes (`this != pPlayer && GetSitSleepState() == SIT_SLEEP_WAITING_FOR_SIT_ANIM`), and line `2021` passes (`apHorse->GetAnimAction() == ANIM_ACTION_WAIT_FOR_SPECIAL_IDLE`).
- **T3:** Line `2023` returns `pcon == nullptr` and line `2024` executes `pcon->SetCollisionGroup(igroup)` -> immediate `0xC0000005` null dereference.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `Actor::Resurrect` (`S-128`, `Actor.cpp:10541`), `MobileObject::Move` (`PKT-w81c6a-02`, `MobileObject.cpp:855`), `Actor::MovetoLow` (`S-125`, `MagicTarget::Dispel` nulling `pCurrentProcess` via synchronous `Disable`).
- **Sink Call-Site Siblings:** Notice `Character.cpp:2022` uses `apHorse->GetCollisionFilter().GetGroup()`, which IS null-safe (`MobileObject::GetCollisionFilter` at `MobileObject.cpp:1188-1194` checks `pcon ? ... : CFilter(0)`), contrasting sharply with the unguarded `pcon->SetCollisionGroup(igroup)` two lines later.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- Reaching `Character.cpp:2024` requires a narrow dual state: `this != pPlayer && GetSitSleepState() == SIT_SLEEP_WAITING_FOR_SIT_ANIM` AND `apHorse->GetAnimAction() == ANIM_ACTION_WAIT_FOR_SPECIAL_IDLE` while `GetCharController() == nullptr`. For `LowProcess`/`MiddleLowProcess` actors (`LowProcess.cpp:2340`), `GetAnimAction()` on the horse returns `ANIM_ACTION_NONE` unless the horse itself is in `HighProcess`/`MiddleHighProcess` (e.g., horse across cell boundary in High while rider is in MiddleLow, or rider in High with detached/uninitialized `spCharController` after `resurrect` / `LoadGame`).
- For the `pCurrentProcess` null deref at `:2007`, `MagicTarget::Dispel(BOUND_*, 0)` only dispels bound-weapon effects (`BOUND_AXE..BOUND_SWORD`), not arbitrary `ScriptEffect` spells, so reentrant `Disable` from `:1981-1985` does not fire via `ScriptEffectFinish` (unlike `S-125`), though `TESCreature.cpp:1038` also lacks a `pactor->GetCurrentAIProcess()` guard for a disabled/processless activator.

---

## EVIDENCE_PACKET: PKT-w81c6a-04

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81c6a-04`
- **Merged Stage-1 Leads:** `["w8_1c6_a-L07"]`
- **Playbook Rule & Axes:** `PB-004`, `PB-005` (`BUFFER_ARITHMETIC`)
- **Primary Location & Symbol:** `src/Oblivion/AI/Character.cpp:1183, 1553` (`Character::MurderAlarm`, `Character::PickpocketAlarm`, plus `AttackAlarm:1080,1090`, `MurderAlarm:1191,1200`, `TrespassAlarm:1276`, `StealHorseAlarm:1388`, `StealAlarm:1501`)
- **Impact Class:** `HEAP_STACK_OVERFLOW`
- **`pr_relation`:** `NONE` *(Distinct file/functions from `G-188`/`S-130` in `Actor.cpp` and `S-146` in `PlayerCharacter.cpp`.)*

### Block 2: Defect Claim & Violated Engine Invariant
Formatting arbitrary `TESFullName` strings (`GetFullName()`) into fixed-size stack buffers must use bounded formatting (`_snprintf` + NUL termination) and pass `"%s"` to printf-style sinks. Across six `Character` crime-alarm handlers in `src/Oblivion/AI/Character.cpp`, unbounded `sprintf` writes up to **three** arbitrary `GetFullName()` strings into `char[300]` (`0x12C`) stack buffers — most acutely `MurderAlarm:1183` and `PickpocketAlarm:1553` (which displays the buffer directly via `Interface::CreateMessageMenu`), plus 7 other `char[300]` `sprintf` calls (`:1080, 1090, 1191, 1200, 1276, 1388, 1501`). Long mod/script-supplied actor names (`SetActorFullName` or `.esp` `FULL`, already proven >200 chars in `G-188`) overflow the 300-byte stack buffer, triggering deterministic `/GS` `0xC0000409` termination; additionally, 8 sites pass the formatted buffer directly as the `apFormat` string to `SendProgramFlowMessage(string)` / `Interface::PrintLine(string)` (format-string hazard on `%s`/`%n` in names).

### Block 3: Verbatim Primary & Multi-Hop Code Slices

#### 1. `src/Oblivion/AI/Character.cpp:1076-1093` (`AttackAlarm`)
```cpp
        if (!pcrime->GetRefCount())
        {
            delete pcrime;
            char string[300];
            sprintf(string, "%s attacking %s no one cared", GetFullName(), apRef->GetFullName());
            Interface::PrintLine(string);
        }
        else
            g_processManager.AddtoGlobalCrimeList(pcrime);
    }
    else
    {
        delete pcrime;
        char string[300];
        sprintf(string, "%s got away with attacking %s", GetFullName(), apRef->GetFullName());
        Interface::PrintLine(string);
    }
```

#### 2. `src/Oblivion/AI/Character.cpp:1100-1105` & `1182-1203` (`MurderAlarm`)
```cpp
void Character::MurderAlarm(TESObjectREFR* apRef)
{
    char string[0x12C];
    char buffer2[0x12C];
```
```cpp
            sprintf(string, "%s been Murdered by %s and sent to  %s ", ptargactor->GetFullName(), GetFullName(), pactor->GetFullName());
            SendProgramFlowMessage(string);
        }
        pRefList->RemoveAll();
        delete pRefList;
        if (!pcrime->GetRefCount())
        {
            delete pcrime;
            sprintf(string, "%s  murdering %s no one cared", GetFullName(), apRef->GetFullName());
            Interface::PrintLine(string);
        }
        else
            g_processManager.AddtoGlobalCrimeList(pcrime);
    }
    else
    {
        delete pcrime;
        sprintf(buffer2, "%s got away with murdering %s", GetFullName(), apRef->GetFullName());
        Interface::PrintLine(buffer2);
    }
```

#### 3. `src/Oblivion/AI/Character.cpp:1275-1278` (`TrespassAlarm`), `1387-1390` (`StealHorseAlarm`), `1499-1505` (`StealAlarm`)
```cpp
        sprintf(string, "alarm Trespass sent to  %s ", pactor->GetFullName());
        Interface::PrintLine(string);
```
```cpp
        sprintf(string, "%s got away with stealing horse", GetFullName());
        Interface::PrintLine(string);
```
```cpp
        if (apObj)
            sprintf(string, "%s %s %s", GetFullName(), sGotAwayWithStealing.String(), apObj->GetObjectTypeName());
        else
            string[0] = 0;
        Interface::PrintLine(string);
```

#### 4. `src/Oblivion/AI/Character.cpp:1513-1516` & `1551-1556` (`PickpocketAlarm`)
```cpp
void Character::PickpocketAlarm(TESObjectREFR* apRef, TESBoundObject* apObj, SInt32 ainumb)
{
    char buffer[0x12C];
```
```cpp
    if (IsPartofEvilFaction() && !apRef->IsPartofEvilFaction())
    {
        sprintf(buffer, "%s  tried to pickpocket %s and %s did not care", pPlayer->GetFullName(), (pcrime->GetCrimeTarget())->GetFullName(), apRef->GetFullName());
        Interface::CreateMessageMenu(buffer, 0, 1, sOk.uValue.str, 0);
    }
```

#### 5. `src/Oblivion/Misc/SceneGraph.cpp:305-315` & `src/Oblivion/Interface/Interface.cpp:2015-2041` (Both active on Windows x64, and format-string sinks)
```cpp
#ifndef XENON // the Xbox build compiles these messages out
void SendProgramFlowMessage(const char* apFormat, ...)
{
    va_list args;
    va_start(args, apFormat);
    MessageHandler::VSend(M_PROGRAMFLOW, apFormat, args);
    va_end(args);
}
#endif
```
```cpp
void Interface::PrintLine(const char* apString, ...)
{
#ifdef VIBLIVION_OBSE
    if (OBSEHooks::QConsoleOutputSuppressed())  // OBSE's ToggleConsoleOutput
        return;
#endif
#ifdef VIBLIVION
    {
        va_list kArgs;
        va_start(kArgs, apString);
        FpsUnlock::HarnessConsoleLine(apString, kArgs);  // bHarnessConsoleLog: console output to Harness.log
        va_end(kArgs);
    }
#endif
#ifdef XENON
    // Xbox: console output is compiled out; the function is an empty stub.
#else
    if (InterfaceManager::Instance(false, true) && InterfaceManager::Instance(false, true)->GetCursor())
    {
        if (MenuConsole::Instance(true)->IsVisible() || CombatController::GetShowVerboseMessages() || Repro::bActive)
        {
            va_list args;
            va_start(args, apString);
            MenuConsole::Instance(true)->PrintLine(apString, args);
            va_end(args);
        }
    }
#endif
}
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Stack Overflow Sink (3 names) | `Character::MurderAlarm` (`Character.cpp:1183`) | `NO` | Unbounded `sprintf` of 3 `GetFullName()` strings + 31 chars into `char string[300]`. |
| Stack Overflow Sink (3 names) | `Character::PickpocketAlarm` (`Character.cpp:1553`) | `NO` | Unbounded `sprintf` of 3 `GetFullName()` strings + 44 chars into `char buffer[300]`, passed to `Interface::CreateMessageMenu`. |
| Stack Overflow Sinks (1–2 names) | `Character.cpp:1080, 1090, 1191, 1200, 1276, 1388, 1501` | `NO` | Unbounded `sprintf` of `GetFullName()` strings into `char[300]` stack buffers. |
| Format-String Sinks | `Character.cpp:1081, 1091, 1184, 1192, 1201, 1277, 1389, 1504` | `NO` | Passes `string` (containing actor names) as `apFormat` to variadic `SendProgramFlowMessage(string)` / `Interface::PrintLine(string)`. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..T3`)
- **T0:** Load a minimal `.esp` defining a playable-race NPC with a 200-character `FULL` name (or rename two NPCs/player via `SetActorFullName` / `SetName` in console/script, as proven in `G-188`, where 200+ char names are stored verbatim in `TESFullName`).
- **T1:** Attack or murder the NPC in view of a witness (or with no witnesses), invoking `Character::AttackAlarm` (`:1080, 1090`) or `Character::MurderAlarm` (`:1183, 1191, 1200`).
- **T2:** `sprintf(string, ...)` writes `>= 320` bytes into the 300-byte stack array `char string[0x12C]`, overwriting the MSVC `/GS` security cookie and saved return frame.
- **T3:** On function return, `__security_check_cookie` terminates `Oblivion64.exe` with `0xC0000409` (`STATUS_STACK_BUFFER_OVERRUN`). (Likewise in `PickpocketAlarm:1553` when an evil-faction thief fails to pickpocket a non-evil NPC whose name + player name exceeds 255 combined bytes.)

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:**
  - `HighProcess.cpp:9749-9751`: `char string[300]; sprintf(string, "%s wants to talk to  %s ", apActor->GetFullName(), ptalkactor->GetFullName()); Interface::PrintLine(string);` (same pattern in `w8_1c4_hpb`!).
  - `TESNPC.cpp:1387`: `sprintf(text, "%s %s", GetFullName(), ...)` (yield message).
  - `G-188` (`S-130`, `Actor.cpp` `char[200]` `sprintf` stack overflow — already runtime-confirmed `0xC0000409` via `SetActorFullName`).
  - `S-146` (`PlayerCharacter.cpp` `sprintf` stack overflows).
- **Sink Call-Site Siblings:** All 9 `sprintf` calls in `Character.cpp:1080, 1090, 1183, 1191, 1200, 1276, 1388, 1501, 1553` share the same root cause and should be fixed together with `_snprintf_s` / `"%s"`.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- Vanilla base-game NPC names are short (<40 bytes), so hitting >300 bytes requires either a mod `.esp` `FULL` subrecord, `SetActorFullName` (console/script — zero-mod standalone repro if `SetActorFullName` accepts a long `TESForm` name from an `.esp` or OBSE `SetName`), or a long player name. Note that `G-188` (`S-130`) already established that `SetActorFullName` + long `.esp` `FULL` names trigger `0xC0000409` in `Oblivion64.exe` (and `MurderAlarm:1183` / `PickpocketAlarm:1553` concatenate 3 full names, so even 95-byte names suffice!).
- Also note the secondary format-string issue (`PrintLine(string)` / `SendProgramFlowMessage(string)`) only triggers if an actor's name contains `%` specifiers and console/verbose/harness/program-flow logging is active.

---

## EVIDENCE_PACKET: PKT-w81c6a-05

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81c6a-05`
- **Merged Stage-1 Leads:** `["w8_1c6_a-L08", "w8_1c6_a-L09"]`
- **Playbook Rule & Axes:** `PB-012`, `PB-003` (`RAW_PTR_LIFETIME`, `SAVELOAD_SYMMETRY`)
- **Primary Location & Symbol:** `src/Oblivion/AI/Character.cpp:1606-1701` (`Character::EndDialogue`)
- **Impact Class:** `NULL_DEREF_CRASH`
- **`pr_relation`:** `NONE` *(Untouched by all open PRs and absent from `G-154..G-189` / `S-1..S-151`.)*

### Block 2: Defect Claim & Violated Engine Invariant
`Character::EndDialogue` tears down a shared `DialoguePackage` between two actors (`pconact` = conversation starter, `ptaract` = conversation target) and must (a) null-check both participant `Actor*` pointers and their `GetCurrentAIProcess()` pointers (since `DialoguePackage::InitLoadGame` resolves `pActor`/`pTargetActor` via `TESForm::GetFormByNumericID`, which returns `nullptr` on missing `.esp` plugins), and (b) restore each participant's interrupted `ExtraPackage` from that participant's own `ExtraDataList`. Instead:
1. **Null-deref crash (`:1628-1687`):** After treating `pconact` and `ptaract` as nullable at `:1628-1632` (while still dereferencing `->GetCurrentAIProcess()` without checking non-null at `:1629, 1631, 1634, 1635, 1638, 1639`), lines `1641, 1644, 1647, 1649, 1651-1656, 1667-1677` unconditionally dereference both `pconact` and `ptaract` and `pconact->GetCurrentAIProcess()`, causing an immediate `0xC0000005` when either actor fails to resolve in `DialoguePackage::InitLoadGame` (dropped `.esp`) or has a null `pCurrentProcess`.
2. **Cross-actor `this->m_Extra` package corruption (`:1654-1688`):** When restoring `pconact`'s saved `ExtraPackage`, lines `1659-1661` read `target`, `complete`, and `activate` from **`this->m_Extra`** instead of `pconact->GetExtra()` (and line `1657` calls `this->AddChangeFlagsForPackage`); when restoring `ptaract`, lines `1685-1686` read `complete` and `activate` from **`this->m_Extra`** AFTER line `1662` already deleted `this->m_Extra`'s `ExtraPackage` (when `this == pconact`) or from `this == ptaract` (corrupting `pconact`'s restored target pointer with `ptaract`'s target!).

### Block 3: Verbatim Primary & Multi-Hop Code Slices

#### 1. `src/Oblivion/AI/Character.cpp:1606-1701` (`Character::EndDialogue`)
```cpp
void Character::EndDialogue()
{
    if (!pCurrentProcess || pSaveLoadGame->GetLoading())
        return;
    TESPackage* package = this->pCurrentProcess->pCurrentPackage;
    if (!package || package->GetPackType() != 0x12)
    {
        TESObjectREFR* pdialogHeadTarget = pCurrentProcess->GetCurrentHeadTrackTarget(BaseProcess::HEAD_TRACK_TYPE_DIALOG);
        pCurrentProcess->ClearDialogHeadTrackTarget();
        pCurrentProcess->SetDefaultHeadTrackTarget(pdialogHeadTarget);
        fUpdateTargetTimer = 1.0f;
        return;
    }
    DialoguePackage* pdpack = dynamic_cast<DialoguePackage*>(package);
    if (!pdpack)
        return;
    if (pdpack->phandle)
        pdpack->DeleteSoundHandle();
    Actor* pconact = pdpack->GetActorStartedConversation();
    Actor* ptaract = pdpack->GetTargetOfConversation();
    g_processManager.LipBackgroundManager.CancelLipFile(pconact);
    g_processManager.LipBackgroundManager.CancelLipFile(ptaract);
    if (pconact)
        pconact->GetCurrentAIProcess()->ClearDialogHeadTrackTarget();
    if (ptaract)
        ptaract->GetCurrentAIProcess()->ClearDialogHeadTrackTarget();
    if (pconact && ptaract)
    {
        pconact->GetCurrentAIProcess()->SetDefaultHeadTrackTarget(ptaract);
        ptaract->GetCurrentAIProcess()->SetDefaultHeadTrackTarget(pconact);
        pconact->fUpdateTargetTimer = 1.0f;
        ptaract->fUpdateTargetTimer = 1.0f;
        pconact->GetCurrentAIProcess()->SetLipFileFailed(0);
        ptaract->GetCurrentAIProcess()->SetLipFileFailed(0);
    }
    Animation* panim = pconact->GetAnimation();
    if (panim)
        panim->SpecialIdleFree(1, 0);
    panim = ptaract->GetAnimation();
    if (panim)
        panim->SpecialIdleFree(1, 0);
    if (pconact->GetCurrentAIProcess())
        pconact->GetCurrentAIProcess()->SetLastSpeakingEmotion(DE_NEUTRAL);
    if (ptaract->GetCurrentAIProcess())
        ptaract->GetCurrentAIProcess()->SetLastSpeakingEmotion(DE_NEUTRAL);
    ptaract->GetCurrentPackage();
    pconact->GetCurrentPackage();
    pconact->RemoveChange(CHANGE_ACTOR_NONSAVED_PACKAGE | CHANGE_ACTOR_INTERRUPT_PACKAGE);
    if (pconact->GetExtra()->GetPackageExtra())
    {
        pconact->GetCurrentAIProcess()->pCurrentPackage = pconact->GetExtra()->GetPackageExtra();
        AddChangeFlagsForPackage(pconact->GetCurrentAIProcess()->pCurrentPackage);
        pconact->GetCurrentAIProcess()->iCurrentProcedureIndex = pconact->GetExtra()->GetPackageExtraIndex();
        pconact->GetCurrentAIProcess()->SetTarget(this->m_Extra.GetPackageExtraTarget());
        pconact->SetActionComplete(m_Extra.GetPackageExtraComplete());
        pconact->GetCurrentAIProcess()->SetTargetActivated(m_Extra.GetPackageExtraActivate());
        pconact->GetExtra()->RemovePackageExtra();
        if (!pDataHandler->GetClearingData())
            pconact->GetCurrentAIProcess()->CheckforNewPackage(pconact, 1);
    }
    else
    {
        pconact->GetCurrentAIProcess()->pCurrentPackage = 0;
        pconact->GetCurrentAIProcess()->iCurrentProcedureIndex = 0;
        pconact->GetCurrentAIProcess()->SetTarget(0);
        pconact->SetActionComplete(0);
        pconact->GetCurrentAIProcess()->SetTargetActivated(0);
        if (!pDataHandler->GetClearingData())
            pconact->GetCurrentAIProcess()->CheckforNewPackage(pconact, 1);
    }
    if (ptaract->IsinDialogue())
    {
        ptaract->RemoveChange(CHANGE_ACTOR_NONSAVED_PACKAGE | CHANGE_ACTOR_INTERRUPT_PACKAGE);
        if (ptaract->GetExtra()->GetPackageExtra())
        {
            ptaract->GetCurrentAIProcess()->pCurrentPackage = ptaract->GetExtra()->GetPackageExtra();
            AddChangeFlagsForPackage(ptaract->GetCurrentAIProcess()->pCurrentPackage);
            ptaract->GetCurrentAIProcess()->iCurrentProcedureIndex = ptaract->GetExtra()->GetPackageExtraIndex();
            ptaract->GetCurrentAIProcess()->SetTarget(ptaract->GetExtra()->GetPackageExtraTarget());
            ptaract->SetActionComplete(m_Extra.GetPackageExtraComplete());
            ptaract->GetCurrentAIProcess()->SetTargetActivated(m_Extra.GetPackageExtraActivate());
            ptaract->GetExtra()->RemovePackageExtra();
        }
        else if (ptaract->GetCurrentAIProcess())
        {
            ptaract->GetCurrentAIProcess()->pCurrentPackage = 0;
            ptaract->GetCurrentAIProcess()->iCurrentProcedureIndex = 0;
            ptaract->GetCurrentAIProcess()->SetTarget(0);
            ptaract->SetActionComplete(0);
            ptaract->GetCurrentAIProcess()->SetTargetActivated(0);
        }
        if (ptaract->GetCurrentAIProcess() && !pDataHandler->GetClearingData())
            ptaract->GetCurrentAIProcess()->CheckforNewPackage(ptaract, 1);
    }
    if (pSaveLoadGame->GetLoading())
        pSaveLoadGame->DeleteForm(pdpack);
    else
        delete pdpack;
}
```

#### 2. `src/Oblivion/AI/DialoguePackage.cpp:238-249` (Nulls `pActor` / `pTargetActor` on missing `.esp` load)
```cpp
void DialoguePackage::InitLoadGame()
{
    TESPackage::InitLoadGame();
    UInt32 id1 = (UInt32)(uintptr_t)pTalkingActor;
    pTalkingActor = dynamic_cast<Actor*>(TESForm::GetFormByNumericID(id1));
    UInt32 id2 = (UInt32)(uintptr_t)pActor;
    pActor = dynamic_cast<Actor*>(TESForm::GetFormByNumericID(id2));
    UInt32 id3 = (UInt32)(uintptr_t)pTargetActor;
    pTargetActor = dynamic_cast<Actor*>(TESForm::GetFormByNumericID(id3));
```

#### 3. `src/Oblivion/AI/MiddleHighProcess.cpp:1195-1216` & `src/Oblivion/AI/ProcessLists.cpp:739-751` (Callers invoking `EndDialogue()` on either `pconact` or `ptaract`)
```cpp
void MiddleHighProcess::ProcessDialogue(Actor* apActor)
{
    DialoguePackage* pdpack = (DialoguePackage*)GetPackageThatIsRunning();
    Actor* ptargetcon = pdpack->GetTargetOfConversation();
    Actor* pconact = pdpack->GetActorStartedConversation();
    if (apActor == pconact)
        pconact = ptargetcon;
    if (pdpack->flistentimer > 0.0f)
    {
        pdpack->flistentimer -= appTimer.GetSeconds();
        return;
    }
    if (GetCurrentActionComplete())
    {
        apActor->EndDialogue();
        if (pconact->GetCurrentPackage() == apActor->GetCurrentPackage())
            pconact->EndDialogue();
        SetCurrentActionComplete(0);
        return;
    }
    pdpack->Speak(0);
}
```
```cpp
void ProcessLists::StopAllActorsInDialog()
{
    BSSimpleList<MobileObject*>* plist = GetReferenceProcessList(PROCESS_TYPE_HIGH)->GetHead();
    while (plist && plist->GetItem())
    {
        Actor* pactor = 0;
        if (plist->m_item->IsActor())
            pactor = (Actor*)plist->m_item;
        plist = plist->m_pkNext;
        if (pactor && pactor->IsinDialogue() && pactor->GetCurrentTarget() != pPlayer)
            pactor->EndDialogue();
    }
}
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Null Producer | `DialoguePackage::InitLoadGame` (`DialoguePackage.cpp:243-247`) | `NO` | Sets `pActor = nullptr` or `pTargetActor = nullptr` when one conversation participant's `.esp` plugin is removed; leaves `DialoguePackage` active on the surviving actor's `pCurrentProcess`. |
| Callers | `MiddleHighProcess::ProcessDialogue:1209`, `ProcessLists::StopAllActorsInDialog:749`, `ProcessLists::ReferDestructorNullOut:3564`, `Character::~Character:367`, `HighProcess.cpp:2854, 7277, 7367, 8087` | `NO` | Can invoke `EndDialogue()` on either `pconact` OR `ptaract` (whichever is processed/interrupted first). |
| Null Deref Sinks | `Character::EndDialogue` (`Character.cpp:1629, 1631, 1634-1639, 1641, 1644, 1647, 1649, 1651-1677`) | `NO` | Dereferences null `pconact`/`ptaract` (at `:1641, 1644, 1647, 1649, ...`) and null `GetCurrentAIProcess()` (at `:1629, 1631, 1656, 1667`). |
| Cross-Actor Corruption | `Character::EndDialogue` (`Character.cpp:1657, 1659-1661, 1682, 1685-1686`) | `NO` | Reads `this->m_Extra` instead of `pconact->GetExtra()` / `ptaract->GetExtra()` (and after `:1662` already removed `this->m_Extra`'s `ExtraPackage` when `this == pconact`). |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..T4`)
- **Path A (Null-deref crash on dropped `.esp` save load):**
  - **T0:** Load a minimal `.esp` placing an NPC `ModNPC` next to a vanilla NPC `VanillaNPC`. Start a conversation between them (`ModNPC.StartConversation VanillaNPC` or radiant AI conversation); both hold the shared `DialoguePackage*` (`pActor = ModNPC`, `pTargetActor = VanillaNPC`).
  - **T1:** Run `save diag_esp` while the conversation is active, exit, uncheck the `.esp`, and load `diag_esp`.
  - **T2:** `DialoguePackage::InitLoadGame` (`DialoguePackage.cpp:245`) resolves `ModNPC` to `nullptr`, setting `pdpack->pActor = nullptr` while `VanillaNPC->pCurrentProcess->pCurrentPackage == pdpack`.
  - **T3:** On the first post-load AI tick or cell change/attack/stop-dialogue (`MiddleHighProcess::ProcessDialogue:1209`, `StopAllActorsInDialog:749`, etc.), `VanillaNPC->EndDialogue()` runs with `pconact == nullptr`.
  - **T4:** Line `1628` skips `if (pconact)`, then line `1641` executes `pconact->GetAnimation()` on `nullptr` -> immediate `0xC0000005` crash.
- **Path B (Cross-actor `ExtraPackage` target corruption in vanilla NPC-to-NPC dialogue):**
  - **T0:** Vanilla NPC A (running a package targeting Ref X) initiates dialogue with Vanilla NPC B (running a package targeting Ref Y, or no target). Both save their interrupted packages into their respective `m_Extra` (`Character.cpp:931`, `HighProcess.cpp:5412`, `TESNPC.cpp:1336`).
  - **T1:** Dialogue ends via `B->EndDialogue()` (e.g., `B` is processed first in `ProcessLists::StopAllActorsInDialog:749` or `MiddleHighProcess::ProcessDialogue:1209`).
  - **T2:** At `Character.cpp:1659`, `pconact` (A) receives `this->m_Extra.GetPackageExtraTarget()` (B's target Y or `nullptr` instead of A's target X), corrupting A's resumed package target and flags. Conversely, when `A->EndDialogue()` runs, line `1662` removes `A->m_Extra`'s `ExtraPackage` before lines `1685-1686` read `A->m_Extra` for `B`, silently zeroing `B`'s restored `ActionComplete` and `TargetActivated` flags.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `MiddleHighProcess::ProcessDialogue` (`MiddleHighProcess.cpp:1210`) also dereferences `pconact->GetCurrentPackage()` without null-checking `pconact` right after `apActor->EndDialogue()` (which also freed `pdpack`!). Audit `MiddleHighProcess.cpp:1195-1216` in `w8_1c5_mh`.
- **Sink Call-Site Siblings:** Notice `Character::EndDialogue:1689` guards `else if (ptaract->GetCurrentAIProcess())`, proving `EndDialogue`'s own author knew `GetCurrentAIProcess()` could be null — yet omitted the same guard at `:1629, 1631, 1634, 1635, 1638, 1639, 1656-1676, 1681-1686`.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- For Path A, the dropped-`.esp` path (`DialoguePackage::InitLoadGame` nulling `pActor` or `pTargetActor`) is deterministic, though note that `MiddleHighProcess::ProcessDialogue:1215` calls `pdpack->Speak(0)` first if `GetCurrentActionComplete()` is false (which may also fault on null `pActor`/`pTargetActor` before reaching `EndDialogue`, whereas `ProcessLists::StopAllActorsInDialog` / `Actor::StartCombat` / `Character::~Character` / `HighProcess::Update` hit `Character::EndDialogue:1641` directly!).
- For Path B (`this->m_Extra` cross-corruption), `pconact->GetCurrentAIProcess()->CheckforNewPackage(pconact, 1)` at `:1664` may re-evaluate `pconact`'s package if conditions changed, but when the restored package remains current (`CheckforNewPackage` keeps it), the overwritten target (`this->m_Extra.GetPackageExtraTarget()`) and cleared `ActionComplete`/`TargetActivated` flags persist directly in `pconact`/`ptaract`'s live AI process.
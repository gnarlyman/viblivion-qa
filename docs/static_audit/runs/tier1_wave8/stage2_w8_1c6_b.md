### Part 1: Disposition Summary (`stage2_decisions.json`)

```json
{
  "cluster_id": "w81c6b",
  "killed_leads": [
    {
      "lead_id": "w8_1c6_b-L01",
      "status": "KILLED_STAGE2",
      "reason": "GUARD_PROVEN",
      "fp_filter_id": "FP-CANDIDATE: BSSimpleList::Remove only shift-copies via RemoveHead when removing the head node; non-head removal deletes node itself without invalidating pre-fetched m_pkNext",
      "dormant_shunt": false,
      "kill_proof": "src/Oblivion/AI/ModifierList.cpp:854-877 — BSSimpleList<T>::Remove(T item) calls RemoveHead() only when (node == this); for non-head nodes it executes prev->m_pkNext = node->m_pkNext; delete node;, leaving pre-fetched plist = plist->m_pkNext valid. In AllSpectatorEvents::IsEventinSpectatorList (SpectatorPackage.cpp:778-785), the head case is explicitly reloaded via if (bHead) plist = pEvents;, and AddEvent callers (HighProcess.cpp:10802, MiddleHighProcess.cpp:2272) only add fresh allocations (no duplicate SpectatorEvent* entries)."
    },
    {
      "lead_id": "w8_1c6_b-L02",
      "status": "KILLED_STAGE2",
      "reason": "GUARD_PROVEN",
      "fp_filter_id": "FP-004",
      "dormant_shunt": false,
      "kill_proof": "src/TESShared/TESObjectREFR.cpp:4266-4287 — GetDistanceFromReference explicitly guards if (apRef) at line 4269 and safely returns g_fFloatMax when GetClosesActor returns 0. src/Oblivion/AI/Actor.cpp:8250-8264 — Actor::IsFleeing(true) returns true only when GetCurrentAIProcess() != 0, GetPackageThatIsRunning() != 0, and GetPackType() == 0x10 (PTYPE_FLEE), which is set solely by FleePackage::FleePackage (FleePackage.cpp:45)."
    },
    {
      "lead_id": "w8_1c6_b-L03",
      "status": "KILLED_STAGE2",
      "reason": "FP_MATCH",
      "fp_filter_id": "FP-002",
      "dormant_shunt": false,
      "kill_proof": "Single-thread-only container: BSDoorHavokController::AttachController (PathAvoider.cpp:675), ReenableDoors (ProcessLists.cpp:599 via Main.cpp:2938 / TES.cpp:3345), ReleaseDoor (TESObjectREFR.cpp:3214), and scenegraph NiAVObject::Update(..., true) (Main.cpp:3215, 4271, 5177) all execute strictly on the Main Thread (BackgroundCloneThread never updates world-attached doors with bUpdateControllers=true). TESObjectREFR::InitHavok() (TESObjectREFR.cpp:3131-3192) does not re-enter ReleaseDoor, ReenableDoors, or AttachController."
    },
    {
      "lead_id": "w8_1c6_b-L08",
      "status": "KILLED_STAGE2",
      "reason": "GUARD_PROVEN",
      "fp_filter_id": "FP-004",
      "dormant_shunt": false,
      "kill_proof": "src/TESShared/TESObjectREFR.cpp:3208-3214 — TESObjectREFR::~TESObjectREFR() unconditionally calls BSDoorHavokController::ReleaseDoor(this) for every non-FORM_Temporary reference (including 0xFFxxxxxx dynamic refs). For unloaded/detached plugin doors still allocated in memory, TESObjectREFR::InitHavok() (TESObjectREFR.cpp:3133-3140) returns immediately if (!proot) or (!pParentCell->GetAttached() && pParentCell->GetState() != 5)."
    },
    {
      "lead_id": "w8_1c6_b-L09",
      "status": "KILLED_STAGE2",
      "reason": "GUARD_PROVEN",
      "fp_filter_id": "FP-004",
      "dormant_shunt": false,
      "kill_proof": "src/Oblivion/AI/ArrowProjectile.cpp:1106-1111, 1478; MobileObject.cpp:237, 615-626; MiddleHighProcess.cpp:5409; bhkCharacterController.cpp:1663-1676, 2408-2428 — bhkCharacterListenerArrow is owned solely by MiddleHighProcess::spCharController. Teardown/state transitions invoke DetachCharController() -> SetWorld(0) (removing spShapePhantom/spAvoidBox under MarkForWrite), MiddleHighProcess::~MiddleHighProcess releases spCharController = 0, and ~bhkCharacterController removes the proxy listener under MarkForWrite before destruction."
    },
    {
      "lead_id": "w8_1c6_b-L10",
      "status": "KILLED_STAGE2",
      "reason": "GUARD_PROVEN",
      "fp_filter_id": "FP-004",
      "dormant_shunt": true,
      "kill_proof": "src/Oblivion/AI/HighProcess.cpp:11069 — sole runtime constructor call passes new TrespassPackage(pTarget, (TESForm*)pcell->GetOwner(), pcell, uiPublic). Both pObjectOwned (TESObjectCELL*) and pOwner (cell owner TESNPC*/TESFaction*) are persistent plugin forms owned by TESDataHandler for the entire session, never 0xFFxxxxxx cell-temp references."
    },
    {
      "lead_id": "w8_1c6_b-L12",
      "status": "KILLED_STAGE2",
      "reason": "GUARD_PROVEN",
      "fp_filter_id": "FP-004",
      "dormant_shunt": true,
      "kill_proof": "src/TESShared/TESSaveLoadGame.cpp:7413, 7605 — TESSaveLoadGame::LoadGlobalData is the sole caller of SpectatorEventsRunning.LoadGame() (:7605) and unconditionally calls SpectatorEventsRunning.RemoveAllSpectatorEvents() (:7413) while SetLoadingGlobalData(true) is set (also cleared in RevertGlobalData:3243 and Main.cpp:5325, 6145)."
    },
    {
      "lead_id": "w8_1c6_b-L13",
      "status": "KILLED_STAGE2",
      "reason": "FP_MATCH",
      "fp_filter_id": "FP-011",
      "dormant_shunt": false,
      "kill_proof": "src/Oblivion/Dialogue/DialogueItem.h:24-76 & DialogueItem.cpp:295-305 — DialogueItem is non-polymorphic with lResponses at offset 0x00, and SetCurrentResponse is non-virtual with loop init plist = &lResponses; plist && (!plist->IsEmpty()). On Windows MSVC x64, calling with pCurrentItem == nullptr evaluates plist == nullptr and returns safely without dereference (latent standard C++ UB hygiene only)."
    },
    {
      "lead_id": "w8_1c6_b-L15",
      "status": "KILLED_STAGE2",
      "reason": "GUARD_PROVEN",
      "fp_filter_id": "FP-CANDIDATE: Base class defines matching aligned operator delete and virtual destructor",
      "dormant_shunt": false,
      "kill_proof": "src/BSHavok/bhkCharacterController.h:401-416, 438 & bhkCharacterListener.h:222-230 — bhkCharacterController defines the identical 16-byte-aligned operator new/delete ((UInt8*)Ptr - ((UInt8*)Ptr)[-1]) and virtual ~bhkCharacterController(), and bhkCharacterListener defines the identical aligned operator delete."
    }
  ],
  "survived_packets": [
    "PKT-w81c6b-01",
    "PKT-w81c6b-02",
    "PKT-w81c6b-03",
    "PKT-w81c6b-04",
    "PKT-w81c6b-05"
  ]
}
```

---

### Part 2: Self-Contained 7-Block Evidence Packets

## EVIDENCE_PACKET: PKT-w81c6b-01

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81c6b-01`
- **Merged Stage-1 Leads:** `["w8_1c6_b-L04"]`
- **Playbook Rule & Axes:** `PB-001`, `PB-002` (`RAW_PTR_LIFETIME`, `TEARDOWN_ORDER`, `SAVELOAD_SYMMETRY`)
- **Primary Location & Symbol:** `src/Oblivion/AI/ProcessLists.cpp:1215-1247` (`ProcessLists::NullOutActorInCrimeList`), `src/Oblivion/AI/ProcessLists.cpp:1949-1966` (`ProcessLists::NullOutReferenceInCrimeList`), `src/Oblivion/AI/AlarmPackage.h:94-104` (`Crime`)
- **Impact Class:** `UAF_CRASH` / `SAVE_CORRUPTION`
- **`pr_relation`:** `NONE` *(Not tracked in `G-154..G-189` or `S-1..S-151`; no open PR touches `AlarmPackage.cpp` or `ProcessLists` crime scrubbers.)*

### Block 2: Defect Claim & Violated Engine Invariant
`Crime` objects in `g_processManager.GlobalCrimeListArray[0..5]` store raw non-refcounted pointers (`pcrimetarget`, `pcriminal`, `pObjectStolen`, `pOwnership`, and `pActorsknowofCrime` list entries) that must be removed or nulled before any referenced `Actor`/`TESObjectREFR`/`TESForm` is freed. Three concrete scrub defects leave dangling pointers in live `Crime` records:
1. In `ProcessLists::NullOutActorInCrimeList` (`ProcessLists.cpp:1215-1247`), the v1.2 `#else` branch executes `i = 0; break;` after deleting the first matching `Crime`; when `i == 0` (`CRIME_TYPE_STEAL`), the outer `for (SInt32 i = 0; i < 6; i++)` increments `i` to `1`, **permanently aborting bucket 0** and skipping all remaining `CRIME_TYPE_STEAL` crimes (both matching `pcriminal`/`pcrimetarget` crimes and witness `RemoveActorKnowList` removals).
2. In `ProcessLists::NullOutReferenceInCrimeList` (`ProcessLists.cpp:1949-1966`), removing a crime shifts the next item into head (`plist`) and sets `pHead = plist;`, whereupon the `for`-loop post-statement immediately executes `pHead = pHead->m_pkNext`, **skipping the new head crime** and leaving its `pcrimetarget` dangling.
3. Neither scrubber (nor `TESForm::~TESForm`) ever scrubs `Crime::pObjectStolen` or `Crime::pOwnership` when dynamic `0xFFxxxxxx` created items/actor bases are deleted. Subsequent `Crime::SaveGame` (`AlarmPackage.cpp:344-366`) or `Crime::ModActorKnowListDispositionBack` (`:293-308`) dereferences freed memory (`0xC0000005` under `--guard-heap 1`).

### Block 3: Verbatim Primary & Multi-Hop Code Slices

```cpp
// src/Oblivion/AI/AlarmPackage.h:91-106
private:
    SInt32 iRefCount;                   // 00. Name src: OR PDB
    TESPackage::CRIME_TYPE ecrime;                    // 04. Name src: OR PDB
    TESObjectREFR* pcrimetarget;          // 08. Name src: OR PDB
    Actor* pcriminal;                // 0C. Name src: OR PDB
    bool breported;                     // 10. Name src: OR PDB
    bool bgoldadded;                     // 11. Name src: OR PDB
public:
    UInt8 pad12[2];                 // 12. Name src: inferred
private:
    TESBoundObject* pObjectStolen;                   // 14. Name src: OR PDB
    SInt32 inumberstolen;                   // 18. Name src: OR PDB
    BSSimpleList<Actor*> pActorsknowofCrime; // 1C. Name src: OR PDB
    TESForm* pOwnership;                 // 24. Name src: OR PDB
    SInt32 iCrimeNumber;                      // 28. Name src: OR PDB
    bool bguardrespond;                     // 2C. Name src: OR PDB
```

```cpp
// src/Oblivion/AI/Character.cpp:1417-1421 (CRIME_TYPE_STEAL = 0 creation)
    Crime* pcrime;
    if (apObj)
        pcrime = new Crime(TESPackage::CRIME_TYPE_STEAL, apRef, this, apObj, ainumb, apowner);
    else
        pcrime = new Crime(TESPackage::CRIME_TYPE_STEAL, apRef, this, 0, aiTotal, apowner);
```

```cpp
// src/Oblivion/AI/Actor.cpp:11063-11072 (~Actor teardown)
        bool unloading = pDataHandler->GetClearingData();
        if (!unloading)
        {
            if (pPathBuilder)
                pPathBuilder->RemovePathForActor(this);
            CleanUpOtherMobileObjects(true);
            g_processManager.ReferDestructorNullOut(this);
            SpectatorEventsRunning.RemoveActor(this);
            g_processManager.NullOutActorInCrimeList(this);
```

```cpp
// src/TESShared/TESObjectREFR.cpp:3208-3214 (~TESObjectREFR teardown)
    if (!GetTemporary())
    {
        CleanUpTraps();
#if OBLIVION_VERSION >= OBLIVION_1_2_0214 // 1.2 addition
        g_processManager.NullOutReferenceInCrimeList(this);
#endif
        BSDoorHavokController::ReleaseDoor(this);
```

```cpp
// src/Oblivion/AI/ProcessLists.cpp:1215-1247 (v1.2+ active #else skips rest of bucket 0)
void ProcessLists::NullOutActorInCrimeList(Actor* apActor)
{
    for (SInt32 i = 0; i < 6; i++)
    {
        BSSimpleList<Crime*>* plist = GlobalCrimeListArray[i];
        BSSimpleList<Crime*>* pHead = this->GlobalCrimeListArray[i];
        if (!pHead)
            continue;
        while (pHead->m_pkNext || pHead->m_item)
        {
            Crime* pcrime = pHead->m_item;
            if (pcrime)
            {
                if ((TESObjectREFR*)pcrime->GetCriminal() == apActor || pcrime->GetCrimeTarget() == apActor)
                {
                    plist->Remove(pcrime);
                    delete pcrime;
#if OBLIVION_VERSION < OBLIVION_1_2_0214 // 1.0/1.1: rescan the same list
                    plist = this->GlobalCrimeListArray[i];
                    pHead = plist;
#else
                    i = 0;
                    break;
#endif
                }
#if OBLIVION_VERSION < OBLIVION_1_2_0214
                else
#endif
                pcrime->RemoveActorKnowList(apActor);
            }
            pHead = pHead->m_pkNext;
            if (!pHead)
                break;
        }
    }
}
```

```cpp
// src/Oblivion/AI/ProcessLists.cpp:1949-1966 (for-loop post-inc skips shifted head crime)
void ProcessLists::NullOutReferenceInCrimeList(TESObjectREFR* apRef)
{
    for (SInt32 i = 0; i < 6; i++)
    {
        BSSimpleList<Crime*>* plist = GlobalCrimeListArray[i];
        for (BSSimpleList<Crime*>* pHead = this->GlobalCrimeListArray[i]; pHead && !pHead->IsEmpty(); pHead = pHead->m_pkNext)
        {
            Crime* pcrime = pHead->m_item;
            if (pcrime && pcrime->GetCrimeTarget() == apRef)
            {
                plist->Remove(pcrime);
                delete pcrime;
                plist = GlobalCrimeListArray[i];
                pHead = plist;
            }
        }
    }
}
```

```cpp
// src/Oblivion/AI/AlarmPackage.cpp:293-308, 344-369 (UAF dereference sinks)
void Crime::ModActorKnowListDispositionBack()
{
    for (BSSimpleList<Actor*>* plist = &pActorsknowofCrime; plist; plist = plist->m_pkNext)
    {
        if (!plist->GetItem())
            break;
        Actor* pactor = plist->m_item;
        if (!pactor->IsActoraGuard())
        {
            float fmodamount = (float)GetDispositionModforCrime(pactor, 0);
            if (pactor == pcrimetarget)
                fmodamount = fmodamount + fmodamount;
            pactor->ModifyDispositionTowardActor(pcriminal, fmodamount * -1.0f);
        }
    }
}
// ...
    UInt32 icrimetargetID = 0;
    if (pcrimetarget)
        icrimetargetID = this->pcrimetarget->GetFormID();
    pSaveLoadGame->SaveNumericID(&icrimetargetID, 4);
    UInt32 icriminalID = 0;
    if (pcriminal)
        icriminalID = this->pcriminal->GetFormID();
    pSaveLoadGame->SaveNumericID(&icriminalID, 4);
    UInt32 iobjectStolenID = 0;
    if (pObjectStolen)
        iobjectStolenID = ((TESForm*)this->pObjectStolen)->GetFormID();
    pSaveLoadGame->SaveNumericID(&iobjectStolenID, 4);
    UInt32 iownershipID = 0;
    if (pOwnership)
        iownershipID = this->pOwnership->GetFormID();
    pSaveLoadGame->SaveNumericID(&iownershipID, 4);
    UInt16 icount = 0;
    UInt16* pcount = (UInt16*)pSaveLoadGame->GetBufferPointer();
    pSaveLoadGame->SaveGameData(&icount, 2);
    for (BSSimpleList<Actor*>* plist = &pActorsknowofCrime; plist; plist = plist->m_pkNext)
    {
        if (plist->IsEmpty())
            break;
        UInt32 iactorID = plist->m_item->GetFormID();
        pSaveLoadGame->SaveNumericID(&iactorID, 4);
        ++icount;
    }
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Sink (Actor dtor) | `Actor::~Actor` (`Actor.cpp:11071`) -> `ProcessLists::NullOutActorInCrimeList` (`ProcessLists.cpp:1215-1247`) | `NO` (broken for `i == 0`) | `i = 0; break;` triggers `i++` -> `i = 1`, abandoning all remaining `CRIME_TYPE_STEAL` crimes (both `pcriminal`/`pcrimetarget` and `pActorsknowofCrime` witnesses). |
| Sink (Ref dtor) | `TESObjectREFR::~TESObjectREFR` (`TESObjectREFR.cpp:3212`) -> `ProcessLists::NullOutReferenceInCrimeList` (`ProcessLists.cpp:1949-1966`) | `NO` (skips shifted head) | After deleting a matching crime, `pHead = plist;` is immediately followed by `pHead = pHead->m_pkNext`, skipping the shifted head crime (`[C1, C2]` -> `C2` unscrubbed). Also ignores `pcriminal`/`pActorsknowofCrime`. |
| Sink (Form dtor) | `TESForm::~TESForm` (`TESForm.cpp:1082`) | `NO` | Never scrubs `Crime::pObjectStolen` or `Crime::pOwnership`. |
| Sink (World clear) | `ProcessLists::Revert` (`ProcessLists.cpp:1291-1296, 3993-3999`) | `YES` | Deletes all crimes in `GlobalCrimeListArray[0..5]` on full revert/load. |
| Caller (Save) | `ProcessLists::SaveGame` -> `Crime::SaveGame` (`AlarmPackage.cpp:344-369`) | `NO` | Dereferences `pcrimetarget`, `pcriminal`, `pObjectStolen`, `pOwnership`, and every `pActorsknowofCrime` entry via `GetFormID()`. |
| Caller (Gameplay) | `Crime::ModActorKnowListDispositionBack` (`AlarmPackage.cpp:293-308`) | `NO` | Virtual calls `IsActoraGuard()` and `ModifyDispositionTowardActor(pcriminal, ...)` on freed witness/criminal `Actor*`. |
| Thread | Main Thread only | `N/A` | All crime list creation, teardown, and save calls run on the Main Thread. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..T5`)
- **T0 (Setup):** In a live game (`Oblivion64.exe --guard-heap 1`), place a non-persistent `0xFFxxxxxx` NPC `A` (or container ref `R`) in an interior/exterior cell and witness/commit two separate `CRIME_TYPE_STEAL` (`0`) crimes involving `A` (e.g., `A` witnesses crime `C1` and is victim/criminal of crime `C2`, or commit 3 thefts targeting `A` / 2 thefts targeting non-actor container ref `R`), populating `GlobalCrimeListArray[0]` with `[C2, C1]` (or `[C3, C2, C1]`).
- **T1 (Eviction trigger):** Leave the cell (or kill `A`) and execute console `pcb` (`UnLoadAllTempData`), freeing `0xFFxxxxxx` `A` (or `R`).
- **T2 (Broken actor scrub):** `Actor::~Actor` (`Actor.cpp:11071`) calls `ProcessLists::NullOutActorInCrimeList(A)` (`ProcessLists.cpp:1215`). At `i = 0`, `C2` matches and is deleted; line 1236 executes `i = 0; break;`; the `for` header increments `i` to `1`. `C1` in `GlobalCrimeListArray[0]` is never checked, keeping `A` in `C1->pActorsknowofCrime` (or `C1->pcriminal`/`pcrimetarget`).
- **T3 (Broken ref scrub):** `TESObjectREFR::~TESObjectREFR` (`TESObjectREFR.cpp:3212`) calls `ProcessLists::NullOutReferenceInCrimeList(R/A)` (`ProcessLists.cpp:1949`). For a witness/criminal `A`, `GetCrimeTarget() == A` does not match at all; for a 2-crime target `[C2, C1]` on `R` (or remaining `[C2, C1]` on `A`), deleting `C2` shifts `C1` into `plist`, sets `pHead = plist`, and `pHead = pHead->m_pkNext` skips `C1`.
- **T4 (Free):** `A`/`R` is freed (`--guard-heap 1` unmaps its page). `C1` remains in `GlobalCrimeListArray[0]` with a dangling raw pointer to `A`/`R`.
- **T5 (Fault):** Execute `save test`. `ProcessLists::SaveGame` -> `Crime::SaveGame()` (`AlarmPackage.cpp:345/349/366`) invokes `GetFormID()` on freed `A`/`R` -> immediate `0xC0000005` UAF crash (or `ModActorKnowListDispositionBack` faults when the crime is paid/cleared).

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `ProcessLists::RemoveAllCrimesforAnActor` (`ProcessLists.cpp:2179-2198`) uses `while` + `pitem = pGlobalCrimeList;` without a `for`-loop `m_pkNext` increment, so it does NOT suffer the `NullOutReferenceInCrimeList` head-skip bug. `Crime::InitLoadGame` (`AlarmPackage.cpp:416-455`) safely resolves and unlinks null actors.
- **Sink Call-Site Siblings:** `~Actor` (`Actor.cpp:11071`) is the sole caller of `NullOutActorInCrimeList`; `~TESObjectREFR` (`TESObjectREFR.cpp:3212`) is the sole caller of `NullOutReferenceInCrimeList`. Both are defective on `OBLIVION_VERSION >= 1_2_0214`.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- `CRIME_TYPE_STEAL` is `0` (`Package.h:214`), so `i = 0; break;` -> `i++` -> `i = 1` ONLY skips bucket `0` (`CRIME_TYPE_STEAL`); for buckets `i = 1..5`, `i = 0; break;` -> `i++` restarts at `i = 1`, which correctly rescans buckets `1..i`. However, `CRIME_TYPE_STEAL` is the single most common crime type in Oblivion, and `NullOutReferenceInCrimeList` fails across ALL 6 crime buckets `[0..5]` whenever 2+ crimes target the same `TESObjectREFR*`.
- For `pObjectStolen` / `pOwnership`, `0xFFxxxxxx` created items (e.g., player-made potions/enchantments) are only freed by `DeleteCreatedBaseObjects()` on full revert/load unless deleted via script/OBSE (`DeleteFullActorCopy` for cloned NPCs). The primary deterministic vanilla repros are the `NullOutActorInCrimeList` (`i = 0`) and `NullOutReferenceInCrimeList` (`pHead = pHead->m_pkNext`) bugs.

---

## EVIDENCE_PACKET: PKT-w81c6b-02

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81c6b-02`
- **Merged Stage-1 Leads:** `["w8_1c6_b-L11"]`
- **Playbook Rule & Axes:** `PB-001`, `PB-009` (`RAW_PTR_LIFETIME`, `TEARDOWN_ORDER`)
- **Primary Location & Symbol:** `src/Oblivion/AI/DialoguePackage.cpp:317-325` (`DialoguePackage::Speak`)
- **Impact Class:** `UAF_CRASH`
- **`pr_relation`:** `NONE` *(Not tracked in `G-154..G-189` or `S-1..S-151`; no open PR touches `DialoguePackage.cpp`.)*

### Block 2: Defect Claim & Violated Engine Invariant
An active `DialoguePackage` object (`this`) and its owned `Conversation* pConversation` must remain alive across every sub-call made by `DialoguePackage::Speak()`. At `DialoguePackage.cpp:320`, `Speak()` synchronously executes `pCurrentItem->RunResult()` (`DialogueItem.cpp:282-291` -> `TESTopicInfo::RunResult` at `TESTopicInfo.cpp:1086-1098` -> `Script::Run`), which can end or interrupt the NPC-to-NPC conversation (e.g., `evp` / `EvaluatePackage`, `StartCombat`, `Disable`, `Kill`, `MoveTo`) and synchronously invoke `Character::EndDialogue()` (`Character.cpp:1606-1704`) -> `delete pdpack;` (`:1703`) -> `~DialoguePackage()` -> `delete pConversation;` (`DialoguePackage.cpp:103`). Control then returns directly to `DialoguePackage.cpp:321-322` and unconditionally dereferences freed `this` and freed `pConversation` (`pConversation->NextItem(); pCurrentItem = ...`), causing deterministic `0xC0000005` UAF under `--guard-heap 1`.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

```cpp
// src/Oblivion/AI/DialoguePackage.cpp:99-104 (destructor deletes pConversation)
DialoguePackage::~DialoguePackage()
{
    if (this == pPlayer->pClosesConversation)
        pPlayer->pClosesConversation = 0;
    delete pConversation;
}
```

```cpp
// src/Oblivion/AI/DialoguePackage.cpp:287-339 (Speak calls RunResult then uses this & pConversation)
void DialoguePackage::Speak(bool abUseSound)
{
    if (!bWaitingforLipFile)
    {
        if (!pCurrentItem)
        {
            if (!pConversation)
            {
                pActor->SetActionComplete(1);
                pTargetActor->SetActionComplete(1);
                return;
            }
            pConversation->FirstItem();
            pCurrentItem = (DialogueItem*)((DialogueItem*)pConversation)->GetCurrentResponse();
            if (pCurrentItem)
            {
                pCurrentItem->FirstResponse();
                pCurrentResponse = pCurrentItem->GetCurrentResponse();
            }
            else
            {
                pActor->SetActionComplete(1);
                pTargetActor->SetActionComplete(1);
            }
        }
        else if (pCurrentResponse)
        {
            pCurrentItem->NextResponse();
            pCurrentResponse = pCurrentItem->GetCurrentResponse();
        }
        if (!pCurrentResponse)
        {
            if (pCurrentItem)
                pCurrentItem->RunResult();
            pConversation->NextItem();
            pCurrentItem = (DialogueItem*)((DialogueItem*)pConversation)->GetCurrentResponse();
        }
    }
    if (pCurrentItem)
    {
        if (!pCurrentResponse)
        {
            pCurrentItem->FirstResponse();
            pCurrentResponse = pCurrentItem->GetCurrentResponse();
            if (!pCurrentResponse)
                Warning("No responses found for conversation Topic Info (%08X).", ((TESForm*)pCurrentItem->GetInfo())->GetFormID());
            if (!pCurrentResponse)
                return;
        }
        Actor* pact = dynamic_cast<Actor*>(pCurrentItem->GetSpeaker());
```

```cpp
// src/Oblivion/Dialogue/DialogueItem.cpp:282-291 (synchronous result script dispatch)
void DialogueItem::RunResult()
{
    if (!pInfo)
        return;
    if (!this->pInfo->IsRunImmediately())
    {
        pInfo->AddTopicList();
        pInfo->RunResult(pSpeaker);
    }
}
```

```cpp
// src/TESShared/TESTopicInfo.cpp:1086-1098 (runs script inline)
void TESTopicInfo::RunResult(TESObjectREFR* apRef)
{
    if (!apRef)
        return;
    Script* apResultScript = GetResultScript();
    if (Script::GetProcessScripts() && apResultScript && apResultScript->GetHeader()->dataSize)
        apResultScript->Run(apRef, apRef->GetExtra()->GetScriptLocals(), 0, 1);
    if (!IsInfoRefusal())
    {
        bSaidOnce = 1;
        AddChange(CHANGE_TOPIC_SAIDONCE);
    }
}
```

```cpp
// src/Oblivion/AI/Character.cpp:1606-1623, 1700-1704 (immediate delete pdpack)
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
// ... restores packages on pconact & ptaract ...
    if (pSaveLoadGame->GetLoading())
        pSaveLoadGame->DeleteForm(pdpack);
    else
        delete pdpack;
}
```

```cpp
// src/Oblivion/AI/HighProcess.cpp:2871-2874 & MiddleHighProcess.cpp:1215-1216 (unpinned callers)
    if (pdpack->phandle && ((TESGameSoundHandle*)pdpack->phandle)->IsPlaying())
        return;
    pdpack->Speak(1);
}
// MiddleHighProcess.cpp:1215
    pdpack->Speak(0);
}
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Caller 1 | `HighProcess::ProcessDialogue` (`HighProcess.cpp:2873`) | `NO` | Calls `pdpack->Speak(1)` directly on raw `DialoguePackage*` with no refcount/pin or deferred-delete guard. |
| Caller 2 | `MiddleHighProcess::ProcessDialogue` (`MiddleHighProcess.cpp:1215`) | `NO` | Calls `pdpack->Speak(0)` directly on raw `DialoguePackage*` with no lifetime pin. |
| Re-entrant Hook | `DialogueItem::RunResult` (`DialogueItem.cpp:282-291`) -> `TESTopicInfo::RunResult` (`TESTopicInfo.cpp:1086-1098`) | `NO` | Executes `apResultScript->Run(apRef, ...)` synchronously inline during `Speak()` whenever `!pInfo->IsRunImmediately()`. |
| Destructor Sink | `Actor::EndInterruptPackage` (`Actor.cpp:7958`) -> `Character::EndDialogue` (`Character.cpp:1703`) | `NO` (immediate `delete`) | Calls `delete pdpack;` immediately when `!pSaveLoadGame->GetLoading()`, running `~DialoguePackage()` -> `delete pConversation;` while `Speak()` is still on the call stack. |
| Fault Site | `DialoguePackage::Speak` (`DialoguePackage.cpp:321-322, 325, 395-396`) | `NO` | Reads `this->pConversation` from freed `this`, invokes `NextItem()` on freed `pConversation`, writes `this->pCurrentItem` into freed `this`, and dereferences `this->pActor`/`pTargetActor`. |
| Thread | Main Thread only | `N/A` | All AI package ticks and script execution occur on the Main Thread. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..T5`)
- **T0 (Setup):** Two NPCs engage in an NPC-to-NPC conversation (`Character::StartConversation`, `Character.cpp:938`) whose `TESTopicInfo` has a non-`RunImmediately` result script that calls `Disable`, `Kill`, `StartCombat player`, or `evp` (or any vanilla/mod quest conversation whose end-of-line result script triggers combat/disable/package-reeval on the speaker or target).
- **T1 (Final response completes):** On the AI tick after the line finishes playing, `HighProcess.cpp:2873` calls `pdpack->Speak(1)` (or `MiddleHighProcess.cpp:1215` calls `pdpack->Speak(0)`).
- **T2 (Synchronous result script):** `pCurrentItem->NextResponse()` exhausts the responses (`pCurrentResponse == nullptr`), entering `DialoguePackage.cpp:317-320` and calling `pCurrentItem->RunResult()` -> `TESTopicInfo::RunResult(pSpeaker)` -> `apResultScript->Run(...)`.
- **T3 (Re-entrant self-destruction):** The result script executes `Disable` / `Kill` / `StartCombat` / `evp` on `pSpeaker`, invoking `Actor::EndInterruptPackage()` (`Actor.cpp:7958`) -> `Character::EndDialogue()` (`Character.cpp:1703`) -> `delete pdpack;` -> `DialoguePackage::~DialoguePackage()` (`DialoguePackage.cpp:103`) -> `delete pConversation;`.
- **T4 (Freed memory unmapped):** Under `--guard-heap 1`, both `pdpack` (`this`) and `pConversation` slabs are immediately unmapped.
- **T5 (Crash):** `RunResult()` returns to `DialoguePackage.cpp:321`: `pConversation->NextItem()` reads `this->pConversation` from freed `this` and dereferences freed `pConversation` -> immediate `0xC0000005` UAF crash.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `MenuTopic::FillTopicList` / `DialogMenu.cpp:641,674` run `TESTopicInfo::RunResult` for player-NPC dialogue (not using `DialoguePackage`). `HighProcess.cpp:2248,4398,10025` call `pgreettopic->RunResult()` on `HighProcess::pgreettopic` (separate `DialogueItem*` owned by `HighProcess`).
- **Sink Call-Site Siblings:** `DialoguePackage::Speak` has only 2 callers (`HighProcess.cpp:2873` and `MiddleHighProcess.cpp:1215`); neither guards against `pdpack` destruction during `Speak()`.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- `DialogueItem::RunResult()` skips `pInfo->RunResult(pSpeaker)` when `pInfo->IsRunImmediately()` is true (`DialogueItem.cpp:286`). Thus only `TESTopicInfo` records WITHOUT the `Run Immediately` flag (the default for standard end-of-response result scripts in Oblivion/mods) trigger this path.
- Note that `pConversation` is also dereferenced at line 321 even if `pCurrentItem` was non-null only via a valid `pConversation`; so the crash requires `RunResult()` to actually destroy `pdpack` (e.g., via `StartCombat`, `Kill`, `Disable`, or `EvaluatePackage` inside the topic info's result script—a very common vanilla/mod quest scripting pattern for NPC-to-NPC ambush/cutscene conversations).

---

## EVIDENCE_PACKET: PKT-w81c6b-03

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81c6b-03`
- **Merged Stage-1 Leads:** `["w8_1c6_b-L06", "w8_1c6_b-L14"]`
- **Playbook Rule & Axes:** `PB-012`, `PB-001` (`RAW_PTR_LIFETIME`, `SAVELOAD_SYMMETRY`)
- **Primary Location & Symbol:** `src/Oblivion/AI/DialoguePackage.cpp:44-46` (`DialoguePackage::DialoguePackage`), `src/Oblivion/AI/DialoguePackage.cpp:241-251, 294-396` (`InitLoadGame`, `Speak`), `src/Oblivion/AI/ProcessLists.cpp:3553-3574` (`ReferDestructorNullOut`)
- **Impact Class:** `NULL_DEREF_CRASH` / `UAF_CRASH`
- **`pr_relation`:** `NONE` *(Not tracked in `G-154..G-189` or `S-1..S-151`; no open PR touches `DialoguePackage.cpp`.)*

### Block 2: Defect Claim & Violated Engine Invariant
`DialoguePackage` holds three raw `Actor*` pointers (`pTalkingActor`, `pActor`, `pTargetActor`) that are assumed non-null and live across `DialoguePackage::DialoguePackage`, `DialoguePackage::Speak`, `DialoguePackage::SaveGame`, and `Character::EndDialogue`. This invariant breaks on two paths:
1. **Missing-Plugin `InitLoadGame` Null Dereference (`PB-012`):** `DialoguePackage::InitLoadGame()` (`DialoguePackage.cpp:244-249`) resolves `pTalkingActor`, `pActor`, and `pTargetActor` via `TESForm::GetFormByNumericID`, which returns `nullptr` if a plugin-defined conversant is missing on load—yet leaves the `DialoguePackage` alive on `pPlayer->pClosesConversation` (`PlayerCharacter.cpp:2672-2674`) and on the surviving NPC's `pCurrentPackage`. Any subsequent NPC conversation within 800 units crashes immediately at `DialoguePackage.cpp:45` dereferencing `pPlayer->pClosesConversation->pTargetActor->GetDistanceFromReference(pPlayer, 0)` (`TESObjectREFR::GetDistanceFromReference` reads `this->pParentCell` at `:4278`), and `Speak()` (`:295-296, 307-308, 366, 395-396`) and `Character::EndDialogue()` (`:1641-1646`) also dereference `pActor`/`pTargetActor` unchecked.
2. **Incomplete Teardown Scrub (`PB-001`):** `ProcessLists::ReferDestructorNullOut()` (`ProcessLists.cpp:3553-3574`) only calls `EndDialogue()` inside `if (i < 2)` (`HIGH`/`MIDDLE_HIGH`) and only when `GetCurrentPackageTarget() == apActor`, missing `DialoguePackage` holders in `MIDDLE_LOW`/`LOW`, disabled/processless holders, or cases where the freed actor is `pActor`/`pTalkingActor` rather than `GetCurrentPackageTarget()`.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

```cpp
// src/Oblivion/AI/DialoguePackage.h:70-83
    TESGameSoundHandle* phandle;          // 3C. Name src: OR PDB
    TESTopic* ptopic;                     // 40. Name src: OR PDB
    float flistentimer;                        // 44. Name src: OR PDB
    Actor* pTalkingActor;                     // 48. Name src: OR PDB
    bool bWaitingforLipFile;                        // 4C. Name src: OR PDB
    UInt8 pad4D;                        // 4D. Name src: inferred
    UInt16 pad4E;                       // 4E. Name src: inferred
private:
    Conversation* pConversation;         // 50. Name src: OR PDB
    DialogueItem* pCurrentItem;        // 54. Name src: OR PDB
    DialogueResponse* pCurrentResponse;                        // 58. Name src: OR PDB
    Actor* pActor;               // 5C speaker. Name src: OR PDB
    Actor* pTargetActor;                       // 60 target. Name src: OR PDB
```

```cpp
// src/Oblivion/AI/DialoguePackage.cpp:30-48 (unchecked pClosesConversation->pTargetActor deref)
DialoguePackage::DialoguePackage(Conversation* apConversation, Actor* apact, Actor* aptarg)
{
    pConversation = apConversation;
    if (apConversation)
        apConversation->FirstItem();
    pCurrentItem = 0;
    pCurrentResponse = 0;
    flistentimer = 0.0f;
    pActor = apact;
    pTargetActor = aptarg;
    apact->SetActionComplete(0);
    phandle = 0;
    ptopic = 0;
    pTalkingActor = 0;
    float fdistance = apact->GetDistanceFromReference(pPlayer, 0);
    if (fdistance < 800.0f && (!pPlayer->pClosesConversation || pPlayer->pClosesConversation->pTargetActor->GetDistanceFromReference(pPlayer, 0) > fdistance))
        pPlayer->pClosesConversation = this;
    bWaitingforLipFile = 0;
}
```

```cpp
// src/Oblivion/AI/DialoguePackage.cpp:136-146 (SaveGame derefs raw Actor* pointers)
    UInt32 italkingActorID = 0;
    if (pTalkingActor)
        italkingActorID = pTalkingActor->GetFormID();
    SaveNumericID(&italkingActorID, 4);
    UInt32 iactorID = 0;
    if (pActor)
        iactorID = pActor->GetFormID();
    SaveNumericID(&iactorID, 4);
    UInt32 itargetActorID = 0;
    if (pTargetActor)
        itargetActorID = pTargetActor->GetFormID();
    SaveNumericID(&itargetActorID, 4);
```

```cpp
// src/Oblivion/AI/DialoguePackage.cpp:241-251 (InitLoadGame leaves nullptr in pActor/pTargetActor)
void DialoguePackage::InitLoadGame()
{
    TESPackage::InitLoadGame();
    UInt32 id1 = (UInt32)(uintptr_t)pTalkingActor;
    pTalkingActor = dynamic_cast<Actor*>(TESForm::GetFormByNumericID(id1));
    UInt32 id2 = (UInt32)(uintptr_t)pActor;
    pActor = dynamic_cast<Actor*>(TESForm::GetFormByNumericID(id2));
    UInt32 id3 = (UInt32)(uintptr_t)pTargetActor;
    pTargetActor = dynamic_cast<Actor*>(TESForm::GetFormByNumericID(id3));
    UInt8 version = pSaveLoadGame->GetCurrentVersion();
    if (version >= 0x20 && pConversation)
        pConversation->InitLoadGame();
```

```cpp
// src/Oblivion/AI/PlayerCharacter.cpp:2672-2674 (retains pClosesConversation even with null target)
    UInt32 iconversationID = (UInt32)(uintptr_t)pClosesConversation;
    if (iconversationID)
        this->pClosesConversation = dynamic_cast<DialoguePackage*>(TESForm::GetFormByNumericID(iconversationID));
```

```cpp
// src/TESShared/TESObjectREFR.cpp:4266-4287 (GetDistanceFromReference dereferences `this->pParentCell`)
float TESObjectREFR::GetDistanceFromReference(TESObjectREFR* apRef, bool abDisabled)
{
    float fretval = g_fFloatMax;
    if (apRef)
    {
        UInt32 uiFlags = apRef->GetFormFlags();
        uiFlags >>= 11;
        if ((UInt8(uiFlags) & 1) && !abDisabled)
            return fretval;
        if (apRef->GetDelete())
            return fretval;
        bool bSame = false;
        bool bInterior = apRef->pParentCell && pParentCell && (apRef->pParentCell->GetInterior() || pParentCell->GetInterior());
```

```cpp
// src/Oblivion/AI/ProcessLists.cpp:3553-3574 (only checks i < 2 and GetCurrentPackageTarget())
            if (i < 2)
            {
                pproc->RemoveDetectionActor((Actor*)apActor);
                SpectatorPackage* pspecpack = dynamic_cast<SpectatorPackage*>(pactor->GetCurrentAIProcess()->GetPackageThatIsRunning());
                if (pspecpack && pspecpack->pSpecEvent && pspecpack->pSpecEvent->GetLookAtActor() == (TESForm*)apActor)
                    pspecpack->pSpecEvent->SetLookAtActor(0);
                if (pactor->GetCurrentPackageTarget() == apActor
                    || (pproc->GetRunOncePackage() && ((TESPackage*)pproc->GetRunOncePackage())->pPackTarg
                        && ((TESPackage*)pproc->GetRunOncePackage())->GetPackageTarget()->GetTargReference() == apActor))
                {
                    if (pactor->IsinDialogue())
                        pactor->EndDialogue();
                    else if (pactor->GetCurrentPackage()->GetIsCreated())
                        pactor->EndInterruptPackage();
                    else
                    {
                        pproc->pCurrentPackage = 0;
                        pproc->SetRunOncePackage(0);
                    }
                }
```

```cpp
// src/Oblivion/AI/Character.cpp:1624-1650 (EndDialogue also derefs null pconact/ptaract & unchecked processes)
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
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Load Swizzle | `DialoguePackage::InitLoadGame` (`DialoguePackage.cpp:241-251`) | `NO` | Sets `pTalkingActor`, `pActor`, `pTargetActor` to `nullptr` on missing `.esp` FormID without ending/canceling the package or clearing `pPlayer->pClosesConversation`. |
| Player Load Swizzle | `PlayerCharacter::InitLoadGame` (`PlayerCharacter.cpp:2672-2674`) | `NO` | Restores `pClosesConversation` to the `DialoguePackage*` whose `pTargetActor` is `nullptr`. |
| Ctor Deref | `DialoguePackage::DialoguePackage` (`DialoguePackage.cpp:45`) | `NO` | Calls `pPlayer->pClosesConversation->pTargetActor->GetDistanceFromReference(pPlayer, 0)` with no null check on `pTargetActor`; `GetDistanceFromReference` reads `this->pParentCell` (`TESObjectREFR.cpp:4278`). |
| Speak / EndDialogue Derefs | `DialoguePackage::Speak` (`DialoguePackage.cpp:295-396`), `Character::EndDialogue` (`Character.cpp:1628-1650`) | `NO` | Dereferences `pActor`, `pTargetActor`, and `GetCurrentAIProcess()` without null checks (note `EndDialogue` checks `if (pconact->GetCurrentAIProcess())` at `:1647` *after* already dereferencing it at `:1629` and `:1641`). |
| Teardown Scrub | `ProcessLists::ReferDestructorNullOut` (`ProcessLists.cpp:3553-3574`) | `PARTIAL` | Only invokes `EndDialogue()` for `i < 2` (`HIGH`/`MIDDLE_HIGH`) and only when `GetCurrentPackageTarget() == apActor`; misses `i >= 2` / disabled actors or non-target `pActor`/`pTalkingActor`. |
| Thread | Main Thread only | `N/A` | Save/load, AI ticks, and conversation start all run on the Main Thread. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..T4`)
- **T0 (Save with active conversation):** With a minimal plugin `.esp` adding an NPC `ModNPC`, stand within 800 units while a vanilla NPC initiates a conversation targeting `ModNPC` (`Character::StartConversation` -> `new DialoguePackage(conv, VanillaNPC, ModNPC)`). `DialoguePackage.cpp:45-46` sets `pPlayer->pClosesConversation = pdpack`. Save the game (`save conv_test`).
- **T1 (Remove plugin & load):** Disable the `.esp` and load `conv_test.ess`.
- **T2 (Null swizzle):** `DialoguePackage::InitLoadGame()` (`DialoguePackage.cpp:248-249`) calls `TESForm::GetFormByNumericID(id3)` for `ModNPC` -> returns `nullptr`, leaving `pdpack->pTargetActor == nullptr`. `PlayerCharacter::InitLoadGame()` (`PlayerCharacter.cpp:2672-2674`) resolves `pPlayer->pClosesConversation = pdpack`.
- **T3 (Fault path A — AI tick / EndDialogue):** On the first AI frame where `VanillaNPC` ticks `ProcessDialogue` (`HighProcess.cpp:2818-2873` -> `pdpack->Speak(1)` or `EndDialogue`), dereferencing `pTargetActor` (`ptargetcon->GetLocationOnReference()` / `ptaract->GetAnimation()`) faults immediately with `0xC0000005`.
- **T4 (Fault path B — Ctor):** If `VanillaNPC` is not in the current cell (so `pdpack` stays in `pPlayer->pClosesConversation`), as soon as any two NPCs start a conversation within 800 units of the player, `DialoguePackage::DialoguePackage` (`DialoguePackage.cpp:45`) calls `pPlayer->pClosesConversation->pTargetActor->GetDistanceFromReference(pPlayer, 0)` -> immediate `0xC0000005` null read at `TESObjectREFR.cpp:4278` (`this->pParentCell`).

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `HighProcess::ProcessDialogue` (`HighProcess.cpp:2816-2860`) and `MiddleHighProcess::ProcessDialogue` (`MiddleHighProcess.cpp:1200-1215`) also dereference `pconact` (`GetActorStartedConversation()`) and `ptargetcon` (`GetTargetOfConversation()`) without null checks.
- **Sink Call-Site Siblings:** `DialoguePackage::~DialoguePackage` (`DialoguePackage.cpp:101-102`) clears `pPlayer->pClosesConversation`, but only when the package is actually destroyed—not when `InitLoadGame` fails to resolve `pTargetActor` or `pActor`.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- For the `PB-001` UAF sub-claim (`L06`): when both conversants are in `HIGH`/`MIDDLE_HIGH` and neither has been disabled/switched off `DialoguePackage`, `~Actor` calls `EndInterruptPackage()` -> `EndDialogue()`, which tears down `pdpack` for both actors and clears `pPlayer->pClosesConversation`. Thus the UAF path specifically requires one conversant to have lost its `DialoguePackage` or process (or dropped to `i >= 2` / disabled) before the other `0xFFxxxxxx` conversant is freed via `pcb`.
- By contrast, the `PB-012` missing-plugin `InitLoadGame` null-dereference (`L14` + `DialoguePackage::Speak` / `Character::EndDialogue`) is 100% deterministic with zero process-level timing dependency.

---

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

## EVIDENCE_PACKET: PKT-w81c6b-05

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81c6b-05`
- **Merged Stage-1 Leads:** `["w8_1c6_b-L05"]`
- **Playbook Rule & Axes:** `PB-002`, `PB-001` (`TEARDOWN_ORDER`, `RAW_PTR_LIFETIME`, `SAVELOAD_SYMMETRY`)
- **Primary Location & Symbol:** `src/Oblivion/AI/SpectatorPackage.cpp:609-622` (`SpectatorEvent::~SpectatorEvent`), `src/Oblivion/AI/ProcessLists.cpp:1473-1505` (`ProcessLists::NullOutSpectatorPackage`)
- **Impact Class:** `UAF_CRASH` / `SAVE_CORRUPTION`
- **`pr_relation`:** `NONE` *(Not tracked in `G-154..G-189` or `S-1..S-151`; no open PR touches `SpectatorPackage.cpp` or `ProcessLists::NullOutSpectatorPackage`.)*

### Block 2: Defect Claim & Violated Engine Invariant
Each `SpectatorEvent` owns a shared `SpectatorPackage* pSpecPackage` (`SpectatorPackage.cpp:162`) that multiple spectating NPCs reference directly in their `pCurrentPackage` or saved `ExtraPackage`. Before `SpectatorEvent::~SpectatorEvent()` executes `delete this->pSpecPackage;` (`SpectatorPackage.cpp:621`), `ProcessLists::NullOutSpectatorPackage(this)` (`ProcessLists.cpp:1473-1505`) must clear **every** actor holding `pSpecPackage`. However, `NullOutSpectatorPackage` ONLY walks `PROCESS_TYPE_HIGH` and `PROCESS_TYPE_MIDDLE_HIGH` (`i < 2`) and ONLY compares `pspecpackage == pactor->GetCurrentAIProcess()->GetPackageThatIsRunning()`. Any spectating actor whose `pSpecPackage` was shelved into `ExtraPackage` (e.g., interrupted by `Character::StartConversation` at `Character.cpp:931-933`), shadowed by a `pRunOncePackage` (`AddScriptPackage`), or downgraded to `MIDDLE_LOW`/`LOW` (`i >= 2`) is **silently skipped** before `delete this->pSpecPackage;` runs, arming a deterministic UAF when `ExtraPackage` restores the freed `SpectatorPackage*` (`EndDialogue`/`EndInterruptPackage`) or during `SaveGame`. *(Note: Stage-1's secondary concern about `SpectatorEventActor::pActor` / `pLookatActor` is guarded by `Actor::~Actor:11070 -> SpectatorEventsRunning.RemoveActor(this)` and `InitLoadGame:289-301`; the true defect is `NullOutSpectatorPackage` leaving freed `pSpecPackage` pointers.)*

### Block 3: Verbatim Primary & Multi-Hop Code Slices

```cpp
// src/Oblivion/AI/SpectatorPackage.h:79-88 & 178-183
protected:
    BSSimpleList<SpectatorEventActor*>* pActorList; // 00. Name src: OR PDB
    Actor* pLookatActor;                // 04. Name src: OR PDB
    SpectatorPackage* pSpecPackage;             // 08. Name src: OR PDB
// ...
private:
    SpectatorEvent* pSpecEvent;           // 3C. Name src: OR PDB
    float fTimer;                   // 40. Name src: OR PDB
    NiPoint3 DestLoc;                // 44. Name src: OR PDB
    float fConversationTimer;                    // 50. Name src: OR PDB
```

```cpp
// src/Oblivion/AI/SpectatorPackage.cpp:160-165 (SpectatorEvent creates owned pSpecPackage)
    pLookatActor = 0;
    fCommentTimer = 0.0f;
    pSpecPackage = new SpectatorPackage(this);
    this->pSpecPackage->ePROCEDURE_TYPE = PACKAGE_PROCEDURE_OBSERVE_COMBAT;
}
```

```cpp
// src/Oblivion/AI/Character.cpp:931-938 (interruption shelves pCurrentPackage into ExtraPackage)
    if (pCurrentProcess->pCurrentPackage)
        GetExtra()->SetPackageExtra(pCurrentProcess->pCurrentPackage, pCurrentProcess->iCurrentProcedureIndex, pCurrentProcess->GetTarget(),
            pCurrentProcess->GetCurrentActionComplete(), pCurrentProcess->IsTargetActivated());
    pCurrentProcess->ClearActionHeadTrackTarget();
    pCurrentProcess->SetDialogHeadTrackTarget(apTarget);
    apTarget->GetCurrentAIProcess()->ClearActionHeadTrackTarget();
    apTarget->GetCurrentAIProcess()->SetDialogHeadTrackTarget(this);
    DialoguePackage* ppack = new DialoguePackage(pConversation, this, apTarget);
```

```cpp
// src/Oblivion/AI/SpectatorPackage.cpp:609-622 (calls narrow scrubber then immediately deletes pSpecPackage)
SpectatorEvent::~SpectatorEvent()
{
    g_processManager.NullOutSpectatorPackage(this);
    SpectatorEventActor* item;
    while (pActorList && pActorList->GetItem() && (item = pActorList->m_item) != 0)
    {
        delete item;
        this->pActorList->RemoveHead();
    }
    delete pActorList;
    // The field holds the event's package.
    pSpecPackage->SetIsCreated(1);
    delete this->pSpecPackage;
}
```

```cpp
// src/Oblivion/AI/ProcessLists.cpp:1473-1505 (only checks i < 2 AND GetPackageThatIsRunning())
void ProcessLists::NullOutSpectatorPackage(SpectatorEvent* apEvent)
{
    if (apEvent && pDataHandler && !pDataHandler->GetClearingData())
    {
        TESPackage* pspecpackage = apEvent->pSpecPackage;
        for (SInt32 i = 0; i < 2; i++)
        {
            ReferenceProcessList* pList;
            if (i == 0)
                pList = GetReferenceProcessList(PROCESS_TYPE_HIGH);
            else if (i == 1)
                pList = GetReferenceProcessList(PROCESS_TYPE_MIDDLE_HIGH);
            else
                continue;
            BSSimpleList<MobileObject*>* plist = pList->GetHead();
            while (plist)
            {
                if (plist->IsEmpty())
                    break;
                if (plist->m_item->IsActor())
                {
                    Actor* pactor = (Actor*)plist->m_item;
                    if (pactor && pspecpackage == pactor->GetCurrentAIProcess()->GetPackageThatIsRunning())
                    {
                        pactor->EndInterruptPackage();
                        pactor->GetCurrentAIProcess()->ClearActionHeadTrackTarget();
                    }
                }
                plist = plist->m_pkNext;
            }
        }
    }
}
```

```cpp
// src/Oblivion/AI/Character.cpp:1654-1665 & Actor.cpp:7970-7991 (restores freed pSpecPackage from ExtraPackage)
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
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Ownership / Delete | `SpectatorEvent::~SpectatorEvent` (`SpectatorPackage.cpp:609-622`) | `NO` | Calls `NullOutSpectatorPackage(this)` then unconditionally executes `delete this->pSpecPackage;`. |
| Teardown Scrub | `ProcessLists::NullOutSpectatorPackage` (`ProcessLists.cpp:1473-1505`) | `NO` (3 gaps) | (1) Scans only `i < 2` (`HIGH`/`MIDDLE_HIGH`), skipping `MIDDLE_LOW`/`LOW` and disabled actors; (2) checks only `GetPackageThatIsRunning()` (`pRunOncePackage ? pRunOncePackage : pCurrentPackage`), skipping `pCurrentPackage` when shadowed by `pRunOncePackage`; (3) never checks `ExtraPackage::pPackage` (`m_Extra.GetPackageExtra()`). |
| Aliasing Site 1 | `Character::StartConversation` (`Character.cpp:931-933`) | `NO` | Saves `pCurrentProcess->pCurrentPackage` (`pSpecPackage`) into `ExtraPackage` before switching `pCurrentPackage` to `DialoguePackage`. |
| Aliasing Site 2 | `BaseProcess::SetRunOncePackage` (`AddScriptPackage`) | `NO` | Shadows `pCurrentPackage` (`pSpecPackage`) so `GetPackageThatIsRunning()` returns `pRunOncePackage` instead of `pSpecPackage`. |
| Fault Site 1 | `Character::EndDialogue` (`Character.cpp:1656-1657`) / `Actor::EndInterruptPackage` (`Actor.cpp:7972-7973`) | `NO` | Restores freed `SpectatorPackage*` from `ExtraPackage` into `pCurrentPackage` and calls `AddChangeFlagsForPackage()` / virtual package methods -> `0xC0000005` UAF. |
| Fault Site 2 | `ExtraDataList::SaveGame` / `ProcessLists` AI tick | `NO` | Dereferences freed `SpectatorPackage*` via `GetFormID()` / `GetPackType()` / `pSpecEvent` (also freed!) -> `0xC0000005` UAF. |
| Thread | Main Thread only | `N/A` | All spectator lifecycle and AI process updates run on the Main Thread. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..T5`)
- **T0 (Spectator event starts):** Two actors engage in combat in a populated area (e.g., Imperial City Market District). `HighProcess.cpp:10800-10802` / `MiddleHighProcess.cpp:2270-2272` creates `SpectatorEvent* E` (allocating `E->pSpecPackage`) and adds it to `SpectatorEventsRunning`. A bystander NPC `B` enters spectating (`HighProcess.cpp:11181` -> `B->InitiateSpectator(E)`), setting `B->pCurrentProcess->pCurrentPackage = E->pSpecPackage`.
- **T1 (Shadowing / Shelving):** While `E` is active, bystander `B` is given a run-once script package (`B.AddScriptPackage <pkg>`, shadowing `pCurrentPackage` so `GetPackageThatIsRunning()` returns `pRunOncePackage`), OR `B` is interrupted into `DialoguePackage` (`Character.cpp:931-933` saves `E->pSpecPackage` into `B`'s `ExtraPackage`), OR the player fast-travels/moves away so `B` downgrades to `MIDDLE_LOW`/`LOW` (`i >= 2`).
- **T2 (Event ends & deletes `pSpecPackage`):** The combat ends (`Kill` / `StopCombat`). On the next `SpectatorEventsRunning.IsEventinSpectatorList(...)` call (`SpectatorPackage.cpp:780-782`) or `HighProcess.cpp:2124`, `RemoveEvent(E)` executes `delete E` -> `SpectatorEvent::~SpectatorEvent()` (`SpectatorPackage.cpp:611-621`).
- **T3 (Scrubber misses `B`):** `ProcessLists::NullOutSpectatorPackage(E)` (`ProcessLists.cpp:1473-1505`) checks only `i < 2` and `GetPackageThatIsRunning() == E->pSpecPackage`. Because `B` is either running `pRunOncePackage` / `DialoguePackage` (with `pSpecPackage` in `pCurrentPackage`/`ExtraPackage`) or in `i >= 2`, `B` is skipped.
- **T4 (Free):** Line 621 executes `delete this->pSpecPackage;` (`--guard-heap 1` immediately unmaps `pSpecPackage`'s page).
- **T5 (Crash):** When `B`'s `pRunOncePackage` or `DialoguePackage` finishes (`Character.cpp:1656-1657` / `Actor.cpp:7972-7973`) or the player runs `save test`, `Oblivion64.exe` dereferences the freed `SpectatorPackage*` -> immediate `0xC0000005` UAF crash.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `SpectatorEventActor::pActor` and `SpectatorEvent::pLookatActor` ARE scrubbed by `Actor::~Actor` (`Actor.cpp:11070`) -> `AllSpectatorEvents::RemoveActor` (`SpectatorPackage.cpp:810-846`), which properly loops all events and clears both `pLookatActor` and `pActorList`.
- **Sink Call-Site Siblings:** `NullOutSpectatorPackage` (`ProcessLists.cpp:1473-1505`) is called solely from `SpectatorEvent::~SpectatorEvent()` (`SpectatorPackage.cpp:611`). Note also `HighProcess.cpp:2122-2124` calls `SpectatorEventsRunning.RemoveEvent(pbasepack->pSpecEvent)` while executing a `SpectatorPackage` procedure—when `NullOutSpectatorPackage` runs inside `RemoveEvent`, `pactor->EndInterruptPackage()` ends the current actor's package, which is safe for that actor only if it wasn't shadowed/shelved.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- Verify `Actor::InitiateSpectator` / `MiddleHighProcess` -> `MiddleLowProcess` transitions (`MovetoMiddleLow` / `MovetoLow`) to check whether process downgrade strips `PTYPE_SPECTATOR` (`EndInterruptPackage()`) before moving the actor to `i >= 2`. Even if `MovetoMiddleLow` strips interrupt packages, the **`pRunOncePackage` shadowing (`AddScriptPackage`)** and **`ExtraPackage` shelving (`Character::StartConversation` at `Character.cpp:931-933`)** paths keep `B` in `HIGH` (`i == 0`) with `pSpecPackage` hidden from `GetPackageThatIsRunning()`, making `NullOutSpectatorPackage` deterministically skip `B` before `delete this->pSpecPackage;`.
- Also verify in `EndInterruptPackage` (`Actor.cpp:8002-8007`) that when `B` is in `HIGH` without shadowing and `NullOutSpectatorPackage` calls `pactor->EndInterruptPackage()`, `pSpecPackage->GetIsCreated()` is still `0` (line 620 only sets `SetIsCreated(1)` *after* `NullOutSpectatorPackage` returns!), so `NullOutSpectatorPackage` does NOT double-delete `pSpecPackage` on the normal path—it only fails to scrub shadowed/`ExtraPackage`/`i >= 2` holders.
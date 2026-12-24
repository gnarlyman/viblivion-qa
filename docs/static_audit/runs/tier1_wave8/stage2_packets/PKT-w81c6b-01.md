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

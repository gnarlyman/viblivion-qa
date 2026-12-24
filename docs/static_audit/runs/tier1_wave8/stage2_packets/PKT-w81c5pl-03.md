## EVIDENCE_PACKET: PKT-w81c5pl-03

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81c5pl-03`
- **Merged Stage-1 Leads:** `["w8_1c5_pl-L08"]`
- **Playbook Rule & Axes:** `PB-001`, `PB-002` (`RAW_PTR_LIFETIME`, `TEARDOWN_ORDER`, `SAVELOAD_SYMMETRY`)
- **Primary Location & Symbol:** `src/Oblivion/AI/ProcessLists.cpp:1215-1250, 1949-1966` (`ProcessLists::NullOutActorInCrimeList`, `ProcessLists::NullOutReferenceInCrimeList`)
- **Impact Class:** `UAF_CRASH`
- **`pr_relation`:** `NONE` *(Not touched by PR `#115` or `fork#16`; not tracked in `G-*`/`S-*`.)*

### Block 2: Defect Claim & Violated Engine Invariant
When any `TESObjectREFR` or `Actor` is destroyed, `~TESObjectREFR` (`NullOutReferenceInCrimeList`) and `~Actor` (`NullOutActorInCrimeList`) must remove every `Crime*` in `GlobalCrimeListArray[0..5]` referencing the dying pointer as `pcrimetarget`, `pcriminal`, or witness (`pActorsknowofCrime`). Both functions corrupt their loop control on deletion: (1) `NullOutReferenceInCrimeList` assigns `pHead = plist;` inside a `for` loop whose increment immediately executes `pHead = pHead->m_pkNext;`, skipping the newly promoted head node; (2) `NullOutActorInCrimeList` (active PC 1.2.1 branch) executes `i = 0; break;` inside `for (SInt32 i = 0; i < 6; i++)`, so `i++` jumps directly to `1`, abandoning all remaining `Crime*` entries in `GlobalCrimeListArray[0]` (`CRIME_TYPE_STEAL`). Surviving `Crime*` records retain raw dangling pointers and crash with `0xC0000005` on `save` (`Crime::SaveGame`) or crime queries.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

```cpp
// src/Oblivion/AI/ProcessLists.cpp:1215-1250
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
// src/Oblivion/AI/ProcessLists.cpp:1949-1966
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
// src/Oblivion/AI/Actor.cpp:11064-11072 & src/TESShared/TESObjectREFR.cpp:3207-3214
        if (!unloading)
        {
            if (pPathBuilder)
                pPathBuilder->RemovePathForActor(this);
            CleanUpOtherMobileObjects(true);
            g_processManager.ReferDestructorNullOut(this);
            SpectatorEventsRunning.RemoveActor(this);
            g_processManager.NullOutActorInCrimeList(this);

// TESObjectREFR.cpp:3207-3214
    if (!GetTemporary())
    {
        CleanUpTraps();
#if OBLIVION_VERSION >= OBLIVION_1_2_0214 // 1.2 addition
        g_processManager.NullOutReferenceInCrimeList(this);
#endif
```

```cpp
// src/Oblivion/AI/AlarmPackage.cpp:334-368 (Crash sink in SaveGame)
void Crime::SaveGame()
{
    ...
    UInt32 icrimetargetID = 0;
    if (pcrimetarget)
        icrimetargetID = this->pcrimetarget->GetFormID();
    pSaveLoadGame->SaveNumericID(&icrimetargetID, 4);
    UInt32 icriminalID = 0;
    if (pcriminal)
        icriminalID = this->pcriminal->GetFormID();
    pSaveLoadGame->SaveNumericID(&icriminalID, 4);
    ...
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
| Destructor Caller 1 | `Actor::~Actor` (`Actor.cpp:11071`) | `NO` | Calls `NullOutActorInCrimeList(this)` before `~TESObjectREFR` (which calls `NullOutReferenceInCrimeList(this)`). |
| Destructor Caller 2 | `TESObjectREFR::~TESObjectREFR` (`TESObjectREFR.cpp:3212`) | `NO` | Calls `NullOutReferenceInCrimeList(this)` for every non-temporary destroyed ref/actor. |
| Broken Scrub 1 | `ProcessLists::NullOutActorInCrimeList` (`ProcessLists.cpp:1237-1238`) | `NO` | `i = 0; break;` causes `for (...; i++)` to set `i = 1`, abandoning all remaining crimes in `GlobalCrimeListArray[0]` (`CRIME_TYPE_STEAL`). |
| Broken Scrub 2 | `ProcessLists::NullOutReferenceInCrimeList` (`ProcessLists.cpp:1954-1963`) | `NO` | `pHead = plist;` is immediately followed by `pHead = pHead->m_pkNext;`, skipping the new head node after every deletion. |
| UAF Sink | `ProcessLists::SaveGame` -> `Crime::SaveGame` (`ProcessLists.cpp:1645`, `AlarmPackage.cpp:344-367`) | `NO` | Dereferences surviving `pcrimetarget->GetFormID()`, `pcriminal->GetFormID()`, and `pActorsknowofCrime` `m_item->GetFormID()`. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** Two `CRIME_TYPE_STEAL` (`0`) crimes `C1` and `C2` are recorded in `GlobalCrimeListArray[0]` where a dynamic/cell-temp actor `A` (e.g., `PlaceAtMe` NPC or guard witness) is `pcriminal` or `pcrimetarget` in `C1` and `pcriminal`/`pcrimetarget`/witness in `C2` (or two crimes targeting a dynamic ref `R` sit at the head and second node of any `GlobalCrimeListArray[i]`).
- **T1:** `A` (or `R`) is purged (`pcb` / `UnLoadAllTempData` / `DeleteForm`), invoking `Actor::~Actor` -> `NullOutActorInCrimeList(A)` (and `TESObjectREFR::~TESObjectREFR` -> `NullOutReferenceInCrimeList(R)`).
- **T2:** In `NullOutActorInCrimeList(A)`, at `i == 0`, `C1` matches, is removed and deleted, and lines 1237-1238 run `i = 0; break;`. The `for` loop increments `i` to `1`, **never inspecting `C2` in `GlobalCrimeListArray[0]`**. (Even if `A` is `pcrimetarget`, `~TESObjectREFR` -> `NullOutReferenceInCrimeList(A)` runs next; if `C1` and `C2` were consecutive at head, removing `C1` promotes `C2` to head, `pHead = plist` then `pHead = pHead->m_pkNext` skips `C2`! And if `A` is `pcriminal` or in `pActorsknowofCrime`, `NullOutReferenceInCrimeList` does not check `pcriminal` or `pActorsknowofCrime` at all!)
- **T3:** `A` (or `R`) is freed. `C2` remains in `GlobalCrimeListArray[0]` holding dangling `pcriminal`/`pcrimetarget`/witness `Actor*` (`A`).
- **T4:** Player executes `save`; `ProcessLists::SaveGame` -> `Crime::SaveGame` (`AlarmPackage.cpp:344, 348, 367`) calls `->GetFormID()` on freed `A` -> deterministic `0xC0000005` UAF under `--guard-heap 1`.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `ProcessLists::RemoveAllCrimesforAnActor` (`ProcessLists.cpp:2185-2202`) uses a `while` loop that only advances `pitem = pitem->m_pkNext;` in the `else` branch and resets `pitem = pGlobalCrimeList;` on removal—correctly avoiding both bugs!
- **Sink Call-Site Siblings:** Note also `AlarmPackage::~AlarmPackage` does NOT scrub `GlobalCrimeListArray`, and `Crime` pointers in `AlarmPackage::pCrimeList` are NOT scrubbed by `NullOutActorInCrimeList`/`NullOutReferenceInCrimeList` when `delete pcrime;` executes (`AlarmPackage::RemoveCrime` is not called!) — a secondary `Crime*` UAF hazard if an actor's `AlarmPackage` holds `pcrime`.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- For `NullOutActorInCrimeList`, `i == 0` is `TESPackage::CRIME_TYPE_STEAL` (`Package.h:214`). Multiple steal crimes by/against the same actor (or stealing while witnessed by a dynamic actor who also has a steal crime) routinely populate `GlobalCrimeListArray[0]`.
- For `NullOutReferenceInCrimeList`, deleting any `Crime` whose `pcrimetarget == apRef` resets `pHead = plist`, so if the surviving crime is at `GlobalCrimeListArray[i]` head (either because two matching crimes were consecutive at the head, OR because a non-matching head was not deleted and a later matching crime deleted — wait: if a non-head matching crime is deleted, `pHead = plist` + `pHead = pHead->m_pkNext` skips head which was already checked; if the **head** matching crime is deleted, `Remove` shifts node 2 into head, so `pHead = plist` + `pHead = pHead->m_pkNext` **always skips the old node 2**!). Both bugs are 100% mathematically unavoidable on 2 consecutive matching entries at head (`NullOutReferenceInCrimeList`) or any 2 matching/witness entries in `CRIME_TYPE_STEAL` (`NullOutActorInCrimeList`).

---

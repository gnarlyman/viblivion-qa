## EVIDENCE_PACKET: PKT-au1c1d-05

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-au1c1d-05`
- **Merged Stage-1 Leads:** `["AU-1C-1d-L12"]`
- **Playbook Rule & Axes:** `PB-002`, `PB-001` (`TEARDOWN_ORDER`, `RAW_PTR_LIFETIME`, `SAVELOAD_SYMMETRY`)
- **Primary Location & Symbol:** `src/Oblivion/AI/ProcessLists.cpp:3492-3629` (`ProcessLists::ReferDestructorNullOut`) & `src/TESShared/TESObjectREFR.cpp:3238-3243` (`TESObjectREFR::~TESObjectREFR`)
- **Impact Class:** `UAF_CRASH` (SaveGame UAF at `ExtraDataList.cpp:881` / `:974` & AI Follower UAF)
- **`pr_relation`:** `OVERLAPS_OPEN_PR(fork#41)_STILL_PRESENT` *(Fork PR `#41` fixes `G-156` in `Actor::Resurrect` (`Actor.cpp:10558-10561`) where unlinking `this` before `delete pCurrentProcess` caused `NullOutActorsPackage` to skip `this->m_Extra`'s `ExtraPackage::pPack`. Fork `#41` does **not** fix any of the three `ReferDestructorNullOut` / `~TESObjectREFR` scrub gaps documented below for `ExtraPackage::pTarg` and `ExtraFollower::pActorlist`.)*

### Block 2: Defect Claim & Violated Engine Invariant
`ProcessLists::ReferDestructorNullOut(TESObjectREFR* apActor)` is the engine's global scrub routine responsible for clearing raw `Actor*` / `TESObjectREFR*` pointers inside `ExtraPackage::pTarg` and `ExtraFollower::pActorlist` before `apActor` is freed. It violates teardown completeness in three independent ways:
1. **Unlinked / `pCurrentProcess == nullptr` Actors Skipped:** `ReferDestructorNullOut` only iterates `pPlayer` and process lists `0..4`, and immediately executes `if (!pproc) continue;` (`ProcessLists.cpp:3541, 3547`) **before** reaching `ExtraPackage::pTarg` (`:3578-3580`) and `ExtraFollower::pActorlist` (`:3599`). Any actor temporarily/permanently unlinked from process lists or lacking a process (e.g., dead/disabled/unloaded-cell actor) retains dangling pointers in `ExtraPackage::pTarg` and `ExtraFollower::pActorlist`.
2. **`pPlayer`'s `ExtraPackage::pTarg` Never Scrubbed:** `pPlayer` is not in process lists `0..4`, and the special `pPlayer` block (`ProcessLists.cpp:3494-3507`) scrubs `ExtraFollower` but **never scrubs `pPlayer->GetExtra()->GetExtraData(EXTRA_PACKAGE)`**, even though `PlayerCharacter.cpp:1683` writes `ExtraPackage::pTarg`.
3. **Non-Actor Target `GetTargeted()` Gate:** For non-actor `0xFFxxxxxx` references stored in `ExtraPackage::pTarg`, `TESObjectREFR::~TESObjectREFR` (`TESObjectREFR.cpp:3240`) only calls `ReferDestructorNullOut(this)` if `GetTargeted()` is true.
On the next `.ess` save, `ExtraDataList::SaveGame` dereferences freed `ppackage->pTarg->GetFormID()` (`ExtraDataList.cpp:881`) or `((TESForm*)pactor)->GetFormID()` (`:974`) -> `0xC0000005` UAF crash.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

```cpp
// src/TESShared/ExtraDataObjects.h:246-256 & 831-842
class ExtraFollower : public BSExtraData
{
public:
    ExtraFollower();
    virtual ~ExtraFollower();

    // Actors following the reference.
    BSSimpleList<Actor*>* pActorlist; // 0C. Name src: OR PDB
};

class ExtraPackage : public BSExtraData
{
public:
    ExtraPackage(TESPackage* package, SInt32 aiIndex, TESObjectREFR* ref, bool abComplete, bool abActivated);

    TESPackage* pPack;              // 0C. Name src: OR PDB
    SInt32 iindex;                   // 10. Name src: OR PDB
    TESObjectREFR* pTarg;           // 14. Name src: OR PDB
    bool bActionComplete;                     // 18. Name src: OR PDB
    bool bActivated;                    // 19. Name src: OR PDB
};
```

```cpp
// src/Oblivion/AI/ProcessLists.cpp:3492-3549 & 3578-3600 (ReferDestructorNullOut)
void ProcessLists::ReferDestructorNullOut(TESObjectREFR* apActor)
{
    if (apActor->IsActor())
    {
        if (pPlayer->GetExtra()->GetFollowerExtra() && pPlayer->GetExtra()->GetFollowerExtra()->pActorlist)
            pPlayer->GetExtra()->GetFollowerExtra()->pActorlist->Remove((Actor*)apActor);
        if (pPlayer->GetCurrentAIProcess())
        {
            pPlayer->GetCurrentAIProcess()->RemoveDetectionActor((Actor*)apActor);
#if OBLIVION_VERSION >= OBLIVION_1_2_0214  // 1.2 also forgets the actor in dead-detection lists
            pPlayer->GetCurrentAIProcess()->RemoveActorFromDeadList((Actor*)apActor);
#endif
        }
        if (pPlayer->GetDialogueItemTarget() == apActor)
            pPlayer->SetDialogueItemTarget(0);
    }
    for (SInt32 i = 0; i < 5; i++)
    {
        BSSimpleList<MobileObject*>* plist;
        if (i == 0)
            plist = GetReferenceProcessList(PROCESS_TYPE_HIGH)->GetHead();
        else if (i == 1)
            plist = GetReferenceProcessList(PROCESS_TYPE_MIDDLE_HIGH)->GetHead();
        else if (i == 2)
            plist = GetReferenceProcessList(PROCESS_TYPE_MIDDLE_LOW)->GetHead();
        else if (i == 3)
            plist = GetReferenceProcessList(PROCESS_TYPE_LOW)->GetHead();
        else
            plist = (BSSimpleList<MobileObject*>*)&TempShouldMoveList;
        for (; plist && !plist->IsEmpty(); plist = plist->m_pkNext)
        {
            if (!plist->m_item->IsActor())
                continue;
            Actor* pactor = (Actor*)plist->m_item;
            if (!pactor)
                continue;
            BaseProcess* pproc = pactor->GetCurrentAIProcess();
            if (pactor->GetDialogueItemTarget() == apActor)
            {
                pactor->SetDialogueItemTarget(0);
                if (pproc)
                {
                    pproc->SetGreetingFlag(0);
                    pproc->ClearMovementStoped();
                }
            }
            if (apActor->IsActor())
            {
                pactor->RemoveDispostionModifierForActor((Actor*)apActor);
                if (!pproc)
                    continue;
#if OBLIVION_VERSION >= OBLIVION_1_2_0214
                pproc->RemoveActorFromDeadList((Actor*)apActor);
#endif
            }
            if (!pproc)
                continue;
            // ... lines 3549-3577 ...
            pproc->ClearObjectFromAquireList(apActor);
            ExtraPackage* pextrapack = (ExtraPackage*)pactor->GetExtra()->GetExtraData(EXTRA_PACKAGE);
            if (pextrapack && pextrapack->pTarg == apActor)
                pextrapack->pTarg = 0;
            // ... lines 3581-3598 ...
            pactor->GetExtra()->RemoveFollower((Actor*)apActor);
```

```cpp
// src/TESShared/TESObjectREFR.cpp:3238-3243 (TESObjectREFR::~TESObjectREFR)
        if (!pDataHandler->GetClearingData())
        {
            if (GetTargeted())
                g_processManager.ReferDestructorNullOut(this);
            g_processManager.FinishMagicHitEffect(this);
        }
```

```cpp
// src/TESShared/ExtraDataList.cpp:874-885 & 962-976 (SaveGame dereference sinks)
        case EXTRA_PACKAGE:
        {
            pSaveLoadGame->SaveGameData(&cextratype, 1);
            ExtraPackage* ppackage = dynamic_cast<ExtraPackage*>(work);
            UInt32 ipackID = ppackage->pPack->GetFormID();
            UInt32 itargetID = 0;
            if (ppackage->pTarg)
                itargetID = ppackage->pTarg->GetFormID();
            pSaveLoadGame->SaveNumericID(&ipackID, 4);
            pSaveLoadGame->SaveGameData(&ppackage->iindex, 4);
            pSaveLoadGame->SaveNumericID(&itargetID, 4);
// ...
        case EXTRA_FOLLOWER:
        {
            pSaveLoadGame->SaveGameData(&cextratype, 1);
            ExtraFollower* pfollow = dynamic_cast<ExtraFollower*>(work);
            UInt16 icount = 0;
            void* followerCountPos = pSaveLoadGame->GetBufferPointer();
            pSaveLoadGame->SaveGameData(&icount, 2);
            for (BSSimpleList<Actor*>* plist = pfollow->pActorlist; plist && !plist->IsEmpty(); plist = plist->m_pkNext)
            {
                Actor* pactor = plist->m_item;
                if (pactor)
                {
                    UInt32 iactorID = ((TESForm*)pactor)->GetFormID();
                    pSaveLoadGame->SaveNumericID(&iactorID, 4);
```

```cpp
// src/Oblivion/AI/Actor.cpp:10556-10562 (example unlink-before-scrub in Actor::Resurrect — sibling G-156/fork#41)
    if (this != pPlayer)
    {
        if (pCurrentProcess)
            g_processManager.RemoveReference(this, pCurrentProcess->GetProcessLevel());
        delete pCurrentProcess;
        pCurrentProcess = new LowProcess;
    }
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Writers (`ExtraFollower`) | `LowProcess.cpp:1857`, `ProcessLists.cpp:1837`, `Package.cpp:1372,1376` | `NO` | Adds raw `Actor*` into `ExtraFollower::pActorlist` on leader/target actor. |
| Writers (`ExtraPackage`) | `Actor.cpp:2109,3059,3831,5150,5210,5335,12053`, `Character.cpp:457,760,895,932,1908`, `PlayerCharacter.cpp:1683`, `HighProcess.cpp:5412,9766`, `LowProcess.cpp:1620,1855` | `NO` | Saves raw `pCurrentProcess->GetTarget()` into `ExtraPackage::pTarg` (including on `pPlayer` at `PlayerCharacter.cpp:1683`). |
| Actor Teardown Scrub | `ProcessLists::ReferDestructorNullOut` (`ProcessLists.cpp:3492-3629`) | `PARTIAL` | Omits `pPlayer`'s `ExtraPackage::pTarg`; skips all actors with `!pproc` (`:3541,:3547`) or removed from process lists `0..4`. |
| Non-Actor Ref Teardown | `TESObjectREFR::~TESObjectREFR` (`TESObjectREFR.cpp:3240-3241`) | `PARTIAL` | Calls `ReferDestructorNullOut(this)` only when `GetTargeted()` is true. |
| SaveGame Crash Sinks | `ExtraDataList::SaveGame` (`ExtraDataList.cpp:881, 974`) | `NO` | Calls `ppackage->pTarg->GetFormID()` and `((TESForm*)pactor)->GetFormID()` on freed pointers. |
| AI Crash Sinks | `Actor::AlertAccompanyToPackageChange` (`Actor.cpp:11032`), `CombatController.cpp:573,2314`, `HighProcess.cpp:3154` | `NO` | Dereferences `Actor*` entries in `ExtraFollower::pActorlist` directly. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..T5`)
- **T0:** Persistent NPC `L` (leader) has a `0xFFxxxxxx` spawned/summoned follower `F` added to `L->m_Extra`'s `ExtraFollower::pActorlist` (e.g., via Follow/Escort package at `Package.cpp:1372` or `LowProcess.cpp:1857`), OR `L` has an interrupted package whose `ExtraPackage::pTarg` points to a `0xFFxxxxxx` actor/ref `F`.
- **T1:** `L` is killed/disabled and removed from `ProcessLists` (its `pCurrentProcess` is destroyed/nulled on death/disable/cell-unload, leaving `L` with `pCurrentProcess == nullptr` or absent from lists `0..4`, while `L` remains a persistent `.esm`/`.esp` actor retaining `L->m_Extra`).
- **T2:** `F` is killed and purged via `pcb` / `UnLoadAllTempData` (or summon expiry), invoking `Actor::~Actor` -> `g_processManager.ReferDestructorNullOut(F)` (`Actor.cpp:11069`).
- **T3:** `ReferDestructorNullOut(F)` iterates only lists `0..4` and skips any actor with `!pproc` (`ProcessLists.cpp:3541, 3547`), completely missing `L`. `L->m_Extra`'s `ExtraFollower::pActorlist` / `ExtraPackage::pTarg` still points to freed `F`.
- **T4:** Under `--guard-heap 1`, the page backing `F` is unmapped.
- **T5:** Player executes `save` (serializing modified persistent actor `L`): `ExtraDataList::SaveGame` executes `((TESForm*)pactor)->GetFormID()` (`ExtraDataList.cpp:974`) or `ppackage->pTarg->GetFormID()` (`ExtraDataList.cpp:881`) on freed `F` -> immediate `0xC0000005` UAF crash!

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:**
  - `ExtraPackage::pPack` (`Actor::Resurrect`, `Actor.cpp:10558-10561`): Same unlink-before-scrub pattern already tracked as `G-156` / `fork #41` (`NullOutActorsPackage` skips `this` after `RemoveReference`).
  - `ExtraReferencePointer::pRef` (`ExtraDataList.cpp:3146, 913`): Restricted to `apRef->GetRefPersists()`, so only vulnerable if a `0xFFxxxxxx` created ref with `GetRefPersists() == true` is deleted while referenced by a persistent item's `ExtraReferencePointer` (never scrubbed in `ReferDestructorNullOut` -> UAF at `ExtraDataList.cpp:913`).
  - `RunOncePackage::pPackage` (`ExtraDataList.cpp:936`): Stores static `.esp`/`.esm` `TESPackage*` from actor package lists; never freed mid-session (safe).
- **Sink Call-Site Siblings:**
  - `ProcessLists::NullOutActorsPackage` (`ProcessLists.cpp:800-855`): Has the identical process-list-only scan limitation (lists `0..3`, omitting `pPlayer` and unlinked/processless actors).

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
1. **Does `L`'s death clear `ExtraFollower` or `ExtraPackage` before removing `L`'s process?** In `Actor::Kill` / death handling, `ExtraFollower` is **not** removed (followers stop following only on their own AI update via `RemoveFollower`, which may not run if `F` is in another cell or unloaded before `L` loses its process, or if `L` is `disable`d!). Disabling `L` via console `L.disable` removes `L`'s process / unlinks `L` from process lists while preserving `L->m_Extra` intact, giving a clean trigger path for Stage 4.
2. **`pPlayer` `ExtraPackage::pTarg`:** `PlayerCharacter.cpp:1683` only writes `ExtraPackage` if `pPlayer->pCurrentProcess->pCurrentPackage` is non-null (rare, e.g. scripted player package/cutscene). The disabled/processless NPC `L` with `ExtraFollower`/`ExtraPackage` is the primary trigger.

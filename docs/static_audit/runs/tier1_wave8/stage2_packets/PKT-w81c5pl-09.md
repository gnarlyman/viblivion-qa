## EVIDENCE_PACKET: PKT-w81c5pl-09

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81c5pl-09`
- **Merged Stage-1 Leads:** `["w8_1c5_pl-L04"]` *(related ripple `RIP-236`)*
- **Playbook Rule & Axes:** `PB-001`, `PB-002` (`RAW_PTR_LIFETIME`, `TEARDOWN_ORDER`)
- **Primary Location & Symbol:** `src/Oblivion/AI/ProcessLists.cpp:800-855` (`ProcessLists::NullOutActorsPackage`)
- **Impact Class:** `UAF_CRASH`
- **`pr_relation`:** `NONE` *(Sibling to `S-108` (`RIP-236`), which tracks `ReferDestructorNullOut` / `~TESObjectREFR` leaving `ExtraPackage::pTarg` and `ExtraFollower` dangling; this packet covers a distinct pointee (`TESPackage*` in `ExtraPackage::pPack`) and distinct teardown sink (`~TESPackage` / `~AlarmPackage` -> `NullOutActorsPackage`).)*

### Block 2: Defect Claim & Violated Engine Invariant
Whenever a `TESPackage*` (or `AlarmPackage*`) is destroyed, `ProcessLists::NullOutActorsPackage(this)` must scrub every actor's `pCurrentPackage`, `pRunOncePackage`, and `ExtraPackage::pPack` referencing `apPackage`. However, `NullOutActorsPackage` scans exclusively the four active process lists (`i = 0..3`), omitting `TempShouldMoveList` (`i = 4`), `pPlayer` (if ever outside `HIGH`), and all disabled/unloaded/processless persistent actors. Any disabled or processless actor whose `ExtraPackage::pPack` holds a deleted dynamic/created `TESPackage*` retains a dangling pointer that crashes on `save` (`ExtraDataList::SaveGame`) or upon re-enabling (`Actor.cpp:7972`).

### Block 3: Verbatim Primary & Multi-Hop Code Slices

```cpp
// src/Oblivion/AI/ProcessLists.cpp:800-855
void ProcessLists::NullOutActorsPackage(TESPackage* apPackage)
{
    for (SInt32 i = 0; i < 4; i++)
    {
        BSSimpleList<MobileObject*>* plist;
        if (i == 0)
            plist = GetReferenceProcessList(PROCESS_TYPE_HIGH)->GetHead();
        else if (i == 1)
            plist = GetReferenceProcessList(PROCESS_TYPE_MIDDLE_HIGH)->GetHead();
        else if (i == 2)
            plist = GetReferenceProcessList(PROCESS_TYPE_MIDDLE_LOW)->GetHead();
        else
            plist = GetReferenceProcessList(PROCESS_TYPE_LOW)->GetHead();
        while (plist)
        {
            if (plist->IsEmpty())
                break;
            Actor* pactor = 0;
            if (plist->m_item->IsActor())
                pactor = (Actor*)plist->m_item;
            BSSimpleList<Actor*>* ptemp = 0;
            while (pactor)
            {
                TESPackage* pPackageRunning = 0;
                if (pactor->GetCurrentAIProcess())
                    pPackageRunning = pactor->GetCurrentAIProcess()->GetPackageThatIsRunning();
                if (pactor->GetCurrentAIProcess() && pPackageRunning != pactor->GetCurrentAIProcess()->pCurrentPackage)
                {
                    MiddleHighProcess* pProcess = 0;
                    PROCESS_TYPE eLevel = pactor->GetCurrentAIProcess()->GetProcessLevel();
                    if (eLevel >= PROCESS_TYPE_HIGH && eLevel <= PROCESS_TYPE_MIDDLE_HIGH)
                        pProcess = (MiddleHighProcess*)pactor->GetCurrentAIProcess();
                    if (pPackageRunning == apPackage && pProcess)
                        pProcess->pRunOncePackage = 0;
                }
                if (pactor->GetCurrentAIProcess() && pactor->GetCurrentAIProcess()->pCurrentPackage == apPackage)
                {
                    pactor->GetCurrentAIProcess()->pCurrentPackage = 0;
                    if (apPackage->IsInterruptPackage())
                        pactor->RemoveChange(CHANGE_ACTOR_NONSAVED_PACKAGE | CHANGE_ACTOR_INTERRUPT_PACKAGE);
                    if (!pSaveLoadGame->GetLoading())
                        pactor->GetCurrentAIProcess()->CheckforNewPackage(pactor, 1);
                }
                if (pactor->GetExtra()->GetPackageExtra() == apPackage)
                    pactor->GetExtra()->SetPackageExtra(0, 0, 0, 0, 0);
                if (!ptemp || !ptemp->GetItem())
                    break;
                pactor = 0;
                if (ptemp->m_item->IsActor())
                    pactor = ptemp->m_item;
                ptemp = ptemp->m_pkNext;
            }
            plist = plist->m_pkNext;
        }
    }
}
```

```cpp
// src/TESShared/Package.cpp:339-346 & src/Oblivion/AI/AlarmPackage.cpp:532-542
TESPackage::~TESPackage()
{
    bool closing = pDataHandler->GetClearingData();
    if (!closing)
        g_processManager.NullOutActorsPackage(this);
    ...
}

AlarmPackage::~AlarmPackage()
{
#if OBLIVION_VERSION >= OBLIVION_1_2_0214 // 1.2 addition
    bool unloading = pDataHandler->GetClearingData();
    if (!unloading)
        g_processManager.NullOutActorsPackage(this);
#endif
    ...
}
```

```cpp
// src/Oblivion/AI/Actor.cpp:7970-7972 (UAF read of ExtraPackage::pPack when process is recreated)
    if (m_Extra.GetPackageExtra())
    {
        pCurrentProcess->pCurrentPackage = this->m_Extra.GetPackageExtra();
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Destructor Callers | `TESPackage::~TESPackage` (`Package.cpp:343`), `AlarmPackage::~AlarmPackage` (`AlarmPackage.cpp:537`) | `NO` | Sole teardown scrubs for `TESPackage*` invoke `NullOutActorsPackage(this)`. |
| Incomplete Scrub | `ProcessLists::NullOutActorsPackage` (`ProcessLists.cpp:802-844`) | `NO` | Scans only lists `0..3`; skips `TempShouldMoveList`, unlinked `pPlayer`, and all disabled/processless actors holding `ExtraPackage::pPack`. |
| Writers | `Actor.cpp:2109,3059,3831,5150,5210,5335,12053`, `Character.cpp:457,760,895,932`, `TESScriptFunctions.cpp:2931` | `NO` | Unconditionally store `pCurrentProcess->pCurrentPackage` into `ExtraPackage::pPack` via `SetPackageExtra(...)`. |
| UAF Sinks | `Actor.cpp:7970-7972`, `MiddleHighProcess.cpp:5082-5085`, `ExtraDataList::GetSaveSize`/`SaveGame` | `NO` | Dereferences `ExtraPackage::pPack` (virtual calls / `GetFormID()` / `GetIsCreated()`) on save or re-enable. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** Actor `A` runs a created/dynamic `TESPackage*` `P` (e.g., created `PTYPE_WANDER` from `MoveActorsToJailMarker:3317-3334`, or a created interrupt/script package) which gets stashed into `A->m_Extra` (`ExtraPackage::pPack = P`) when another interrupt package preempts it (`SetPackageExtra(pCurrentProcess->pCurrentPackage, ...)`).
- **T1:** `A` is disabled (`A.Disable`), unlinking `A` from `ProcessLists[0..3]` and freeing `A->pCurrentProcess`, while `A->m_Extra` retains `ExtraPackage::pPack == P`.
- **T2:** `P` is destroyed (e.g., `delete P` when no longer referenced by an active process, or `DeleteForm`/OBSE package cleanup), calling `~TESPackage()` -> `g_processManager.NullOutActorsPackage(P)`.
- **T3:** Because `A` is not in lists `0..3`, `NullOutActorsPackage` never visits `A`; `A->m_Extra`'s `ExtraPackage::pPack` remains dangling.
- **T4:** Player saves (`ExtraDataList::SaveGame` reads `pPack->GetFormID()`) or re-enables `A` (`Actor.cpp:7972` assigns freed `P` to `pCurrentProcess->pCurrentPackage`) -> `0xC0000005` UAF under `--guard-heap 1`.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `ProcessLists::ReferDestructorNullOut` (`S-108`, `S-126`) suffers the exact same architectural flaw (scanning only active process lists instead of all actors/forms holding raw pointers in `ExtraDataList`).
- **Sink Call-Site Siblings:** `ProcessLists::NullOutSpectatorPackage` (`ProcessLists.cpp:1471-1501`) scans only `HIGH` and `MIDDLE_HIGH` (`i < 2`).

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- **Key Counter-Argument:** Most `SetPackageExtra` call sites intend to stash non-created `.esp`/`.esm` editor packages (which live until game exit/revert and are not deleted mid-session), and when `A` is disabled, `Disable()` calls `EndInterruptPackage()` which may delete an interrupt package *before* `A` leaves process lists. Triggering `ExtraPackage::pPack` UAF requires a created/dynamic `TESPackage*` to survive in `ExtraPackage::pPack` across `A`'s removal from process lists and then be deleted later (e.g., shared/cloned created package or stacked interrupt/created package). Carbon High should weigh whether this warrants its own `S-n` or merges as a companion fix under `S-108`.

---

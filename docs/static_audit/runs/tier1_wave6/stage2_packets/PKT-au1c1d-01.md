## EVIDENCE_PACKET: PKT-au1c1d-01

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-au1c1d-01`
- **Merged Stage-1 Leads:** `["AU-1C-1d-L01"]`
- **Playbook Rule & Axes:** `PB-001` (`RAW_PTR_LIFETIME`, `SAVELOAD_SYMMETRY`, `TEARDOWN_ORDER`)
- **Primary Location & Symbol:** `src/TESShared/ExtraDataList.cpp:1394-1396` (`ExtraDataList::AddExtraCopy`) & `src/TESShared/ExtraDataObjects.cpp:920-930` (`ExtraTresPassPackage::~ExtraTresPassPackage`)
- **Impact Class:** `UAF_CRASH` (Double-Free + UAF in `SaveGame`/`GetSaveSize`/`HighProcess`)
- **`pr_relation`:** `OVERLAPS_OPEN_PR(#144)_STILL_PRESENT` *(PR `#144` touches `ExtraDataList.cpp` for save corruption fixes, not `AddExtraCopy(EXTRA_TRESPASS_PACKAGE)` or `ExtraTresPassPackage` ownership. Distinct from `S-2`, which tracks `EXTRA_SCRIPT`.)*

### Block 2: Defect Claim & Violated Engine Invariant
`ExtraTresPassPackage` exclusively owns its heap-allocated `TrespassPackage* pPack` and unconditionally destroys it in `~ExtraTresPassPackage()` and `ExtraDataList::RemoveTrespassPackage()`. `ExtraDataList::AddExtraCopy` violates exclusive ownership by shallow-copying the raw `pPack` pointer into a second `ExtraTresPassPackage` node via `SetTrespassPackageExtra(((ExtraTresPassPackage*)apCopy)->pPack)` instead of cloning the package or omitting the transient extra. Once either owner calls `RemoveTrespassPackage()` (cell transition, death, fine payment, `Revert`) or is destroyed, `pPack` is freed while the sibling `ExtraTresPassPackage` retains a dangling pointer—causing UAF on `SaveGame`/`GetSaveSize`/trespass checks and double-free on second teardown. *(Note: the `(DialoguePackage*)` cast in `DeleteForm` is benign because `DeleteForm` takes `TESForm*` and both classes singly inherit from `TESPackage -> TESForm`.)*

### Block 3: Verbatim Primary & Multi-Hop Code Slices

```cpp
// src/TESShared/ExtraDataObjects.h:1352-1363
// CLASS ExtraTresPassPackage. Name src: EXE
class ExtraTresPassPackage : public BSExtraData
{
public:
    // Args src: OR PDB.
    // FUNCTION PC1.2.1 0x0042A1E0 XB1.2.1 ? PC1.2 0x00429FF0 PC1.1 0x004283E0 PC1.0 0x004284E0 XB1.0 ?.
    ExtraTresPassPackage(TrespassPackage* value);
    // FUNCTION PC1.2.1 0x0042A200 XB1.2.1 0x821400D0 PC1.2 0x0042A010 PC1.1 0x00428400 PC1.0 0x00428500 XB1.0 ?.
    virtual ~ExtraTresPassPackage();

    class TrespassPackage* pPack; // 0C. Name src: OR PDB
};
```

```cpp
// src/TESShared/ExtraDataObjects.cpp:920-930
ExtraTresPassPackage::~ExtraTresPassPackage()
{
    if (pPack)
    {
        this->pPack->SetIsCreated(true);
        if (pSaveLoadGame->GetLoading())
            pSaveLoadGame->DeleteForm((DialoguePackage*)pPack);
        else if (pPack)
            delete pPack;
    }
}
```

```cpp
// src/TESShared/ExtraDataList.cpp:1394-1396 (inside ExtraDataList::AddExtraCopy)
    case EXTRA_TRESPASS_PACKAGE:
        SetTrespassPackageExtra(((ExtraTresPassPackage*)apCopy)->pPack);
        break;
```

```cpp
// src/TESShared/ExtraDataList.cpp:1442-1452
void ExtraDataList::CopyList(ExtraDataList* apCopy)
{
    RemoveAllCopyableExtra(true);
    BaseExtraList::ExtraCritSection.Enter("ExtraDataList::CopyList");
    if (apCopy)
    {
        for (BSExtraData* pwork = apCopy->pHead; pwork; pwork = pwork->GetNext())
            AddExtraCopy(pwork);
    }
    BaseExtraList::ExtraCritSection.Leave();
}
```

```cpp
// src/TESShared/ExtraDataList.cpp:3254-3281
void ExtraDataList::SetTrespassPackageExtra(TrespassPackage* apPack)
{
    ExtraTresPassPackage* pExtra = (ExtraTresPassPackage*)GetExtraData(EXTRA_TRESPASS_PACKAGE);
    if (pExtra)
    {
        if (pExtra->pPack)
            delete pExtra->pPack;
        pExtra->pPack = apPack;
    }
    else
        AddExtra(new ExtraTresPassPackage(apPack));
}

void ExtraDataList::RemoveTrespassPackage()
{
    ExtraTresPassPackage* pExtra = (ExtraTresPassPackage*)GetExtraData(EXTRA_TRESPASS_PACKAGE);
    if (!pExtra)
        return;
    pExtra->pPack->SetIsCreated(true);
    if (pSaveLoadGame->GetLoading())
        pSaveLoadGame->DeleteForm((DialoguePackage*)pExtra->pPack);
    else if (pExtra->pPack)
        delete pExtra->pPack;
    pExtra->pPack = 0;
    RemoveExtra(pExtra, true);
}
```

```cpp
// src/TESShared/TESObjectREFR.cpp:5093-5140 (abridged to active control lines around CopyList)
void TESObjectREFR::Copy(TESForm* apCopy)
{
    TESObjectREFR* pCopy = dynamic_cast<TESObjectREFR*>(apCopy);
    if (!pCopy)
        return;
    SetRefPersists(pCopy->GetRefPersists());
    CopyAllComponents(apCopy);
    ...
    m_Extra.CopyList(pCopy->GetExtra());
    SetScale(pCopy->fRefScale);
```

```cpp
// src/OBSE/Commands_Inventory.cpp:380-392 & src/TESShared/TESForm.cpp:1515-1531
static TESForm* CloneForm(TESForm* formToClone)
{
	TESForm* clone = NULL;
	if (formToClone) {
		clone = TESDataHandler::CreateFormOfType((UInt8)formToClone->GetFormType());
		if (clone) {
			clone->Copy(formToClone);
			pDataHandler->AddFormToDataHandler(clone);
			pSaveLoadGame->AddCreatedBaseObject(clone);
		}
	}
	return clone;
}
```

```cpp
// src/TESShared/ExtraDataList.cpp:596-606 & 895-907 (GetSaveSize & SaveGame)
        case EXTRA_TRESPASS_PACKAGE:
        {
            if (aiFlags & CHANGE_ACTOR_EXTRA_TRESPASS_PACKAGE)
            {
                isize += sizeof(UInt32);
                ExtraTresPassPackage* ptrespass = dynamic_cast<ExtraTresPassPackage*>(work);
                if (ptrespass->pPack)
                    isize += ptrespass->pPack->GetSaveSize();
            }
            break;
        }
// ...
        case EXTRA_TRESPASS_PACKAGE:
            if (aiFlags & CHANGE_ACTOR_EXTRA_TRESPASS_PACKAGE)
            {
                pSaveLoadGame->SaveGameData(&cextratype, 1);
                ExtraTresPassPackage* ptrespass = dynamic_cast<ExtraTresPassPackage*>(work);
                UInt32 ipackID = 0;
                if (ptrespass->pPack)
                    ipackID = ptrespass->pPack->GetFormID();
                pSaveLoadGame->SaveNumericID(&ipackID, 4);
                if (ptrespass->pPack)
                    ptrespass->pPack->SaveGame();
            }
            break;
```

```cpp
// src/TESShared/Package.cpp:339-344 & src/Oblivion/AI/ProcessLists.cpp:800-845 (teardown scrub gap)
TESPackage::~TESPackage()
{
    bool closing = pDataHandler->GetClearingData();
    if (!closing)
        g_processManager.NullOutActorsPackage(this);
// ProcessLists::NullOutActorsPackage(TESPackage* apPackage) clears ONLY:
//   pProcess->pRunOncePackage, pCurrentPackage, and ExtraPackage::pPack (line 843-844)
//   — NEVER ExtraTresPassPackage::pPack!
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Creator | `HighProcess::Update` (`HighProcess.cpp:11069-11070`) | `NO` | Allocates `new TrespassPackage` and stores in `pTarget->GetExtra()->SetTrespassPackageExtra(ptrespack)`. |
| Shallow Copy | `ExtraDataList::AddExtraCopy` (`ExtraDataList.cpp:1394-1396`) | `NO` | Passes raw `((ExtraTresPassPackage*)apCopy)->pPack` to `SetTrespassPackageExtra`; aliases ownership. |
| Copy Callers | `ExtraDataList::CopyList` <- `TESObjectREFR::Copy` (`:5139`), `TESObjectREFR::SetExtra` (`:940`), `TESForm::CreateDuplicateForm` (`TESForm.cpp:1523`), OBSE `CloneForm` (`Commands_Inventory.cpp:386`) | `NO` | `IsCopyableExtra` (`ExtraDataList.cpp:4820-4843`) returns `true` for `EXTRA_TRESPASS_PACKAGE`. |
| Free Sinks | `RemoveTrespassPackage` (`ExtraDataList.cpp:3269-3281`), `~ExtraTresPassPackage` (`ExtraDataObjects.cpp:920-930`) | `NO` | Deletes `pPack`; `TESPackage::~TESPackage` calls `NullOutActorsPackage`, which never scrubs `ExtraTresPassPackage`. |
| Deref / Double-Free | `~ExtraTresPassPackage` (`:924-928`), `GetSaveSize` (`:603`), `SaveGame` (`:902-905`), `HighProcess` (`:11058`) | `NO` | Dereferences / double-deletes freed `pPack`. |
| Threading | Main thread (`ExtraCritSection` held in `CopyList`) | `N/A` | Single-threaded main-thread lifetime defect. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..T5`)
- **T0:** Actor `A` (e.g., player or NPC) enters a private interior cell (`pcell`) and is detected trespassing by an NPC (`HighProcess.cpp:11069-11071`). `ptrespack = new TrespassPackage(...)` is attached to `A->m_Extra` via `SetTrespassPackageExtra(ptrespack)`.
- **T1:** `A` is copied via `TESObjectREFR::Copy` (`TESObjectREFR.cpp:5139`, e.g., via OBSE `CloneForm` on a reference or `TESForm::CreateDuplicateForm`), invoking `CopyList` -> `AddExtraCopy(EXTRA_TRESPASS_PACKAGE)` (`ExtraDataList.cpp:1395`). Clone `B` now owns an `ExtraTresPassPackage` with the **same** `TrespassPackage* ptrespack`.
- **T2:** `A` exits the private cell into another private cell (or dies at `Actor.cpp:14443`, pays a fine at `PlayerCharacter.cpp:6719`, or triggers `Revert` at `ExtraDataList.cpp:3999`), calling `A->m_Extra.RemoveTrespassPackage()` (`ExtraDataList.cpp:3269-3281`).
- **T3:** `RemoveTrespassPackage()` calls `delete ptrespack`. `TESPackage::~TESPackage` calls `g_processManager.NullOutActorsPackage(ptrespack)` (`Package.cpp:343`), which clears `pCurrentPackage` and `ExtraPackage`, but leaves `B->m_Extra`'s `ExtraTresPassPackage::pPack` pointing to freed memory.
- **T4:** Under `--guard-heap 1`, the page backing `ptrespack` is immediately unmapped.
- **T5:** Saving the game (`ExtraDataList.cpp:603` `ptrespass->pPack->GetSaveSize()`), spotting `B` (`HighProcess.cpp:11058`), or destroying `B` (`~ExtraTresPassPackage` `ExtraDataObjects.cpp:924` `this->pPack->SetIsCreated(true)` + double `delete pPack`) immediately faults with `0xC0000005`.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:**
  - `EXTRA_SCRIPT` (`ExtraDataList.cpp:1300-1308`): Exact same shallow-copy aliasing bug on `ScriptLocals*`, already tracked as `S-2`.
  - `EXTRA_LOCK`, `EXTRA_TELEPORT`, `EXTRA_MAPMARKER` (`ExtraDataList.cpp:1309-1328`): Properly deep-copy (`new REFR_LOCK`, `new DoorTeleportData`, `new MapMarkerData`).
  - `EXTRA_RUN_ONCE_PACKAGES` (`ExtraDataList.cpp:1397-1404`): Properly clones `RunOncePackage` nodes via `SetRunOnceExtraPackage`.
- **Sink Call-Site Siblings:**
  - `ExtraDataList::RemoveTrespassPackage` (`ExtraDataList.cpp:3274`): Unchecked `pExtra->pPack->SetIsCreated(true)` before `else if (pExtra->pPack)` (safe unless `SetTrespassPackageExtra(0)` is called).
  - `Actor::EndInterruptPackage` (`Actor.cpp:7976-7979`): Calls `m_Extra.RemoveTrespassPackage(); static_cast<TrespassPackage*>(ppack)->iNumberActors = 0;` — safe when guard (`this`) != trespasser (`pTarget`), but would UAF-write `ppack->iNumberActors = 0` immediately if the actor ever holds the same `TrespassPackage*` in both `pCurrentPackage` and `m_Extra`.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
1. **Reachability of `TESObjectREFR::Copy` on live actors:** Standard vanilla gameplay rarely invokes `TESObjectREFR::Copy` on an active `Actor` reference (vanilla `CreateFullActorCopy` copies the `TESNPC` base form via `TESScriptFunctions.cpp:8503`, not the `TESObjectREFR`). Reachability therefore depends on `TESForm::CreateDuplicateForm` / OBSE `CloneForm` (which is built into `Oblivion64.exe` and accepts any `TESForm*` including `TESObjectREFR*`) or `TESObjectREFR::SetExtra` (`TESObjectREFR.cpp:940`). Stage-3 should evaluate whether `CloneForm` on a trespassing `ACHR` reference (or `ExtraDataList::CopyList` via inventory/ref copy) makes this cleanly reproducible in `Oblivion64.exe`.
2. **`TESSaveLoadGame::DeleteForm((DialoguePackage*)pPack)` cast:** Verified benign (`DeleteForm` accepts `TESForm*`, single inheritance). Do not treat the cast itself as a bug.

---

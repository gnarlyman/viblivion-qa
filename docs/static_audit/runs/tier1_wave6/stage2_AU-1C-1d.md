# Stage-2 Investigation Report — Audit Unit `AU-1C-1d` (`ExtraDataObjects.{h,cpp}`)

## Part 1: `stage2_decisions.json`

```json
{
  "cluster_id": "au1c1d",
  "killed_leads": [
    {
      "lead_id": "AU-1C-1d-L03",
      "status": "KILLED_STAGE2",
      "reason": "FP_MATCH",
      "fp_filter_id": "FP-004",
      "dormant_shunt": true,
      "kill_proof": "src/TESShared/ExtraDataList.cpp:3510-3519 & src/TESShared/ExtraDataObjects.cpp:1257-1260 — sole caller of new ExtraRunOncePacks is SetRunOnceExtraPackage, which immediately invokes AddRunOncePack allocating pPackageList = new BSSimpleList<RunOncePackage*>; pPackageList is never nulled before ~ExtraRunOncePacks(). Separately, src/SDK/BSMemory/MemoryHeap.h:8 & MemoryHeap.cpp:955-1012 prove global operator delete routes to g_formHeap/GuardHeap/CanaryHeap/free, matching FormHeap_Allocate for POD RunOncePackage."
    },
    {
      "lead_id": "AU-1C-1d-L04",
      "status": "KILLED_STAGE2",
      "reason": "FP_MATCH",
      "fp_filter_id": "FP-004",
      "dormant_shunt": true,
      "kill_proof": "src/Oblivion/AI/Actor.cpp:6413-6415 & 6429-6431 — exhaustive cross-tree grep proves ExtraDataList::AddFriendHit has only two runtime callers, both strictly gated on apAttacker == pPlayer (immortal 0x14 player ref until WinMain exit). ExtraDataList::InitLoadGame (src/TESShared/ExtraDataList.cpp:6092-6111) resolves and prunes missing saved IDs on load."
    },
    {
      "lead_id": "AU-1C-1d-L05",
      "status": "KILLED_STAGE2",
      "reason": "FP_MATCH",
      "fp_filter_id": "FP-004",
      "dormant_shunt": true,
      "kill_proof": "src/Oblivion/AI/Actor.cpp:6413-6431 & src/TESShared/ExtraDataObjects.cpp:366-383, 407-449 — because AddFriendHit is only ever called with apAttacker == pPlayer and deduplicates by pRef, pListHits holds at most 1 entry in gameplay, so IncrementTimers' reset-then-advance (lines 444-447) terminates cleanly after emptying the single node (dormant for >=2 entries). RemoveFriendHit (line 416) does leak 16 B sizeof(FriendHit) without delete pelm on hostile transition, a non-crashing tiny leak outside PB-001..PB-012."
    },
    {
      "lead_id": "AU-1C-1d-L06",
      "status": "KILLED_STAGE2",
      "reason": "FP_MATCH",
      "fp_filter_id": "FP-004",
      "dormant_shunt": true,
      "kill_proof": "src/TESShared/ExtraDataList.cpp:2062, 1423, 2345-2354 & src/TESShared/TESObjectCELL.cpp:5380 — ExtraXTarget::pTarget is populated only from .esp/.esm XTRG records (resolved/pruned in InitItem) and AddExtraCopy; not written by scripts/OBSE and not serialized to .ess (line 1868 is CS Save()). Plugin-loaded TESObjectREFRs remain allocated until TESDataHandler::ClearData()."
    },
    {
      "lead_id": "AU-1C-1d-L08",
      "status": "KILLED_STAGE2",
      "reason": "FP_MATCH",
      "fp_filter_id": "FP-004",
      "dormant_shunt": true,
      "kill_proof": "src/TESShared/ExtraDataList.cpp:1998, 2320-2329 & src/OBSE/Commands_Actor.cpp:358-360 — ExtraMerchantContainer::pContainer is populated only from .esp/.esm XMRC records and TESObjectREFR::Copy; OBSE Cmd_SetMerchantContainer_Execute casts TESObjectREFR* thisObj to TESNPC* via dynamic_cast which always fails and returns early. Plugin refs live until ClearData()."
    },
    {
      "lead_id": "AU-1C-1d-L09",
      "status": "KILLED_STAGE2",
      "reason": "GUARD_PROVEN",
      "fp_filter_id": "FP-CANDIDATE: Bidirectional TESObjectREFR::~TESObjectREFR scrub clears both ExtraItemDropper and ExtraDroppedItemList.",
      "dormant_shunt": false,
      "kill_proof": "src/TESShared/TESObjectREFR.cpp:3226-3235 — TESObjectREFR::~TESObjectREFR unconditionally calls pdropper->m_Extra.RemoveDroppedItem(this) and clears pItem->m_Extra.SetItemDropper(0) for every entry in DroppedItemList; mirrored in TESObjectCELL.cpp:2220-2224, 5393-5426, ProcessLists.cpp:1885-1891, and ExtraDataList.cpp:4052, 4060-4069."
    },
    {
      "lead_id": "AU-1C-1d-L10",
      "status": "KILLED_STAGE2",
      "reason": "GUARD_PROVEN",
      "fp_filter_id": "FP-CANDIDATE: Bidirectional TESObjectREFR::~TESObjectREFR scrub clears both ExtraEnableStateParent and ExtraEnableStateChildren.",
      "dormant_shunt": false,
      "kill_proof": "src/TESShared/TESObjectREFR.cpp:3216-3225 — TESObjectREFR::~TESObjectREFR unconditionally calls pparent->m_Extra.RemoveEnableStateChild(this) and clears pchildref->SetEnableStateParent(0) for every entry in ChildList; InitItem (ExtraDataList.cpp:2287-2308) validates parent resolution and loop freedom."
    },
    {
      "lead_id": "AU-1C-1d-L13",
      "status": "KILLED_STAGE2",
      "reason": "FP_MATCH",
      "fp_filter_id": "FP-004",
      "dormant_shunt": true,
      "kill_proof": "src/TESShared/ExtraDataList.cpp:2639-2667, 3457-3469, 4203-4204, 4273, 4283, 4462, 4594-4596, 4703-4707, 4941-4955 — SetStartingWorldOrCell(0)/SetOwnership(0)/SetGlobal(0)/SetPersistentCell(0) all remove the extra node; LoadGame validates non-null dynamic_cast before storing (so line 1155 pStartingWorldOrCell->GetFormID() is always non-null); all 6 fields reference .esm/.esp base forms/cells/worldspaces that live until TESDataHandler::ClearData()."
    },
    {
      "lead_id": "AU-1C-1d-L14",
      "status": "KILLED_STAGE2",
      "reason": "FP_MATCH",
      "fp_filter_id": "FP-004",
      "dormant_shunt": true,
      "kill_proof": "src/TESShared/ExtraDataList.cpp:3867-3875 — sole caller of new ExtraLastFinishedSequence is SetLastFinishedSequence, which checks if (apSequenceName) before construction; pLastSequenceName is therefore always a valid non-null heap string."
    },
    {
      "lead_id": "AU-1C-1d-L15",
      "status": "KILLED_STAGE2",
      "reason": "FP_MATCH",
      "fp_filter_id": "FP-004",
      "dormant_shunt": true,
      "kill_proof": "src/TESShared/ExtraDataList.cpp:1897, 2605-2622, 4982-4996, 5002-5025, 1313, 4221; src/TESShared/TESObjectREFR.cpp:1978; src/OBSE/Commands_MiscReference.cpp:152 — SetTeleportPtr and SetMapMarkerPtr remove the extra on null; all 4 callers of SetLockPtr and ExtraDataList.cpp:1897 unconditionally pass a newly allocated non-null REFR_LOCK*."
    }
  ],
  "survived_packets": [
    "PKT-au1c1d-01",
    "PKT-au1c1d-02",
    "PKT-au1c1d-03",
    "PKT-au1c1d-04",
    "PKT-au1c1d-05"
  ]
}
```

---

## Part 2: Self-Contained 7-Block Evidence Packets

---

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

## EVIDENCE_PACKET: PKT-au1c1d-02

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-au1c1d-02`
- **Merged Stage-1 Leads:** `["AU-1C-1d-L02"]`
- **Playbook Rule & Axes:** `PB-001` (`RAW_PTR_LIFETIME`, `TEARDOWN_ORDER`, `SAVELOAD_SYMMETRY`)
- **Primary Location & Symbol:** `src/Oblivion/Dialogue/MenuTopic.cpp:458-466` (`MenuTopicManager::FillTopicList`) & `src/TESShared/ExtraDataObjects.cpp:208-217` (`ExtraInfoGeneralTopic::~ExtraInfoGeneralTopic`)
- **Impact Class:** `UAF_CRASH` (Immediate Dangling `MenuTopic*` -> UAF & Double-Free)
- **`pr_relation`:** `OVERLAPS_OPEN_PR(#144)_STILL_PRESENT` *(PR `#144` touches `ExtraDataList.cpp`, not `MenuTopic.cpp` or `ExtraInfoGeneralTopic`. Note: Stage 1's narrow null-deref claim at `ExtraDataObjects.cpp:210` is `FP-004`, superseded by this caller-induced UAF/double-free discovered during Stage-2 closure.)*

### Block 2: Defect Claim & Violated Engine Invariant
`ExtraInfoGeneralTopic::pInfoGen` holds an owning raw `MenuTopic*` pointer that `MenuTopicManager::ClearTopicList` explicitly skips deleting (`if (!bGeneralTopic) delete ...`) so `~ExtraInfoGeneralTopic()` remains the sole owner. In `MenuTopicManager::FillTopicList`, when Rumors topic `0xD7` matches a non-`SayOnce` `TESTopicInfo` whose `MenuTopic` has no non-empty responses (`!pMenuTopic->FirstResponse()`, or is already in `lTopics`), line 462 stores `pMenuTopic` in `pSpeaker`'s `ExtraInfoGeneralTopic`, and **4 lines later** line 466 immediately executes `delete pMenuTopic` without clearing `ExtraInfoGeneralTopic`. Any subsequent dialogue reopen, `.ess` save, or actor teardown dereferences/writes/double-frees the freed `MenuTopic*`.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

```cpp
// src/TESShared/ExtraDataObjects.h:443-453
class ExtraInfoGeneralTopic : public BSExtraData
{
public:
    ExtraInfoGeneralTopic(MenuTopic* value);
    virtual ~ExtraInfoGeneralTopic();

    MenuTopic* pInfoGen;     // 0C. Name src: OR PDB
};
```

```cpp
// src/TESShared/ExtraDataObjects.cpp:208-217
ExtraInfoGeneralTopic::~ExtraInfoGeneralTopic()
{
    pInfoGen->bGeneralTopic = false;
    MenuTopic* owned = this->pInfoGen;
    if (owned)
    {
        owned->~MenuTopic();
        operator delete(owned);
    }
}
```

```cpp
// src/Oblivion/Dialogue/MenuTopic.cpp:48-59 & 92-98 & 223-227
MenuTopic::~MenuTopic()
{
    if (!bGeneralTopic)
    {
        BSSimpleList<DialogueResponse*>* pList = (BSSimpleList<DialogueResponse*>*)&lResponses;
        while (pList && !pList->IsEmpty())
        {
            delete pList->m_item;
            pList->RemoveHead();
        }
    }
}
// Inside MenuTopic::MenuTopic(...) (lines 92-98):
    if (apTopic->GetFormID() == 0xD7)
    {
        bGeneralTopic = true;
        bTopicIsChoice = 0;
    }
    else
        bGeneralTopic = false;
// MenuTopic::FirstResponse (lines 223-227):
bool MenuTopic::FirstResponse()
{
    pCurrentResponse = &lResponses;
    return pCurrentResponse && pCurrentResponse->m_item;
}
```

```cpp
// src/Oblivion/Dialogue/MenuTopic.cpp:434-468 (MenuTopicManager::FillTopicList)
        if (pTopic->GetFormID() == 0xD7 && !pactor->HasNoRumors())
        {
            MenuTopic* pGreeting = ((TESObjectREFR*)this->pSpeaker)->GetExtra()->GetInfoGeneralTopic((TESObjectREFR*)this->pSpeaker);
            if (pGreeting && !bGreeting)
            {
                if (pGreeting->FirstResponse() && !bGreeting && !this->lTopics.IsInList(pGreeting))
                    lTopics.Append(pGreeting);
                bGreeting = true;
            }
        }
        bool bDispositionFailure = false;
        TESTopicInfo* pInfo = pTopic->GetMatchingInfo(bDispositionFailure, (TESObjectREFR*)this->pSpeaker, pPlayer);
        if (!pInfo)
            continue;
        TESQuest* pQuest = pTopic->GetOwnerQuest(pInfo);
        bool bStore = false;
        bool bAdd = true;
        if (pTopic->GetFormID() == 0xD7)
        {
            if (!bGreeting && !pactor->HasNoRumors())
                bStore = true;
            else
                bAdd = false;
        }
        MenuTopic* pMenuTopic = 0;
        if (bAdd)
            pMenuTopic = new MenuTopic(pQuest, pTopic, pInfo, (TESObjectREFR*)this->pSpeaker, bDispositionFailure);
        if (bStore && !pMenuTopic->GetInfo()->IsSayOnce())
            ((TESObjectREFR*)this->pSpeaker)->GetExtra()->SetInfoGeneralTopic(pMenuTopic);
        if (bAdd && pMenuTopic->FirstResponse() && !lTopics.IsInList(pMenuTopic))
            lTopics.Append(pMenuTopic);
        else if (pMenuTopic)
            delete pMenuTopic;
    }
}
```

```cpp
// src/TESShared/ExtraDataList.cpp:697-703, 1167-1176 & 6148-6170
        case EXTRA_INFO_GENERAL_TOPIC:
        {
            ExtraInfoGeneralTopic* pinfoGeneralTopic = dynamic_cast<ExtraInfoGeneralTopic*>(work);
            if (pinfoGeneralTopic->pInfoGen)
                isize += pinfoGeneralTopic->pInfoGen->GetSaveSize();
            break;
        }
// SaveGame (lines 1167-1176):
        case EXTRA_INFO_GENERAL_TOPIC:
        {
            ExtraInfoGeneralTopic* pinfoGeneralTopic = dynamic_cast<ExtraInfoGeneralTopic*>(work);
            if (pinfoGeneralTopic->pInfoGen)
            {
                pSaveLoadGame->SaveGameData(&cextratype, 1);
                pinfoGeneralTopic->pInfoGen->SaveGame();
            }
            break;
        }
// SetInfoGeneralTopic & GetInfoGeneralTopic (lines 6148-6170):
void ExtraDataList::SetInfoGeneralTopic(MenuTopic* apItem)
{
    ExtraInfoGeneralTopic* pextra = (ExtraInfoGeneralTopic*)GetExtraData(EXTRA_INFO_GENERAL_TOPIC);
    if (!pextra)
        AddExtra(new ExtraInfoGeneralTopic(apItem));
    else
        pextra->pInfoGen = apItem;
}

MenuTopic* ExtraDataList::GetInfoGeneralTopic(TESObjectREFR* apSpeaker)
{
    MenuTopic* pItem = 0;
    ExtraInfoGeneralTopic* pextra = (ExtraInfoGeneralTopic*)GetExtraData(EXTRA_INFO_GENERAL_TOPIC);
    if (pextra)
    {
        pItem = pextra->pInfoGen;
        if (pItem && pItem->GetResponseListEmpty())
            pItem->FillResponseList(pItem->pQuest, pItem->pTopic, pItem->GetInfo(), apSpeaker);
    }
    return pItem;
}
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Writer + Immediate Free | `MenuTopicManager::FillTopicList` (`MenuTopic.cpp:461-466`) | `NO` | Stores `pMenuTopic` in `ExtraInfoGeneralTopic`, then `delete pMenuTopic` if `!pMenuTopic->FirstResponse()` without removing `EXTRA_INFO_GENERAL_TOPIC`. |
| Overwrite Leak | `ExtraDataList::SetInfoGeneralTopic` (`ExtraDataList.cpp:6148-6155`) | `NO` | Overwrites existing `pextra->pInfoGen = apItem` without freeing prior owned `MenuTopic*`. |
| Load Writer | `ExtraDataList::LoadGame` (`ExtraDataList.cpp:4734-4747`) | `YES` | Only calls `SetInfoGeneralTopic` when `pmenuTopic->GetInfo()` is non-null; otherwise deletes locally. |
| Save / Size Deref | `ExtraDataList::GetSaveSize` (`:701`), `SaveGame` (`:1173`) | `NO` | Calls `pInfoGen->GetSaveSize()` (`strlen(cTopicText.m_data)`) and `SaveGame()` on freed `MenuTopic*`. |
| Reopen Deref | `ExtraDataList::GetInfoGeneralTopic` (`:6166-6167`) | `NO` | Reads `pItem->GetResponseListEmpty()` and calls `FillResponseList` on freed `MenuTopic*`. |
| Teardown Double-Free | `~ExtraInfoGeneralTopic` (`ExtraDataObjects.cpp:208-217`) | `NO` | Writes `pInfoGen->bGeneralTopic = false` into freed memory, runs `~MenuTopic()`, and double-`operator delete`s `owned`. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..T5`)
- **T0:** A plugin (or quest state) provides a matching Rumors (`0x000000D7`) `TESTopicInfo` whose `SayOnce` flag is clear and whose response text is empty (`cResponseText.Length() == 0`), causing `MenuTopic::FillResponseList` (`MenuTopic.cpp:75`) to append zero `DialogueResponse*` entries (`lResponses` empty).
- **T1:** Player initiates dialogue with an NPC (`pSpeaker`) who does not yet have `EXTRA_INFO_GENERAL_TOPIC` and does not have `HasNoRumors()`.
- **T2:** `MenuTopicManager::FillTopicList` (`MenuTopic.cpp:451-462`) sets `bStore = true`, `bAdd = true`, allocates `pMenuTopic = new MenuTopic(...)` (with `lResponses` empty and `bGeneralTopic = true`), and attaches it to `pSpeaker` via `SetInfoGeneralTopic(pMenuTopic)`.
- **T3:** Line 463 evaluates `pMenuTopic->FirstResponse()`, which returns `false` because `lResponses.m_item == 0`. Control falls into lines 465-466 (`else if (pMenuTopic) delete pMenuTopic;`), freeing `pMenuTopic` while `pSpeaker->m_Extra` retains `ExtraInfoGeneralTopic::pInfoGen == pMenuTopic`.
- **T4:** Under `--guard-heap 1`, the page backing `pMenuTopic` is unmapped immediately.
- **T5:** Player closes dialogue and executes `save` (or talks to `pSpeaker` again, or loads a save triggering `Revert` -> `RemoveExtra(EXTRA_INFO_GENERAL_TOPIC)`): `ExtraDataList::GetSaveSize` (`:701`), `GetInfoGeneralTopic` (`:6166`), or `~ExtraInfoGeneralTopic` (`ExtraDataObjects.cpp:210`) immediately faults with `0xC0000005`.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:**
  - `ExtraDataObjects.cpp:210` (`pInfoGen->bGeneralTopic = false` before `if (owned)`): Proven `FP-004` for nullptr (both callers pass non-null `new MenuTopic`), but **actively amplifies** the UAF into an immediate write-after-free + double-free when `MenuTopic.cpp:466` frees `pInfoGen`.
  - `MenuTopicManager::ClearTopicList` (`MenuTopic.cpp:261-262`): Correctly skips `delete` when `bGeneralTopic == true`, confirming `ExtraInfoGeneralTopic` is meant to be the sole owner—making line 466's unconditional `delete pMenuTopic` an explicit ownership bug.
  - `MenuTopicManager::Initialize` (`MenuTopic.cpp:346-347`): Only handles greeting topic, never calls `SetInfoGeneralTopic`.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
1. **Vanilla `Oblivion.esm` Rumor `INFO`s:** In unmodded `Oblivion.esm`, most Rumors (`0xD7`) `INFO` entries have non-empty response text, so `FirstResponse()` normally returns `true` (meaning a minimal `.esp` with an empty-response Rumors `INFO` is the cleanest deterministic Stage-4 repro, unless a vanilla Rumors `INFO` with empty text exists).
2. **Duplicate `0xD7` in `pPlayer->GetTopicList()`:** Even with non-empty response text, `bGreeting` is set to `true` only on line 441 (when `GetInfoGeneralTopic` already existed); if `0xD7` ever appears twice in `apList` on a fresh NPC, the second iteration sees `bGreeting == false` and `bStore == true`, allocates a new `pMenuTopic`, overwrites `pextra->pInfoGen` (leaking the first), and if somehow already in `lTopics` would delete it (unlikely since pointer differs). Empty-response Rumor `INFO` is the direct, deterministic trigger.

---

## EVIDENCE_PACKET: PKT-au1c1d-03

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-au1c1d-03`
- **Merged Stage-1 Leads:** `["AU-1C-1d-L07"]`
- **Playbook Rule & Axes:** `PB-001`, `PB-011` (`RAW_PTR_LIFETIME`, `OBSE_RUNTIME`)
- **Primary Location & Symbol:** `src/TESShared/ExtraDataObjects.h:1331-1342` (`ExtraTravelHorse::pHorse`), `src/OBSE/Commands_MiscReference.cpp:83-119` (`Cmd_GetTravelHorse_Execute` / `Cmd_SetTravelHorse_Execute`), & `src/Oblivion/AI/ProcessLists.cpp:3604-3605` (`ProcessLists::ReferDestructorNullOut`)
- **Impact Class:** `UAF_CRASH` (plus `NULL_DEREF_CRASH` on `SetTravelHorse 0`)
- **`pr_relation`:** `OVERLAPS_OPEN_PR(#71)_STILL_PRESENT` *(PR `#71` touches `OBSE/Commands_MiscReference.cpp` for expanded plugin limits, not `SetTravelHorse`/`GetTravelHorse` or `ReferDestructorNullOut`.)*

### Block 2: Defect Claim & Violated Engine Invariant
`ExtraTravelHorse::pHorse` stores a raw non-refcounted `TESObjectREFR*` pointing to an NPC's travel horse, yet **no teardown sink anywhere in `Oblivion64.exe` scrubs `EXTRA_TRAVELHORSE`** (`ProcessLists::ReferDestructorNullOut` only calls `pactor->SetHorse(0)`, which clears `Character::pHorseRider` and never touches `ExtraTravelHorse`). Native x64 OBSE `SetTravelHorse` (built into `Oblivion64.exe`) allows assigning any `0xFFxxxxxx` spawned/summoned/leveled horse reference (or `NULL`!) directly to `ExtraTravelHorse::pHorse`. Purging the `0xFFxxxxxx` horse via `pcb` / cell unload frees the `TESObjectREFR*`, arming an immediate `0xC0000005` UAF crash in AI horse checks (`LowProcess`, `FleePackage`, `Actor`) and `GetTravelHorse`/`SetTravelHorse`; additionally, passing `0` to `SetTravelHorse` leaves `pHorse == NULL`, crashing `GetTravelHorse`/`SetTravelHorse` on unchecked `xHorse->pHorse->GetFormID()`.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

```cpp
// src/TESShared/ExtraDataObjects.h:1331-1342
// CLASS ExtraTravelHorse. Name src: EXE
class ExtraTravelHorse : public BSExtraData
{
public:
    ExtraTravelHorse();
    virtual bool Compare(BSExtraData* other);

    TESObjectREFR* pHorse; // 0C. Name src: OR PDB
};
```

```cpp
// src/OBSE/Commands_MiscReference.cpp:83-119
static bool Cmd_GetTravelHorse_Execute(COMMAND_ARGS)
{
	result = 0;
	UInt32* refResult = (UInt32*)&result;
	if (!thisObj) return true;

	ExtraTravelHorse* xHorse = GetXData<ExtraTravelHorse>(thisObj->GetExtra(), EXTRA_TRAVELHORSE);
	if (xHorse)
		*refResult = xHorse->pHorse->GetFormID();
	return true;
}

static bool Cmd_SetTravelHorse_Execute(COMMAND_ARGS)
{
	UInt32* refResult = (UInt32*)&result;
	*refResult = 0;

	if (!thisObj) return true;
	TESObjectREFR* objectRef = NULL;
	if (!ExtractArgs(PASS_EXTRACT_ARGS, &objectRef))
		return true;
	if (!thisObj || thisObj->GetFormType() != kFormType_ACHR) return true;	//only NPCs may have travel horses

	ExtraTravelHorse* xHorse = GetXData<ExtraTravelHorse>(thisObj->GetExtra(), EXTRA_TRAVELHORSE);
	if (xHorse) {
		*refResult = xHorse->pHorse->GetFormID();
		xHorse->pHorse = objectRef;
	}
	else
	{
		xHorse = new ExtraTravelHorse();
		xHorse->pHorse = objectRef;
		thisObj->GetExtra()->AddExtra(xHorse);
	}

	return true;
}
```

```cpp
// src/Oblivion/AI/ProcessLists.cpp:3604-3605 & src/Oblivion/AI/Character.cpp:624-629
// Inside ProcessLists::ReferDestructorNullOut(TESObjectREFR* apActor):
            if (pactor->GetHorse() == apActor)
                pactor->SetHorse(0);
// Character::SetHorse ONLY clears pHorseRider, NEVER ExtraTravelHorse:
void Character::SetHorse(Creature* apHorse)
{
    Actor* phorse = pHorseRider;
    this->pHorseRider = apHorse;
    if (apHorse || !phorse)
        return;
```

```cpp
// src/Oblivion/AI/LowProcess.cpp:2278-2300 (dereference sink on AI update)
    TESPackage* ppack = apActor->GetCurrentPackage();
    TESObjectREFR* ptravelhorse = apActor->GetExtra()->GetTravelHorse();
    Actor* phorse = 0;
    if (ptravelhorse && ptravelhorse->IsActor())
        phorse = (Actor*)ptravelhorse;
...
    if (ppack->GetHorseFlag() || close)
    {
        if (ptravelhorse && phorse && phorse->GetCurrentAIProcess() && !phorse->IsDead(false) && !phorse->GetRider())
        {
            ptravelhorse->GetExtra()->SetOwnership(apActor->GetObjectReference());
```

```cpp
// src/Oblivion/AI/FleePackage.cpp:399-410 (dereference sink on flee)
NiPoint3 FleePackage::CalculateFleePointInterior(Actor* apActor, Actor* aptarget, bool abusedoor)
{
    if (apActor->GetTravelHorse() && !apActor->GetHorse())
    {
        TESObjectREFR* ptravelhorse = apActor->GetTravelHorse();
        Actor* phorse = dynamic_cast<Actor*>(ptravelhorse);
        if (ptravelhorse && phorse && phorse->GetCurrentAIProcess())
        {
            ptravelhorse->GetExtra()->SetOwnership(apActor->GetObjectReference());
            if (ptravelhorse->GetWorldSpace() == apActor->GetWorldSpace() && !ptravelhorse->IsDead(false)
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| OBSE Writer | `Cmd_SetTravelHorse_Execute` (`OBSE/Commands_MiscReference.cpp:95-119`) | `NO` | Allows any `0xFFxxxxxx` ref or `NULL`; bypasses `ExtraDataList::SetTravelHorse(0)` removal; unchecked `xHorse->pHorse->GetFormID()` on line 108. |
| Plugin Loader | `ExtraDataList::Load` / `InitItem` (`ExtraDataList.cpp:2146, 2330-2343`) | `YES` | Resolves `.esp` `XHRS` ref and removes extra if missing or `!horse->IsHorse()`. |
| Actor Teardown | `Actor::~Actor` (`Actor.cpp:11069`) -> `ReferDestructorNullOut` (`ProcessLists.cpp:3604-3605`) | `NO` | Only clears `Character::pHorseRider` via `SetHorse(0)`, never `EXTRA_TRAVELHORSE`. |
| Ref Teardown | `TESObjectREFR::~TESObjectREFR` (`TESObjectREFR.cpp:3208-3260`) | `NO` | Does not scrub `EXTRA_TRAVELHORSE` on any actor. |
| AI / OBSE Readers | `LowProcess.cpp:2281`, `FleePackage.cpp:404`, `Actor.cpp:2555`, `Commands_MiscReference.cpp:91,108` | `NO` | Virtual calls (`IsActor()`, `dynamic_cast<Actor*>`, `GetFormID()`) on freed/null `pHorse`. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..T5`)
- **T0 (UAF path):** Spawn a temporary `0xFFxxxxxx` horse via `player.placeatme <HorseBaseID> 1` (e.g. `00023DE7`) in an interior/exterior cell next to a persistent NPC `N`.
- **T1:** Assign it as `N`'s travel horse via built-in OBSE command `N.SetTravelHorse <horseRefID>` (`OBSE/Commands_MiscReference.cpp:113-115`). `N->m_Extra` now holds `ExtraTravelHorse::pHorse = horseRef`.
- **T2:** Kill the spawned horse (`<horseRefID>.kill`), travel away (`coc TestingHall`), and run `pcb` (or cell reset) so `UnLoadAllTempData` deletes the `0xFFxxxxxx` horse (`Actor::~Actor` -> `ReferDestructorNullOut`).
- **T3:** `ReferDestructorNullOut` skips `N`'s `ExtraTravelHorse::pHorse`. Under `--guard-heap 1`, the page backing `horseRef` is unmapped.
- **T4:** Execute `N.GetTravelHorse` (`OBSE/Commands_MiscReference.cpp:91`) or wait for `N`'s AI tick (`LowProcess.cpp:2281` `ptravelhorse->IsActor()`) / flee (`FleePackage.cpp:404` `dynamic_cast<Actor*>(ptravelhorse)`): immediate `0xC0000005` UAF crash!
- **T0-alt (Null deref path):** Execute `N.SetTravelHorse 0` followed by `N.GetTravelHorse` (or a second `N.SetTravelHorse`) -> immediate `0xC0000005` null read at `Commands_MiscReference.cpp:91` / `:108`.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:**
  - `ExtraXTarget::pTarget` (`AU-1C-1d-L06`): No OBSE/script setter; `.esp`-only (`KILLED_STAGE2`).
  - `ExtraMerchantContainer::pContainer` (`AU-1C-1d-L08`): OBSE `SetMerchantContainer` (`OBSE/Commands_Actor.cpp:359`) is dead (`dynamic_cast<TESNPC*>(thisObj)` always fails); `.esp`-only (`KILLED_STAGE2`).
  - `ExtraRandomTeleportMarker::pMarker` (`AU-1C-1d-L11`): No OBSE/script setter; `.esp`-only.
- **Sink Call-Site Siblings:**
  - `ExtraDataList::SetTravelHorse` (`ExtraDataList.cpp:5671-5687`) correctly calls `RemoveExtra(EXTRA_TRAVELHORSE)` on `apRef == 0`, proving `Cmd_SetTravelHorse_Execute` bypassing it is an OBSE bug (`PB-011`) on top of the missing `ReferDestructorNullOut` scrub (`PB-001`).

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
1. **Vanilla-only vs OBSE reachability:** Without OBSE `SetTravelHorse`, `ExtraTravelHorse` is only populated from `.esm`/`.esp` `XHRS` subrecords pointing to persistent plugin horses (which live until `TESDataHandler::ClearData()`). However, OBSE is natively integrated into `Oblivion64.exe` and `PB-011` explicitly covers native OBSE command hazards; both the UAF (spawned horse + `pcb`) and the null deref (`SetTravelHorse 0`) are directly triggerable from the console in unmodified `Oblivion64.exe` with zero `.esp` mods!
2. **Whether `ExtractArgs` accepts `0` for `SetTravelHorse`:** Even if `ExtractArgs` rejects literal `0` in console syntax, an uninitialized/zero script `ref` variable passed to `SetTravelHorse refVar` yields `objectRef == NULL` (while the `0xFFxxxxxx` `PlaceAtMe` + `pcb` UAF requires no null argument at all).

---

## EVIDENCE_PACKET: PKT-au1c1d-04

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-au1c1d-04`
- **Merged Stage-1 Leads:** `["AU-1C-1d-L11"]`
- **Playbook Rule & Axes:** `PB-001` (`RAW_PTR_LIFETIME`)
- **Primary Location & Symbol:** `src/TESShared/ExtraDataObjects.h:12-23` (`ExtraAction::pActionRef`), `src/TESShared/TESObjectREFR.cpp:7804-7805` (`TESObjectREFR::Activate`), `src/TESShared/Havok/TESTrapListener.cpp:608-612`, & `src/TESShared/TESScriptFunctions.cpp:3412-3424` (`Script::GetActionRefFunction`)
- **Impact Class:** `UAF_CRASH` (Zero-Mod Vanilla UAF via `GetActionRef` / `Activate`)
- **`pr_relation`:** `OVERLAPS_OPEN_PR(#144)_STILL_PRESENT` *(PR `#144` touches `ExtraDataList.cpp`, not `ExtraAction::pActionRef` or `ReferDestructorNullOut`.)*

### Block 2: Defect Claim & Violated Engine Invariant
`ExtraAction::pActionRef` caches a raw, non-refcounted `TESObjectREFR*` pointing to the last reference that activated a scripted object (`TESObjectREFR::Activate`) or triggered a Havok trap (`TESTrapListener`). That raw pointer is **never cleared after script execution completes** (`SetActionRef(0)` has zero callers in the entire codebase) and is **never scrubbed by any teardown sink** (`TESObjectREFR::~TESObjectREFR`, `Actor::~Actor`, `ProcessLists::ReferDestructorNullOut`, or `UnLoadAllTempData`). When a `0xFFxxxxxx` spawned/summoned actor or temporary item activates a scripted reference or triggers a trap and is subsequently destroyed (`pcb` / summon expiry / cell unload), `ExtraAction::pActionRef` dangles permanently on the target reference—causing a deterministic `0xC0000005` UAF crash in `GetActionRef` (`TESScriptFunctions.cpp:3418`) or scripted `Activate` (`TESScriptFunctions.cpp:470`).

### Block 3: Verbatim Primary & Multi-Hop Code Slices

```cpp
// src/TESShared/ExtraDataObjects.h:12-23
class ExtraAction : public BSExtraData
{
public:
    ExtraAction();
    virtual bool Compare(BSExtraData* other);

    UInt8 eAction; // 0C. Name src: OR PDB
    TESObjectREFR* pActionRef; // 10. Name src: OR PDB
};
```

```cpp
// src/TESShared/ExtraDataList.cpp:3026-3044 & 5315-5321
void ExtraDataList::SetActionRef(TESObjectREFR* apRefIn)
{
    ExtraAction* pExtra = (ExtraAction*)GetExtraData(EXTRA_ACTION);
    if (!pExtra)
    {
        if (apRefIn)
            pExtra = SetActionPtr();
    }
    else
    {
        if (pExtra->eAction == 1 && !apRefIn)
        {
            RemoveExtra(pExtra, true);
            return;
        }
    }
    if (pExtra)
        pExtra->pActionRef = apRefIn;
}

TESObjectREFR* ExtraDataList::GetActionRef()
{
    ExtraAction* pExtra = (ExtraAction*)GetExtraData(EXTRA_ACTION);
    if (!pExtra)
        return 0;
    return pExtra->pActionRef;
}
```

```cpp
// src/TESShared/TESObjectREFR.cpp:7802-7813 (TESObjectREFR::Activate)
            if ((apActionRef != pPlayer || !pPlayer->bHasGrabbedObject) && !m_Extra.GetAction(OBJECT_ACTION_USE_DEFAULT))
            {
                this->m_Extra.SetAction(OBJECT_ACTION_ACTIVATE);
                m_Extra.SetActionRef(apActionRef);
                if (g_iActivateScriptDepth < 5)
                {
                    g_iActivateScriptDepth++;
                    RunScript();
                    g_iActivateScriptDepth--;
                }
                return g_bActivateResult;
            }
```

```cpp
// src/TESShared/Havok/TESTrapListener.cpp:608-617
            if (!bactionRefSet)
            {
                QReference()->SetActionRef(ptriggeredRef);
                bactionRefSet = true;
            }
            if (bres)
                btriggered = true;
            else if (!pSaveLoadGame->GetSaveGameLoading())
                pp->removeOverlappingCollidable(pcolEntry);
```

```cpp
// src/TESShared/TESScriptFunctions.cpp:3412-3424 (vanilla console/script command GetActionRef)
bool Script::GetActionRefFunction(SCRIPT_FUNCTION_ARGS)
{
    afReturnValue = 0.0;
    UInt32 iid = 0;
    if (apRefObject && apRefObject->GetActionRef())
    {
        iid = apRefObject->GetActionRef()->GetFormID();
        Script::PutNumericIDInDouble(iid, afReturnValue);
    }
    if (m_bSystemOutput)
        Interface::PrintLine("GetActionRef >> (%08x)", iid);
    return true;
}
```

```cpp
// src/TESShared/TESObjectREFR.cpp:3208-3248 (TESObjectREFR::~TESObjectREFR — no ExtraAction scrub)
    if (!GetTemporary())
    {
        CleanUpTraps();
#if OBLIVION_VERSION >= OBLIVION_1_2_0214 // 1.2 addition
        g_processManager.NullOutReferenceInCrimeList(this);
#endif
        BSDoorHavokController::ReleaseDoor(this);
        pSaveLoadGame->RemoveFormFromInitFormArray(this);
        TESObjectREFR* pparent = GetEnableStateParent();
        if (pparent)
            pparent->m_Extra.RemoveEnableStateChild(this);
        BSSimpleList<TESObjectREFR*>* plist = GetEnableStateChildList();
        while (plist && !plist->IsEmpty())
        {
            TESObjectREFR* pchildref = plist->m_item;
            pchildref->SetEnableStateParent(0);
            plist = plist->m_pkNext;
        }
        TESObjectREFR* pdropper = m_Extra.GetItemDropper();
        if (pdropper)
            pdropper->m_Extra.RemoveDroppedItem(this);
        BSSimpleList<TESObjectREFR*>* pdroplist = m_Extra.GetDroppedItemList();
        while (pdroplist && (pdroplist->m_pkNext || pdroplist->m_item))
        {
            TESObjectREFR* pItem = pdroplist->m_item;
            pItem->m_Extra.SetItemDropper(0);
            pdroplist = pdroplist->m_pkNext;
        }
        Script::RemovePendingDisabledReference(this);
        tes->RemoveRunScriptOnceRef(this);
        if (!pDataHandler->GetClearingData())
        {
            if (GetTargeted())
                g_processManager.ReferDestructorNullOut(this);
            g_processManager.FinishMagicHitEffect(this);
        }
        if (IsRecentPCDrop())
            pPlayer->ClearDroppedReference(this);
        if (!pDataHandler->GetClearingData() && IsFurniture())
            tes->ListofBedsAndChairs.Remove(this);
    }
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Writer 1 | `TESObjectREFR::Activate` (`TESObjectREFR.cpp:7805`) | `NO` | Sets `m_Extra.SetActionRef(apActionRef)` before `RunScript()`, never clears it on return. |
| Writer 2 | `TESTrapListener` (`TESTrapListener.cpp:610`) | `NO` | Sets `QReference()->SetActionRef(ptriggeredRef)` for any Havok-overlapping ref (actor, summon, dropped item), never clears it. |
| Ref Teardown | `TESObjectREFR::~TESObjectREFR` (`TESObjectREFR.cpp:3208-3260`) | `NO` | Never scans or clears `ExtraAction::pActionRef` on other references. |
| Actor Teardown | `Actor::~Actor` (`Actor.cpp:11041-11089`) & `ReferDestructorNullOut` (`ProcessLists.cpp:3492-3629`) | `NO` | Never touches `EXTRA_ACTION` / `pActionRef`. |
| Crash Reader 1 | `Script::GetActionRefFunction` (`TESScriptFunctions.cpp:3416-3418`) | `NO` | Calls `apRefObject->GetActionRef()->GetFormID()` directly on dangling `pActionRef` (vanilla console & script command). |
| Crash Reader 2 | `Script::ActivateFunction` (`TESScriptFunctions.cpp:470`) | `NO` | Fetches `pTargRef = apRefObject->GetActionRef()` and passes dangling `TESObjectREFR*` into `Activate()`. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..T5`)
- **T0:** Enter any vanilla cell containing a scripted activator, door, container, or Ayleid/fort pressure-plate trap `T` (e.g., Vilverin pressure plate or any scripted lever/door with an `OnActivate` block).
- **T1:** Spawn a temporary `0xFFxxxxxx` actor `A` via `player.placeatme <ActorBaseID> 1` (or cast any Summon spell in vanilla gameplay) and have `A` step on trap `T` (`TESTrapListener.cpp:610`) or activate scripted object `T` via `T.Activate <A_FormID> 0` (`TESObjectREFR.cpp:7805`). `T->m_Extra` now stores `ExtraAction::pActionRef = A`.
- **T2:** Destroy `A` (let the summon expire so `SummonCreatureEffect` deletes it, or kill `A`, `coc TestingHall`, and run `pcb` so `UnLoadAllTempData` deletes `A`).
- **T3:** `A`'s `Actor::~Actor` and `TESObjectREFR::~TESObjectREFR` run without clearing `T->m_Extra`'s `ExtraAction::pActionRef`. Under `--guard-heap 1`, the page backing `A` is unmapped.
- **T4:** Return to `T` (or target persistent `T` directly from console) and run `T.GetActionRef` (or any vanilla script on `T` running `GetActionRef` in a `GameMode` block, or `T.Activate`).
- **T5:** `TESScriptFunctions.cpp:3418` executes `apRefObject->GetActionRef()->GetFormID()`, reading freed memory at `A + offsetof(TESForm, iFormID)` -> immediate `0xC0000005` UAF crash!

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings (from `AU-1C-1d-L11`):**
  - `ExtraRandomTeleportMarker::pMarker`: Populated only from `.esp`/`.esm` `XRTM` records (`ExtraDataList.cpp:2310-2319`) and `TESObjectREFR::Copy` (`:5043`); plugin refs live until `ClearData()` (safe).
  - `ExtraOriginalReference::pReference`: Populated only on temporary barter `InventoryChanges` clones (`TESObjectCELL.cpp:5238`, `InventoryChanges.cpp:2456-2584`) torn down when barter finishes (`InventoryChanges.cpp:4713`). *(Note: `ExtraDataList::SetOriginalReferenceExtra` at `ExtraDataList.cpp:4810-4816` lacks an `else`, unconditionally calling `AddExtra(new ExtraOriginalReference(apRef))` even when `pExtra` already exists—a latent duplicate-node bug.)*
- **Sink Call-Site Siblings:**
  - `Script::IsActionRefFunction` (`TESScriptFunctions.cpp:4525`) only compares pointer equality (`pTargRef == apRefObject->GetActionRef()`), so it does not dereference `pActionRef`, whereas `GetActionRefFunction` (`:3418`) and `ActivateFunction` (`:470`) dereference it directly.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
1. **Does `TESObjectREFR::Revert` / cell unload clear `ExtraAction` on `T`?** `ExtraDataList::Revert` (`ExtraDataList.cpp:3990-4072`) does **not** remove `EXTRA_ACTION`. Even if `T` is in an interior cell left behind during `pcb`, `T` is a plugin-loaded `.esm`/`.esp` reference whose `m_Extra` persists in memory across `pcb` (only `0xFFxxxxxx` refs like `A` are `delete`d by `UnLoadAllTempData` / summon expiry!).
2. **Self-activating / same-cell summon expiry:** Even without `coc`/`pcb`, simply summoning a scamp onto a Vilverin pressure plate (`TESTrapListener.cpp:610`), waiting for the summon duration to expire (`SummonCreatureEffect` calls `SetDelete(true)` -> deleted on next frame/cleanup), and running `GetActionRef` on the pressure plate triggers the UAF in the exact same cell!

---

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

## Part 1: Disposition Summary (`stage2_decisions.json`)

```json
{
  "cluster_id": "AU-1B-2",
  "killed_leads": [
    {
      "lead_id": "AU-1B-2-L01",
      "status": "KILLED_STAGE2",
      "reason": "DUPLICATE_EXISTING_G(S-2)",
      "fp_filter_id": "NONE",
      "dormant_shunt": false,
      "kill_proof": "docs/issues/S-2/README.md already tracks ExtraDataList::AddExtraCopy(EXTRA_SCRIPT) ScriptLocals* aliasing and explicitly records TESObjectREFR.cpp:940,5139 as SINK_CALLSITE_SIBLINGs. Furthermore, TESObjectREFR::SetExtra's sole caller (src/TESShared/InventoryChanges.cpp:2375-2382) immediately clears SetScriptLocals(0), and TESObjectREFR::CreateDuplicateForm (4480-4520) has 0 external callers in Oblivion64.exe."
    },
    {
      "lead_id": "AU-1B-2-L03",
      "status": "KILLED_STAGE2",
      "reason": "DUPLICATE_EXISTING_G(S-1)",
      "fp_filter_id": "NONE",
      "dormant_shunt": false,
      "kill_proof": "docs/issues/S-1/README.md already tracks UInt16 GetSaveSize wraparound and explicitly cites src/TESShared/TESObjectREFR.cpp:4580-4599 and src/TESShared/TESSaveLoadGame.cpp:5873 (SINK_CALLSITE_SIBLING); GetHavokDataSaveSize (2665-2700) is a sub-component of the identical UInt16 save-size ceiling."
    },
    {
      "lead_id": "AU-1B-2-L06",
      "status": "KILLED_STAGE2",
      "reason": "GUARD_PROVEN",
      "fp_filter_id": "FP-004",
      "dormant_shunt": false,
      "kill_proof": "src/TESShared/TESObjectREFR.cpp:4996-5003 DOES check if (pMobile->GetCurrentAIProcess()) at line 5000, MobileObject::GetCurrentProccesType() (src/Oblivion/AI/MobileObject.cpp:509-514) guards null pCurrentProcess, BaseProcess::~BaseProcess() (src/Oblivion/AI/BaseProcess.cpp:446-448) is empty, and TESObjectREFR::Load is invoked exclusively during startup plugin loading via TESDataHandler::LoadForm (src/TESShared/TESDataHandler.cpp:3810) before actors possess live furniture markers, active magic, attached arrows, or interrupt packages."
    },
    {
      "lead_id": "AU-1B-2-L07",
      "status": "KILLED_STAGE2",
      "reason": "GUARD_PROVEN",
      "fp_filter_id": "FP-CANDIDATE: TESForm::SetFormEditorID is an empty no-op returning true in non-CS builds (TESForm.h:293), never reading the _alloca EDID buffer; standard 16-bit EDID chunks (<=64 KB) fit within the 1 MB x64 stack.",
      "dormant_shunt": false,
      "kill_proof": "src/TESShared/TESForm.h:293 defines virtual bool SetFormEditorID(const char* apEditorID) { return true; } and TESObjectREFR does not override it, so TESObjectREFR.cpp:4953 never dereferences pMessage (disproving 0-byte uninitialized read and missing-NUL over-read)."
    },
    {
      "lead_id": "AU-1B-2-L08",
      "status": "KILLED_STAGE2",
      "reason": "GUARD_PROVEN",
      "fp_filter_id": "FP-004",
      "dormant_shunt": true,
      "kill_proof": "src/TESShared/TESWorldSpace.cpp:1446-1455 and src/TESShared/TESDataHandler.cpp:3221-3250 prove that TESForm::GetQuestObject() (form flag 0x400) on a TESObjectCELL is exclusively the exterior worldspace persistent-cell marker (ucInterior == 0, pWorldSpace != nullptr). Interior cells never carry 0x400 and exterior cells always have pWorldSpace != nullptr; TESObjectREFR::CreateDuplicateForm (4480-4520) has 0 runtime callers in Oblivion64.exe."
    },
    {
      "lead_id": "AU-1B-2-L12",
      "status": "KILLED_STAGE2",
      "reason": "FP_MATCH",
      "fp_filter_id": "FP-001",
      "dormant_shunt": false,
      "kill_proof": "TESObjectREFR::CheckEnableParentLoop (5933-5959) has only one caller: ExtraDataList::InitItem (src/TESShared/ExtraDataList.cpp:2299) called from TESObjectREFR::InitItem (5199). The loop checks if (pcheck == this) at line 5940 BEFORE testing pcheck->GetInitialized() at line 5946, catching self-cycles on the in-progress owner; every other uninitialized ref still stores an unswizzled 32-bit FormID from ExtraDataList::Load (ExtraDataList.cpp:2131), and no runtime path calls InitItem after SetEnableStateParent(livePtr)."
    },
    {
      "lead_id": "AU-1B-2-L13",
      "status": "KILLED_STAGE2",
      "reason": "GUARD_PROVEN",
      "fp_filter_id": "FP-004",
      "dormant_shunt": true,
      "kill_proof": "All 10 AttachShield callers (Actor.cpp:9989,11657; HighProcess.cpp:3526,3546; MiddleHighProcess.cpp:2957-2980; InventoryChanges.cpp:6161) guarantee IsActor() == true; both AttachWeapon callers (MiddleHighProcess.cpp:2974; InventoryChanges.cpp:6114) guarantee apWeapon != nullptr; and BipedAnim::LoadAndAttachAddOn (src/TESShared/BipedAnim.cpp:645-714) cannot return nullptr to any of the four functions because GetModel()/GetBipedModel() return BSStringT::c_str() (never null, BSString.h:98), apRequester == this != nullptr, m_spData3D is pre-checked non-null at entry (5746,5966,6016,7639), and null pModel/pClone would fault inside LoadAndAttachAddOn (662,670) prior to return."
    },
    {
      "lead_id": "AU-1B-2-L15",
      "status": "KILLED_STAGE2",
      "reason": "GUARD_PROVEN",
      "fp_filter_id": "FP-004",
      "dormant_shunt": true,
      "kill_proof": "All reachable callers of TESObjectREFR::InitializeData (1883-1899) are TESObjectREFR::TESObjectREFR() (4119, fresh null m_spData3D) and TESDataHandler.cpp:1291 (startup plugin load immediately after pnewform->ClearData(), which already clears 3D), so m_spData3D.m_pObject is always nullptr."
    }
  ],
  "survived_packets": [
    "PKT-au1b2-01",
    "PKT-au1b2-02",
    "PKT-au1b2-03",
    "PKT-au1b2-04",
    "PKT-au1b2-05",
    "PKT-au1b2-06",
    "PKT-au1b2-07"
  ]
}
```

---

## Part 2: Self-Contained 7-Block Evidence Packets

---

## EVIDENCE_PACKET: PKT-au1b2-01

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-au1b2-01`
- **Merged Stage-1 Leads:** `["AU-1B-2-L02"]`
- **Playbook Rule & Axes:** `PB-001` (`RAW_PTR_LIFETIME`, `OBSE_RUNTIME`, `SAVELOAD_SYMMETRY`)
- **Primary Location & Symbol:** `src/TESShared/TESObjectREFR.cpp:5139` (`TESObjectREFR::Copy`) -> `src/TESShared/ExtraDataList.cpp:1409-1412,5478-5496` (`ExtraDataList::AddExtraCopy` / `SetEnableStateParent`)
- **Impact Class:** `UAF_CRASH`
- **`pr_relation`:** `NONE` *(Checked `new-coke/viblivion#71` [edits `GetDistant3DDataFromFile:7484-7490`], `gnarlyman/viblivion#15` [edits `~TESObjectREFR:3220` persistent-cell unlink during `GetClearingData()`], and `ISSUE_TRACKER.md` `G-1..G-175`, `S-1..S-56` — untouched.)*

### Block 2: Defect Claim & Violated Engine Invariant
**Violated Invariant:** Every `TESObjectREFR` whose `ExtraEnableStateParent::pParent` stores a non-null raw `TESObjectREFR*` MUST be registered in `pParent->m_Extra`'s `ExtraEnableStateChildren` list so that `TESObjectREFR::~TESObjectREFR()` (`TESObjectREFR.cpp:3219-3225`) nulls `pchildref->SetEnableStateParent(0)` before `pParent` is freed.
**Mechanism:** `TESObjectREFR::Copy` (`TESObjectREFR.cpp:5139`, reachable at runtime via OBSE `CloneForm` at `OBSE/Commands_Inventory.cpp:386,3153`) invokes `m_Extra.CopyList(pCopy->GetExtra())` -> `ExtraDataList::AddExtraCopy` (`ExtraDataList.cpp:1409-1412`) -> `SetEnableStateParent(pParent)` (`ExtraDataList.cpp:5478-5496`). `SetEnableStateParent` stores the raw pointer without calling `pParent->GetExtra()->AddEnableStateChild(this)`. When `pParent` is later destroyed, `clone`'s `ExtraEnableStateParent::pParent` is never scrubbed; `clone`'s own destructor (`TESObjectREFR.cpp:3216-3218`) or `SaveGame` subsequently dereferences freed `pParent` -> `0xC0000005` UAF.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

```cpp
// src/OBSE/Commands_Inventory.cpp:380-391 (CloneForm helper)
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
// src/OBSE/Commands_Inventory.cpp:3144-3159 (Cmd_CloneForm_Execute — omits TryGetREFRParent)
static bool Cmd_CloneForm_Execute(COMMAND_ARGS)
{
	result = 0;
	UInt32* refResult = (UInt32*)&result;
	TESForm* form = NULL;
	ExtractArgsEx(paramInfo, arg1, opcodeOffset, scriptObj, eventList, &form);
	if (!form) {
		if (!thisObj) return true;
		form = ((TESForm*)thisObj->GetObjectReference());
	}

	TESForm* clonedForm = CloneForm(form);
	if (clonedForm) {
		*refResult = clonedForm->GetFormID();
	}

	return true;
}
```

```cpp
// src/OBSE/GameAPI.cpp:457-497 (ExtractArgsEx resolves any TESForm* including TESObjectREFR*)
			case kParamType_InventoryObject:
			case kParamType_ObjectRef:
			...
			{
				TESForm	** out = va_arg(args, TESForm **);
				TESForm* form = ResolveForm(scriptData, scriptObj, eventList);
				if (!form)
					return false;

				*out = form;
			}
			break;
```

```cpp
// src/TESShared/TESObjectREFR.cpp:5139-5140 (TESObjectREFR::Copy)
    m_Extra.CopyList(pCopy->GetExtra());
    SetScale(pCopy->fRefScale);
```

```cpp
// src/TESShared/ExtraDataList.cpp:1409-1412, 1437-1448 (AddExtraCopy & CopyList)
    case EXTRA_ENABLESTATEPARENT:
        SetEnableStateParent((TESObjectREFR*)((ExtraEnableStateParent*)apCopy)->pParent);
        SetEnableStateParentFlags((UInt8)((ExtraEnableStateParent*)apCopy)->cFlags);
        break;
...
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
// src/TESShared/ExtraDataList.cpp:5478-5496 (SetEnableStateParent — no AddEnableStateChild)
void ExtraDataList::SetEnableStateParent(TESObjectREFR* apParent)
{
    if (apParent)
    {
        ExtraEnableStateParent* pextra = (ExtraEnableStateParent*)GetExtraData(EXTRA_ENABLESTATEPARENT);
        if (pextra)
            pextra->pParent = apParent;
        else
        {
            pextra = new ExtraEnableStateParent();
            pextra->pParent = apParent;
            AddExtra(pextra);
        }
    }
    else
        RemoveExtra(EXTRA_ENABLESTATEPARENT);
}
```

```cpp
// src/TESShared/TESObjectREFR.cpp:3216-3225 (~TESObjectREFR scrub & UAF dereference site)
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
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Entry Caller | `Cmd_CloneForm_Execute` (`OBSE/Commands_Inventory.cpp:3144-3159`) | `NO` | Passes `TESObjectREFR*` resolved by `ExtractArgsEx`/`ResolveForm` directly to `CloneForm()` without `TryGetREFRParent` or base-form type check. |
| Copy Site | `TESObjectREFR::Copy` (`TESObjectREFR.cpp:5139`) -> `ExtraDataList::AddExtraCopy` (`ExtraDataList.cpp:1409-1412`) | `NO` | Copies raw `ExtraEnableStateParent::pParent` via `SetEnableStateParent`; never calls `AddEnableStateChild`. |
| Sole Back-Link Registrar | `ExtraDataList::InitItem` (`ExtraDataList.cpp:2299-2301`) | `YES` (startup only) | Only caller of `AddEnableStateChild` in the entire codebase; never called on cloned/copied refs. |
| Teardown Scrub Sink | `TESObjectREFR::~TESObjectREFR` (`TESObjectREFR.cpp:3219-3225`) | `NO` (misses unregistered clone) | Walks only `pParent->GetEnableStateChildList()`; `clone` is absent, leaving `clone->m_Extra` with dangling `pParent`. |
| Crash Deref Sink | `TESObjectREFR::~TESObjectREFR` (`TESObjectREFR.cpp:3216-3218`) | `NO` | Dereferences freed `pparent->m_Extra.RemoveEnableStateChild(this)` when `clone` is destroyed after `pParent` (e.g., on `Revert`/`LoadGame`/`qqq` or cell purge). |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** World contains a placed reference `R` (`TESObjectREFR`, e.g. a cell-temp or persistent ref) with `ExtraEnableStateParent::pParent = P`.
- **T1:** An OBSE script or console command invokes `CloneForm` passing `R` (`Cmd_CloneForm_Execute`, `OBSE/Commands_Inventory.cpp:3153`). `CloneForm` creates `C = new TESObjectREFR()` (`TESDataHandler.cpp:2241`) and calls `C->Copy(R)` (`Commands_Inventory.cpp:386`).
- **T2:** `TESObjectREFR::Copy` (`TESObjectREFR.cpp:5139`) calls `m_Extra.CopyList(R->GetExtra())` -> `ExtraDataList::AddExtraCopy` (`ExtraDataList.cpp:1409-1410`) -> `C->m_Extra.SetEnableStateParent(P)` (`ExtraDataList.cpp:5478-5496`). `P->m_Extra`'s `ExtraEnableStateChildren` list is NOT updated with `C`.
- **T3:** `P` is destroyed before `C` (e.g., `P` is a non-persistent cell ref unloaded via `pcb` / cell eviction, or during world teardown/`Revert`/`LoadGame`/`qqq` where `P` is deleted before `C` in `pDataHandler` form-list order). `P::~TESObjectREFR()` (`TESObjectREFR.cpp:3219-3225`) scrubs only `R`, leaving `C`'s `ExtraEnableStateParent::pParent` pointing to freed `P`.
- **T4:** `C` is destroyed (`~TESObjectREFR`, `TESObjectREFR.cpp:3216-3218`) or serialized (`SaveGame`); `pparent->m_Extra.RemoveEnableStateChild(C)` reads freed `P` -> `0xC0000005` under `--guard-heap 1`.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `ExtraDataList::AddExtraCopy` (`ExtraDataList.cpp:1413-1425`) also raw-copies `EXTRA_TELEPORTMARKER`, `EXTRA_MERCHANTCONTAINER`, `EXTRA_TRAVELHORSE`, `EXTRA_XTARGET`, and `EXTRA_REFERENCE_POINTER` without registering any teardown back-links.
- **Sink Call-Site Siblings:** `TESObjectREFR::PostDuplicateProcess` (`TESObjectREFR.cpp:5024-5040`) also calls `pcopyref->SetEnableStateParent(pcopyesparent)` without `AddEnableStateChild`, though `PostDuplicateProcess` has 0 callers in `Oblivion64.exe` (CS-only).

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
1. **Reachability depends on OBSE `CloneForm` accepting a `TESObjectREFR*`:** Vanilla non-OBSE `Oblivion64.exe` has 0 callers of `CreateDuplicateForm` / `PostDuplicateProcess` / `TESObjectREFR::Copy`. Stage-3 should verify whether OBSE script compilation/execution (`ExtractArgsEx` -> `ResolveForm` at `GameAPI.cpp:257-280`) allows passing a `ref` variable holding a `TESObjectREFR*` to `CloneForm` (`kParamType_InventoryObject`) without rejecting it at parse time (note: `kParamType_InventoryObject` in `GameAPI.cpp:457` shares the exact same `ResolveForm` case as `kParamType_ObjectRef`, and a local `ref` variable's runtime FormID is not type-checked at compile time).
2. **Parent lifetime order:** In vanilla `Oblivion.esm`, most enable-state parents are persistent refs (`XMarker`), which are destroyed during `Revert`/`LoadGame`/`qqq` (`TESDataHandler::ClearData`), not `pcb`. During `ClearData`, `P` must be freed before `C` (which depends on cell vs `allForms`/created-form teardown order; `AddCreatedBaseObject` puts `C` in created-form teardown while `P` lives in its worldspace persistent cell — whichever destroys first determines whether `C::~TESObjectREFR` hits freed `P`).

---

## EVIDENCE_PACKET: PKT-au1b2-02

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-au1b2-02`
- **Merged Stage-1 Leads:** `["AU-1B-2-L04"]`
- **Playbook Rule & Axes:** `PB-004` (`BUFFER_ARITHMETIC`, `SAVELOAD_SYMMETRY`)
- **Primary Location & Symbol:** `src/TESShared/TESObjectREFR.cpp:7389-7428,7703-7741` (`TESObjectREFR::LoadHavokData` / `LoadHavokDataPreVersion81`)
- **Impact Class:** `HEAP_STACK_OVERFLOW`
- **`pr_relation`:** `NONE` *(Checked `new-coke/viblivion#71`, `gnarlyman/viblivion#15`, and `ISSUE_TRACKER.md` — untouched.)*

### Block 2: Defect Claim & Violated Engine Invariant
**Violated Invariant:** Save-record readers consuming a `UInt16 aiSaveSize` buffer allocated to `aiSaveSize + 2` bytes by `TESSaveLoadGame::QueueHavokDataLoad` MUST verify `aiSaveSize >= header_bytes` (3 bytes for v81+, 2 bytes for pre-v81) before reading header fields, subtracting header length for `AdvanceBuffer`, or reading per-bone transforms.
**Mechanism:** `TESObjectREFR::LoadGame` (`5367-5377`) queues any non-zero `UInt16 isize` (including `1` or `2`, reachable from truncated/malformed saves or a wrapped 64 KB Havok block under `S-1`) into `QueueHavokDataLoad` (`TESSaveLoadGame.cpp:4252-4265`), which allocates `usSize + 2` bytes (`3` or `4` bytes total). `LoadHavokData` (`7403-7404`) unconditionally reads `1 + 2 = 3` payload bytes (overflowing the `3`- or `4`-byte `g_formHeap` slab by `1–2` bytes -> immediate `0xC0000005` under `--guard-heap 1`), and on bone-count mismatch executes `AdvanceBuffer(aiSaveSize - 3)` (`7425`, or `(UInt16)aiSaveSize - 2` at `7736`), wrapping negative `int` to `0xFFFFFFFD..0xFFFFFFFF` (`+4 GB`) in `AdvanceBuffer(UInt32)`. On matching bone count, `LoadHavokDataForCollisionObject` reads `28–53` bytes per bone with zero `aiSaveSize` check.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

```cpp
// src/TESShared/TESObjectREFR.cpp:5367-5378 (LoadGame queues any isize != 0)
    if (aiFlags & (CHANGE_REFR_HAVOK_MOVE | CHANGEFLAG_REFR_HAD_HAVOK_MOVE_FLAG))
    {
        UInt16 isize;
        LoadGameData(&isize, 2);
        if (isize)
        {
            if (!(aiFlags & CHANGEFLAG_REFR_HAD_HAVOK_MOVE_FLAG))
                pSaveLoadGame->QueueHavokDataLoad(this, isize);
            else
                pSaveLoadGame->AdvanceBuffer(isize);
        }
    }
```

```cpp
// src/TESShared/TESSaveLoadGame.cpp:4252-4265 (QueueHavokDataLoad allocates usSize + 2)
void TESSaveLoadGame::QueueHavokDataLoad(TESObjectREFR* apRef, UInt16 aiSize)
{
#if OBLIVION_VERSION < OBLIVION_1_2_0214 || defined(XENON) // the Xbox kept the helper
    QueueBufferLoad(m_pHavokDataMap, apRef->GetFormID(), aiSize);
#else
    UInt32 formID = apRef->GetFormID();
    UInt16 usSize = (UInt16)aiSize;
    NumericIDBufferMap* pMap = m_pHavokDataMap;
    UInt16* pBuffer = (UInt16*)g_formHeap.AllocateMemory(usSize + 2, 1);
    *pBuffer = (UInt16)aiSize;
    memcpy(pBuffer + 1, m_pBuffer, usSize);
    m_pBuffer = (UInt8*)m_pBuffer + usSize;
    pMap->SetAt(formID, pBuffer);
#endif
}
```

```cpp
// src/TESShared/TESSaveLoadGame.cpp:4754-4767 (LoadHavokData dispatches with unchecked usSize)
                else
                {
                    UInt8* pSaved = (UInt8*)m_pBuffer;
                    m_pBuffer = (UInt8*)pbuffer;
                    UInt16 usSize;
                    pSaveLoadGame->LoadGameData(&usSize, 2);
                    pref->LoadHavokData(usSize);
                    if ((UInt8*)pbuffer + usSize + 2 != m_pBuffer)
                        MessageHandler::pHandler->Assert("LoadHavokData() call did not properly empty buffer.");
                    m_pBuffer = pSaved;
                }
```

```cpp
// src/TESShared/TESSaveLoadGame.cpp:2053-2056 (AdvanceBuffer — unchecked UInt32 pointer add)
void TESSaveLoadGame::AdvanceBuffer(UInt32 aiSize)
{
    m_pBuffer = (UInt8*)m_pBuffer + aiSize;
}
```

```cpp
// src/TESShared/TESObjectREFR.cpp:7389-7429 (LoadHavokData — OOB read + AdvanceBuffer underflow)
void TESObjectREFR::LoadHavokData(UInt16 aiSaveSize)
{
    UInt16 sboneCount;
    if (pSaveLoadGame->GetCurrentVersion() < 0x51)
    {
        LoadHavokDataPreVersion81(aiSaveSize);
        return;
    }
    NiAVObject* pobj3D = (NiAVObject*)m_spData3D;
    NiNode* pNode = (NiNode*)pobj3D;
    if (pNode)
    {
        HavokSaveData havokSaveData;
        LoadGameData(&havokSaveData, 1);
        LoadGameData(&sboneCount, 2);
        Actor* pactor = 0;
        if (IsActor())
        {
            pactor = (Actor*)this;
            if (havokSaveData.cFlags & 8)
                pactor->SetHavokWeapon(1);
            else
                pactor->SetHavokWeapon(0);
        }
        HavokSaveData currentHavokSaveData;
        GetHavokDataSaveSize(&currentHavokSaveData);
        UInt16 scurrentBoneCount = currentHavokSaveData.sActiveBoneCount + currentHavokSaveData.sInactiveBoneCount;
        if (sboneCount != scurrentBoneCount)
        {
            Warning("Havok data bone count differs on reference %s %08X.  Original count: %i, Current count: %i.  This should only happen with art changes.",
                GetFormEditorID(), GetFormID(), sboneCount, scurrentBoneCount);
            UInt8 ucCurrent = currentHavokSaveData.cFlags & 8;
            UInt8 ucSaved = havokSaveData.cFlags & 8;
            if (ucSaved != ucCurrent)
                Warning("Bone count difference likely due to weapon bone difference.  Saved: %s Current: %s",
                    ucSaved ? "true" : "false", ucCurrent ? "true" : "false");
            pSaveLoadGame->AdvanceBuffer(aiSaveSize - 3);
            if (IsActor())
                bhkBlendController::DoKnockDown(pNode, NiPoint3::ZERO, true, 0.0f, false);
            return;
        }
```

```cpp
// src/TESShared/TESObjectREFR.cpp:7724-7741 (LoadHavokDataPreVersion81 — (UInt16)aiSaveSize - 2)
        if (pSaveLoadGame->GetCurrentVersion() >= 0x18)
        {
            this->LoadGameData(&ccurrentBoneCount, 1);
            HavokSaveData havokSaveData;
            this->GetHavokDataSaveSize(&havokSaveData);
            UInt8 cboneCount = (UInt8)havokSaveData.sInactiveBoneCount + (UInt8)havokSaveData.sActiveBoneCount;
            if (cboneCount != ccurrentBoneCount)
            {
                UInt32 uiRefID = this->GetFormID();
                Warning("Havok data bone count differs on reference %s %08X.  Original count: %i, Current count: %i.  This should only happen with art changes.",
                    this->GetFormEditorID(), uiRefID, ccurrentBoneCount, cboneCount);
                pSaveLoadGame->AdvanceBuffer((UInt16)aiSaveSize - 2);
                if (this->IsActor())
                    bhkBlendController::DoKnockDown(pNode, NiPoint3::ZERO, true, 0.0f, false);
                return;
            }
        }
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Caller 1 | `TESObjectREFR::LoadGame` (`TESObjectREFR.cpp:5367-5377`) | `NO` | Checks only `if (isize)` (`isize >= 1`), passing `isize == 1` or `2` into `QueueHavokDataLoad`. |
| Allocator | `TESSaveLoadGame::QueueHavokDataLoad` (`TESSaveLoadGame.cpp:4252-4265`) | `NO` | Allocates exact `usSize + 2` bytes on `g_formHeap` (`3` bytes when `usSize == 1`, `4` bytes when `usSize == 2`). |
| Dispatch 1 | `TESSaveLoadGame::LoadHavokData` (`TESSaveLoadGame.cpp:4755-4767`) | `NO` | Calls `pref->LoadHavokData(usSize)` without checking `usSize >= 3`; restores `m_pBuffer = pSaved` after return. |
| Dispatch 2 | `TESSaveLoadGame::LoadAttachedAnimationForReference` (`TESSaveLoadGame.cpp:4219-4229`) | `NO` | Identical dispatch to `apRef->LoadHavokData(usSize)` with no lower bound; restores `m_pBuffer = pSaved` after return. |
| OOB Read & Underflow | `TESObjectREFR::LoadHavokData` (`TESObjectREFR.cpp:7403-7425`) | `NO` | Reads 3 bytes (`+2` past end when `aiSaveSize == 1`), wraps `aiSaveSize - 3` to `0xFFFFFFFE`, and if bone counts match, reads `28+` bytes/bone without bounds check. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** A sandbox `.ess` save contains a `REFR` change record with `CHANGE_REFR_HAVOK_MOVE` (`0x1000000`) and Havok sub-block length `isize = 1` (or `2`), either crafted/truncated or produced by a `UInt16` wrap.
- **T1:** `TESObjectREFR::LoadGame` (`5370-5373`) reads `isize = 1` and calls `QueueHavokDataLoad(this, 1)`.
- **T2:** `QueueHavokDataLoad` (`TESSaveLoadGame.cpp:4260`) allocates a `3`-byte block (`1 + 2`) on `g_formHeap` (end-aligned to an unmapped guard page under `--guard-heap 1`).
- **T3:** `TESSaveLoadGame::LoadHavokData` (`4761-4763`) reads `usSize = 1` (2 bytes) and invokes `pref->LoadHavokData(1)`.
- **T4:** `TESObjectREFR::LoadHavokData` (`7403-7404`) reads `1` byte (`havokSaveData`, byte 2) and then `2` bytes (`sboneCount`, bytes 3..4) -> **2-byte heap OOB read into guard page (`0xC0000005` under `--guard-heap 1`)**. Without page heap, if `sboneCount != scurrentBoneCount`, line `7425` passes `(UInt32)-2 = 0xFFFFFFFE` to `AdvanceBuffer`, jumping `m_pBuffer` `+4 GB` (triggering the `LoadHavokData() call did not properly empty buffer` assert at `4765`); if `sboneCount == scurrentBoneCount`, `LoadHavokDataForCollisionObject` reads `28–53` bytes per bone past the 3-byte allocation.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `TESObjectREFR::LoadHavokDataPreVersion81` (`7703-7741`) has the same missing lower-bound check (`AdvanceBuffer((UInt16)aiSaveSize - 2)` for `aiSaveSize == 1`, and unchecked `LoadHavokDataForCollisionObjectPreVersion81` reads).
- **Sink Call-Site Siblings:** All other `AdvanceBuffer` calls in `TESObjectREFR.cpp` (`5375`, `7381`, `7461`, `7767`) pass positive constants or raw `aiSaveSize` without subtraction.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
1. **Malicious/corrupted `.ess` input required for `aiSaveSize < 3`:** Normal `GetHavokDataSaveSize` starts at `uiBase = 3` (`TESObjectREFR.cpp:2672`), so a valid non-wrapped vanilla save always writes `isize >= 3` (unless a huge modded NIF wraps `UInt16` to `1` or `2`). However, `S-17`/`G-170` and `S-18`/`G-171` establish that truncated/crafted `.ess`/`.obse` save-parser OOB/underflow crashes are valid `PB-004` bugs.
2. **`AdvanceBuffer(aiSaveSize - 3)` alone does not dereference the `+4 GB` pointer:** Both callers (`TESSaveLoadGame.cpp:4226-4229`, `4764-4767`) immediately restore `m_pBuffer = pSaved` after `LoadHavokData` returns. The deterministic crash under `--guard-heap 1` is the **preceding 1–2 byte heap OOB read at `LoadGameData(&sboneCount, 2)` (`7404`)** (and unbounded bone reads when `aiSaveSize` is smaller than `3 + bones * 28`), rather than a dereference after `AdvanceBuffer`.

---

## EVIDENCE_PACKET: PKT-au1b2-03

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-au1b2-03`
- **Merged Stage-1 Leads:** `["AU-1B-2-L05"]`
- **Playbook Rule & Axes:** `PB-012` / `PB-005` (`RAW_PTR_LIFETIME`, `MOD_LIMITS`, `RENDER_RESOURCE`)
- **Primary Location & Symbol:** `src/TESShared/TESObjectREFR.cpp:4037-4073,6145-6190` (`TESObjectREFR::RemoveFlames` / `TESObjectREFR::AddFlames`)
- **Impact Class:** `TYPE_CONFUSION_AND_NULL_DEREF_CRASH`
- **`pr_relation`:** `NONE` *(Checked `new-coke/viblivion#71`, `gnarlyman/viblivion#15`, and `S-45`. Distinct from `S-45`, which covers `ModelLoader::LoadFlames` omitting `if (pflameObj)` when `GetFormByNumericID` returns `nullptr`.)*

### Block 2: Defect Claim & Violated Engine Invariant
**Violated Invariant:** `TESObjectREFR::AddFlames` and `RemoveFlames` must validate that the `TESForm*` looked up by `FlameNode<c>` suffix is actually a `TESObjectSTAT` (`STAT_ID`) before reading `TESObjectSTAT::cModel` or calling virtual `TESObject::Clone3D`/`UnClone3D`, must null-check `pobj->GetName()` before `strncmp`, must detach `BASE*` from `apNode` (not `pobj`), and must cast `char` to `unsigned char` before CRT ctype calls.
**Mechanism:** For any NIF node named `FlameNode<c>` where `isalpha(c)` and `c` is outside `'a'..'k'` — specifically `'n'..'s'` (`0x35..0x3A` = built-in `TESGlobal*`), `'u'` (`0x3C` = `TESWorldSpace* Tamriel`), or `'v'..'z'` (`0x3D..0x41` = built-in `TESSkill*`), e.g. `"FlameNodeNew"`, `"FlameNodeSmall"`, `"FlameNodeTorch"` — `GetFormByNumericID(tolower(c) - 0x39)` returns a **non-null non-STAT `TESForm*`** in vanilla `Oblivion.esm`. Unchecked C-casting to `TESObjectSTAT*` / `TESObject*` reads out-of-bounds memory at `offsetof(TESObjectSTAT, cModel)` (past `sizeof(TESGlobal)`) and invokes a non-existent vtable slot (`Clone3D` / `UnClone3D`) -> **type-confusion `0xC0000005`**. Separately, `AddFlames:6163` passes unchecked `pobj->GetName()` (nullable) to `strncmp(..., "BASE", 4)` -> immediate `0xC0000005`, line `6164` detaches slot `n` from child `pobj` instead of `apNode`, and lines `4049-4051` / `6156-6158` pass signed `char` (`>= 0x80` negative) to `isdigit`/`isalpha`/`tolower`.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

```cpp
// src/TESShared/TESObjectREFR.cpp:6145-6190 (AddFlames — C-cast type confusion, strncmp(NULL), wrong DetachChildAt, signed char)
bool TESObjectREFR::AddFlames(NiNode* apNode)
{
    if (!apNode)
        return false;
    bool bflameAdded = false;
    const char* pname = apNode->GetName();
    if (pname)
    {
        if (!_strnicmp(pname, "FlameNode", 9))
        {
            TESObjectSTAT* pflameObj = 0;
            if (isdigit(pname[9]))
                pflameObj = (TESObjectSTAT*)TESForm::GetFormByNumericID(pname[9] - 0x12);
            else if (isalpha(pname[9]))
                pflameObj = (TESObjectSTAT*)TESForm::GetFormByNumericID(tolower(pname[9]) - 0x39);
            for (UInt32 n = 0; n < apNode->GetArrayCount(); ++n)
            {
                NiAVObject* pobj = apNode->GetAt(n);
                if (pobj && pobj->IsNode() && !strncmp(pobj->GetName(), "BASE", 4))
                    ((NiNode*)pobj)->DetachChildAt(n);
            }
            if (pflameObj && pflameObj->cModel.Length())
            {
                NiNode* pflameClone = (NiNode*)pflameObj->Clone3D((TESObjectREFR*)0);
                if (pflameClone)
                {
                    float fphase = (float)((SInt32)Random() % 1000 / 100.0f);
                    RandomizeFlames(pflameClone, fphase);
                    apNode->AttachChild(pflameClone, true);
                    bflameAdded = true;
                }
            }
        }
        else if (!_stricmp(pname, "FlameCap"))
            apNode->SetAppCulled(false);
    }
    for (UInt32 n = 0; n < apNode->GetArrayCount(); ++n)
    {
        NiAVObject* pobj = apNode->GetAt(n);
        if (NiObject::IsExactKindOf(&NiNode::ms_RTTI, pobj) && AddFlames((NiNode*)pobj))
            bflameAdded = true;
    }
    if (bflameAdded)
        apNode->m_uFlags = (apNode->m_uFlags & ~0x10) | 2;
    return bflameAdded;
}
```

```cpp
// src/TESShared/TESObjectREFR.cpp:4037-4073 (RemoveFlames — C-cast type confusion & signed char)
bool TESObjectREFR::RemoveFlames(NiNode* apNode)
{
    if (!apNode)
        return false;
    bool bflameRemoved = false;
    const char* pname = apNode->GetName();
    if (pname)
    {
        if (!_strnicmp(pname, "FlameNode", 9))
        {
            bhkWorld::RemoveObjects(apNode, true, true);
            TESForm* pForm;
            if (isdigit(pname[9]))
                pForm = TESForm::GetFormByNumericID(pname[9] - 0x12);
            else if (isalpha(pname[9]))
                pForm = TESForm::GetFormByNumericID(tolower(pname[9]) - 0x39);
            else
                pForm = 0;
            if (pForm && ((TESObjectSTAT*)pForm)->GetModelLength() && apNode->GetChildCount())
            {
                SetDeviceThreadMode(3);
                ((TESObject*)pForm)->UnClone3D(0);
                apNode->m_kChildren.RemoveAll();
                SetDeviceThreadMode(2);
                bflameRemoved = true;
            }
        }
        else if (!_stricmp(pname, "FlameCap"))
            apNode->SetAppCulled(true);
    }
    for (UInt32 n = 0; n < apNode->GetArrayCount(); ++n)
    {
        NiAVObject* pobj = apNode->GetAt(n);
        if (NiIsExactKindOf(NiNode, pobj) && RemoveFlames((NiNode*)pobj))
            bflameRemoved = true;
    }
    return bflameRemoved;
}
```

```cpp
// src/TESShared/TESDataHandler.cpp:2478-2484, 2714-2765 (Built-in non-STAT FormIDs 0x35..0x3A, 0x3C)
    TESWorldSpace* pDefaultWorld = dynamic_cast<TESWorldSpace*>(GetFormByNumericID(0x3C));
    if (!pDefaultWorld)
    {
        pDefaultWorld = new TESWorldSpace();
        pDefaultWorld->SetFormID(0x3C, true);
        pDefaultWorld->SetFormEditorID("Tamriel");
...
    if (!GetFormByNumericID(0x35))
    {
        TESGlobal* pGlobal = new TESGlobal();
        pGlobal->SetFormID(0x35, true);
        pGlobal->SetFormEditorID("GameYear");
... // 0x36 GameMonth, 0x37 GameDay, 0x38 GameHour, 0x39 GameDaysPassed
    if (!GetFormByNumericID(0x3A))
    {
        TESGlobal* pGlobal = new TESGlobal();
        pGlobal->SetFormID(0x3A, true);
        pGlobal->SetFormEditorID("TimeScale");
```

```cpp
// src/TESShared/TESGlobal.h:11,37-43 vs src/TESShared/TESObjectSTAT.h:11 (Incompatible class hierarchies)
class TESGlobal : public TESForm // does NOT inherit TESObject or TESModel!
{ ...
    BSStringT<char> cFormEditorID;
    char cType;
    UInt8 pad21[3];
    float fValue;
};
class TESObjectSTAT : public TESBoundObject, public TESModel { ... };
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Entry Caller 1 | `TESObjectREFR::Load3D` (`TESObjectREFR.cpp:3844`) | `NO` | Calls `AddFlames(sp3D)` for any NIF with `BSXFlags::QFlame()` (bit `4`) when not `FireOff`. |
| Entry Caller 2 | `MagicProjectile` / `BipedAnim` / `TESScriptFunctions.cpp:1581,1602` | `NO` | Direct script/equipment/projectile calls to `AddFlames`/`RemoveFlames`. |
| Type Confusion Sink | `AddFlames` (`6158,6166-6168`) & `RemoveFlames` (`4051,4055-4058`) | `NO` | C-casts `TESGlobal*` (`0x35..0x3A`), `TESWorldSpace*` (`0x3C`), or `TESSkill*` (`0x3D..0x41`) to `TESObjectSTAT*` / `TESObject*` -> OOB `cModel` read + wild virtual call (`Clone3D`/`UnClone3D`). |
| Null Deref Sink | `AddFlames` (`6163`) | `NO` | `strncmp(pobj->GetName(), "BASE", 4)` crashes if any child `NiNode` of `FlameNode*` has `GetName() == nullptr`. |
| Wrong Receiver | `AddFlames` (`6164`) -> `NiNode::DetachChildAt` (`NiNode.cpp:196-210`) | Bounds-checked | `DetachChildAt` checks `i < m_kChildren.GetSize()` (no OOB), but detaches child `n` of `pobj` instead of `pobj` from `apNode`. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** A modded `.nif` with `BSXFlags = 4` (`QFlame() == true`) contains a `NiNode` named `"FlameNodeSmall"` (`pname[9] == 'S'`, or `"FlameNodeUpper"` `'U'`, or `"FlameNodeNew"` `'N'`), OR a `FlameNode0` containing an unnamed child `NiNode` (`m_pcName == nullptr`).
- **T1:** The player spawns or enters a cell containing a reference to that NIF (`player.placeatme` or console `AddFlames`).
- **T2:** `TESObjectREFR::Load3D` (`3844`) invokes `TESObjectREFR::AddFlames(sp3D)` (`6145`).
- **T3 (Type confusion):** For `"FlameNodeSmall"`, `isalpha('S')` is true; `tolower('S') - 0x39 = 0x73 - 0x39 = 0x3A`. `TESForm::GetFormByNumericID(0x3A)` returns `TESGlobal*` (`TimeScale`, which does not inherit `TESObject` or `TESModel`). Line `6166` reads `pflameObj->cModel.Length()` past the end of `TESGlobal` (immediate guard-page AV under `--guard-heap 1`, or reads non-zero heap data and calls `pflameObj->Clone3D(0)` via an out-of-bounds vtable slot at line `6168` -> `0xC0000005`). For `"FlameNodeUpper"` (`0x3C` `TESWorldSpace* Tamriel`), `cModel` aliases live `TESWorldSpace` fields and line `6168` dispatches a wild vtable slot -> `0xC0000005`.
- **T3 (Null deref):** For any `FlameNode0` with an unnamed child `NiNode`, line `6163` calls `strncmp(nullptr, "BASE", 4)` -> immediate `0xC0000005`.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `ModelLoader::LoadFlames` (`ModelLoader.cpp:4594-4599`, already cited in `S-45` for missing `if (pflameObj)`) uses the exact same `tolower(pname[9]) - 0x39` C-cast to `TESObjectSTAT*` without checking `GetFormType() == STAT_ID`, so it shares the identical `TESGlobal`/`TESWorldSpace`/`TESSkill` type confusion (and signed-char UB) before `AddFlames` even runs when queued asynchronously! Note that `TESScriptFunctions.cpp:1581` (`AddFlames` console/script command) bypasses `ModelLoader::LoadFlames` and hits `TESObjectREFR::AddFlames` directly.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
1. **Requires modded NIF asset (or console `AddFlames` on modded NIF):** Vanilla `Oblivion.esm` NIFs only use `FlameNode0..9` and `FlameNodeA..K`. However, `S-45` already confirmed that custom/modded `FlameNode*` NIF names are in-scope (`MOD_LIMITS`), and common modder names like `FlameNodeSmall` (`'S' -> 0x3A TimeScale`), `FlameNodeTorch` (`'T' -> 0x3B XMarker`), `FlameNodeNew` (`'N' -> 0x35 GameYear`), or `FlameNodeWall` (`'W' -> 0x3E TESSkill`) hit live vanilla non-STAT forms immediately.
2. **Async preload order:** If a NIF is loaded via `ModelLoader::LoadFlameNodes` -> `LoadFlames`, `LoadFlames` hits the same non-STAT C-cast first; synchronous `TESObjectREFR::AddFlames` / `RemoveFlames` (via `TESScriptFunctions.cpp:1581,1602`, `BipedAnim.cpp:550`, `MagicProjectile.cpp:305`, `TransChangeCallback:6293`) hits `TESObjectREFR.cpp` directly.

---

## EVIDENCE_PACKET: PKT-au1b2-04

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-au1b2-04`
- **Merged Stage-1 Leads:** `["AU-1B-2-L09"]`
- **Playbook Rule & Axes:** `PB-012` / `PB-011` (`RAW_PTR_LIFETIME`, `OBSE_RUNTIME`)
- **Primary Location & Symbol:** `src/TESShared/TESObjectREFR.cpp:5094-5189` (`TESObjectREFR::Copy`) + `src/OBSE/Commands_Inventory.cpp:380-391,3144-3159` (`CloneForm` / `Cmd_CloneForm_Execute`)
- **Impact Class:** `NULL_DEREF_CRASH`
- **`pr_relation`:** `NONE` *(Checked `new-coke/viblivion#71`, `gnarlyman/viblivion#15`, and `ISSUE_TRACKER.md` — untouched.)*

### Block 2: Defect Claim & Violated Engine Invariant
**Violated Invariant:** `TESObjectREFR::Copy` must guard nullable pointers (`GetObjectReference()`, `pTel->GetLinkedDoor()`, `Load3D()`, and `Get3D()`) before dereferencing them; and OBSE `Cmd_CloneForm_Execute` must reject or convert `TESObjectREFR*` arguments (`TryGetREFRParent`) before calling `CloneForm` -> `clone->Copy(formToClone)`.
**Mechanism:** Unlike adjacent `Cmd_IsClonedForm_Execute` (`3133`) and `Cmd_CompareNames_Execute` (`3168`), `Cmd_CloneForm_Execute` (`OBSE/Commands_Inventory.cpp:3144-3159`) omits `TryGetREFRParent(form)`, and `ExtractArgsEx` (`OBSE/GameAPI.cpp:457-497`) resolves any `ref` variable to a `TESObjectREFR*` without type filtering. `CloneForm` then constructs a new `TESObjectREFR` (`CreateFormOfType(0x31)`) and calls `clone->Copy(formToClone)` -> `TESObjectREFR::Copy`. Inside `TESObjectREFR::Copy`, if `pCopy->Get3D() != nullptr` and `Load3D()` returns `nullptr` (line `5149-5150`), or `tes->AttachModel(...)` skips 3D attachment (e.g., `!CanAttach3D` or `Load3D() == nullptr` at `TES.cpp:3803-3815`), or `pCopy` is a non-temporary `TREE_ID` ref whose cell is unloaded (neither branch sets `m_spData3D`), lines `5150` (`pNode->SetTranslate`) or `5164-5166` (`Get3D()->Update(0.0f, true)`) unconditionally dereference `nullptr` -> `0xC0000005`. Lines `5108` (`GetObjectReference()->GetFormType()`) and `5134` (`pLinked->m_Extra.RemoveTeleportPtr()`) likewise omit null checks.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

```cpp
// src/OBSE/Commands_Inventory.cpp:380-391, 3144-3159 (OBSE CloneForm passes TESObjectREFR* to TESObjectREFR::Copy)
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
...
static bool Cmd_CloneForm_Execute(COMMAND_ARGS)
{
	result = 0;
	UInt32* refResult = (UInt32*)&result;
	TESForm* form = NULL;
	ExtractArgsEx(paramInfo, arg1, opcodeOffset, scriptObj, eventList, &form);
	if (!form) {
		if (!thisObj) return true;
		form = ((TESForm*)thisObj->GetObjectReference());
	}

	TESForm* clonedForm = CloneForm(form);
	if (clonedForm) {
		*refResult = clonedForm->GetFormID();
	}

	return true;
}
```

```cpp
// src/TESShared/TESObjectREFR.cpp:5094-5168 (TESObjectREFR::Copy — unchecked GetObjectReference, pLinked, pNode, Get3D)
void TESObjectREFR::Copy(TESForm* apCopy)
{
    TESObjectREFR* pCopy = dynamic_cast<TESObjectREFR*>(apCopy);
    if (!pCopy)
        return;
    SetRefPersists(pCopy->GetRefPersists());
    CopyAllComponents(apCopy);
    if (GetObjectReference() && GetObjectReference() != pCopy->GetObjectReference())
        Set3D(0);
    float fOldScale = fRefScale;
    memcpy(&data.pObjectReference, &pCopy->data.pObjectReference, sizeof(OBJ_REFR));
    if ((fOldScale != pCopy->fRefScale && !IsActor())
        || (GetObjectReference()->GetFormType() == AMMO_ID && m_Extra.GetCount() != pCopy->m_Extra.GetCount()))
        Set3D(0);
    ...
    DoorTeleportData* pTel = this->m_Extra.GetTeleport();
    if (pTel)
    {
        DoorTeleportData* pCopyTel = pCopy->m_Extra.GetTeleport();
        if (!pCopyTel || pCopyTel->GetLinkedDoor() != pTel->GetLinkedDoor())
        {
            TESObjectREFR* pLinked = pTel->GetLinkedDoor();
            pLinked->m_Extra.RemoveTeleportPtr();
            pLinked->RemoveChange(CHANGE_DOOR_EXTRA_TELEPORT);
            pTel->SetLinkedDoor(0);
        }
    }
    m_Extra.CopyList(pCopy->GetExtra());
    SetScale(pCopy->fRefScale);
    if (pCopy->Get3D())
    {
        if (GetTemporary() && data.pObjectReference && data.pObjectReference->GetFormType() == TREE_ID)
            Set3D((NiNode*)((TESObject*)data.pObjectReference)->Clone3D(this, false));
        if (!Get3D() && pParentCell && tes->IsCellLoaded(pParentCell, false))
            tes->AttachModel(this, pParentCell, 0, 0);
        else if (!data.pObjectReference || data.pObjectReference->GetFormType() != TREE_ID)
        {
            NiNode* pNode = (NiNode*)Load3D();
            pNode->SetTranslate(GetLocationOnReference());
            NiMatrix3 kRot;
            pNode->SetRotate(GetOrientation());
            pNode->SetScale(TESObjectREFR::GetScale());
            if (pCopy->Get3D()->GetParent())
                pCopy->Get3D()->GetParent()->AttachChild(pNode, false);
        }
        if (Get3D() && GetObjectReference()->GetFormType() == LIGH_ID)
            ((TESObjectLIGH*)GetObjectReference())->GenDynamic(this, Get3D());
        if (GetAction(OBJECT_ACTION_OPEN_BY_DEFAULT))
            SetDoorOpenState(1, true);
        else
            SetDoorOpenState(0, true);
        bhkNiCollisionObject::ResetSim(Get3D(), 1);
        Get3D()->Update(0.0f, true);
        Get3D()->UpdateProperties();
        Get3D()->UpdateEffects();
    }
    else
        Set3D(0);
```

```cpp
// src/TESShared/TES.cpp:3803-3815 (TES::AttachModel can return with apRef->Get3D() == nullptr)
    if (!(UInt8)CanAttach3D(apRef))
        return;
    if (!abMoved)
        PreCloneMove(apRef);
    NiNode* pObj = (NiNode*)apObject;
    if (pObj)
    {
        if (!apRef->m_spData3D)
            apRef->Set3DSimple(pObj);
    }
    else
        pObj = (NiNode*)apRef->Load3D();
    if (pObj)
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Entry Caller | `Cmd_CloneForm_Execute` (`OBSE/Commands_Inventory.cpp:3144-3159`) | `NO` | Omits `TryGetREFRParent`; passes any `TESObjectREFR*` ref argument into `CloneForm()`. |
| Form Alloc | `TESDataHandler::CreateFormOfType` (`TESDataHandler.cpp:2240-2242`) | N/A | `case 0x31: pForm = new TESObjectREFR();` (also creates `Character`/`Creature` for `ACHR`/`ACRE`? Check: only `0x31` `REFR_ID` hits `case 0x31`). |
| Null Deref 1 | `TESObjectREFR::Copy` (`TESObjectREFR.cpp:5150-5153`) | `NO` | `pNode = (NiNode*)Load3D(); pNode->SetTranslate(...)` crashes when `Load3D()` returns `nullptr`. |
| Null Deref 2 | `TESObjectREFR::Copy` (`TESObjectREFR.cpp:5164-5166`) | `NO` | `Get3D()->Update(0.0f, true)` crashes whenever `AttachModel` skips 3D (`!CanAttach3D` / null `Load3D`) or non-temp `TREE_ID` skips both branches (note line `5157` explicitly checks `if (Get3D())`, proving `Get3D()` can be null!). |
| Null Deref 3/4 | `TESObjectREFR::Copy` (`TESObjectREFR.cpp:5108,5134`) | `NO` | Unchecked `GetObjectReference()->GetFormType()` and `pLinked->m_Extra.RemoveTeleportPtr()`. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** In a loaded exterior or interior cell, obtain a live `TESObjectREFR*` `R` whose `R->Get3D() != nullptr` — for instance, a placed `TREE_ID` reference whose `CanAttach3D` fails or whose cell is not loaded, OR a placed ref with `GetDeleted()`/`GetDisabled()` flag set while 3D is still attached, OR any placed `TESObjectREFR` whose `Load3D()` returns `nullptr` on the newly created clone (note `CloneForm` calls `Copy` BEFORE `AddFormToDataHandler`, so `clone->GetFormID() == 0` and `CanAttach3D` / `Load3D` may fail or return `nullptr` for markers/trees).
- **T1:** Run OBSE console/script `eval CloneForm <refID>` (or `let x := CloneForm refVar`).
- **T2:** `Cmd_CloneForm_Execute` (`OBSE/Commands_Inventory.cpp:3153`) passes `R` (`REFR_ID`) to `CloneForm` (`380-391`), which creates `clone = new TESObjectREFR()` and invokes `clone->Copy(R)`.
- **T3:** Inside `TESObjectREFR::Copy`, `pCopy->Get3D()` is non-null (`5141`). When `AttachModel` returns without setting `m_spData3D` (or `Load3D()` returns `nullptr` at `5149`), line `5150` (`pNode->SetTranslate`) or line `5164` (`Get3D()->Update(0.0f, true)`) dereferences `nullptr` -> `0xC0000005`.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `Cmd_IsClonedForm_Execute` (`OBSE/Commands_Inventory.cpp:3133`) and `Cmd_CompareNames_Execute` (`3168`) both properly call `TryGetREFRParent(form)` before operating on base forms; `Cmd_CloneForm_Execute` (`3150`) is the outlier that forgot `TryGetREFRParent(form)` (and also passes a `TESObjectREFR*` to `AddCreatedBaseObject(clone)` at line `388`).
- **Sink Call-Site Siblings:** `TESForm::CreateDuplicateForm` (`TESForm.cpp:1523`) is the only other `TESForm::Copy` caller that can dispatch to `TESObjectREFR::Copy`, and it has 0 external callers in `Oblivion64.exe`.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
1. **Does `eval CloneForm <ref>` pass `TESObjectREFR*` through `ExpressionEvaluator`?** In `OBSE/Commands_Inventory.cpp:3149`, `ExtractArgsEx` calls `ResolveForm` (`GameAPI.cpp:457-497`), which accepts any `TESForm*` from a `ref` variable or `ExpressionEvaluator` `kTokenType_Form`. Stage-3 should note that if `R` is a normal loaded non-tree static `TESObjectREFR` in a loaded cell, `AttachModel` calls `Load3D()` which succeeds — so triggering the null deref specifically requires a ref where `pCopy->Get3D() != nullptr` yet `clone`'s `AttachModel`/`Load3D()` leaves `Get3D() == nullptr` (e.g., a `TREE_ID` ref with `pParentCell == nullptr` or unloaded cell, or a ref where `CanAttach3D(clone)` returns `false`, or `pCopy->GetObjectReference() == nullptr` for line `5108`).
2. **Line `5134` (`pLinked->m_Extra.RemoveTeleportPtr()`):** On a fresh `new TESObjectREFR()` from `CloneForm`, `this->m_Extra.GetTeleport()` is initially `nullptr`, so line `5134` is only reachable if `TESObjectREFR::Copy` is called on an already-populated ref with a null-linked `ExtraTeleport`.

---

## EVIDENCE_PACKET: PKT-au1b2-05

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-au1b2-05`
- **Merged Stage-1 Leads:** `["AU-1B-2-L10"]`
- **Playbook Rule & Axes:** `PB-012` (`RAW_PTR_LIFETIME`)
- **Primary Location & Symbol:** `src/TESShared/TESObjectREFR.cpp:6256-6296` (`TESObjectREFR::TransChangeCallback`)
- **Impact Class:** `NULL_DEREF_CRASH`
- **`pr_relation`:** `NONE` *(Checked `new-coke/viblivion#71`, `gnarlyman/viblivion#15`, and `ISSUE_TRACKER.md` — untouched.)*

### Block 2: Defect Claim & Violated Engine Invariant
**Violated Invariant:** `TESObjectREFR::TransChangeCallback` must not dereference `pav` (`pSceneRef->Get3D()`) outside its own `if (pav)` guard, nor dereference `pSceneRef->pParentCell` outside its own `if (pCell)` guard.
**Mechanism:** Inside `TESObjectREFR::TransChangeCallback` (`6206-6315`), two explicit null guards are violated immediately below them: (1) when a Havok body falls below cell bounds (`!bMoved` at `6256`), `pav = (NiNode*)pSceneRef->Get3D()` is guarded at `6259-6263`, yet line `6265` unconditionally executes `pav->Update(0.0f, true)`; (2) `pCell = pSceneRef->GetParentCell()` is null-checked at `6217`, yet lines `6287-6290` read `prefcell = pSceneRef->pParentCell` and unconditionally call `prefcell->GetWaterHeight()` for any active lit `LIGH_ID` reference.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

```cpp
// src/BSHavok/bhkNiCollisionObject.cpp:415-421 (Sole invoker of TransChangeCallback)
    if (etf)
    {
        pobj->SetWorldRotate(arTrans.m_Rotate);
        pobj->SetWorldTranslate(arTrans.m_Translate);
        if (bhkNiCollisionObject::pTransChangeFunc && (((m_uFlags & 0x4) ? true : false)))
            bhkNiCollisionObject::pTransChangeFunc(this, etf);
    }
```

```cpp
// src/TESShared/TESObjectREFR.cpp:6206-6220, 6256-6296 (TransChangeCallback — breached null guards)
void TESObjectREFR::TransChangeCallback(bhkNiCollisionObject* apCollision, UInt32 aiChanged)
{
    NiAVObject* pSceneAV = apCollision->GetTargetObject();
    TESObjectREFR* pSceneRef = TESObjectREFR::FindReferenceFor3D(pSceneAV);
    if (!pSceneRef)
        return;
    if (aiChanged & 1)
    {
        TESObjectCELL* pCell = pSceneRef->GetParentCell();
        bool bMoved = false;
        bool bPlace = false;
        if (pCell)
        {
...
            if (!bMoved)
            {
                NiNode* pav = (NiNode*)pSceneRef->Get3D();
                if (pav)
                {
                    pav->SetTranslate(pSceneRef->GetStartingLocation());
                    pav->SetRotate(NiMatrix3::IDENTITY);
                }
                bhkNiCollisionObject::ResetSim(pav, 1);
                pav->Update(0.0f, true);
                bhkRigidBody* pbody = (bhkRigidBody*)(bhkWorldObject*)apCollision->GetWorldObject();
                if (pbody)
                {
                    float fmaxVel = pbody->GethkMaxLinearVelocity() * 0.25f;
                    if (fmaxVel > 5.0f)
                        pbody->SethkMaxLinearVelocity(fmaxVel);
                    else
                    {
                        apCollision->SetMotionType(hkMotion::MOTION_KEYFRAMED, 0);
                        apCollision->m_uFlags &= ~4;
                        Warning("Disabling collision on ref '%s' (%08X).", pSceneRef->GetFormEditorID(), pSceneRef->GetFormID());
                    }
                }
            }
        }
        NiPoint3 oldloc = pSceneRef->GetLocationOnReference();
        UInt8 ucOld = TESForm::AllowChanges(0);
        pSceneRef->data.Location = NiPoint3(pSceneAV->GetWorldTranslate());
        pSceneRef->AddChange(CHANGE_REFR_MOVE);
        TESForm::AllowChanges(ucOld);
        pSceneRef->AddChange(CHANGE_REFR_HAVOK_MOVE);
        if (pSceneRef->GetObjectReference()->GetFormType() == LIGH_ID && !((UInt8)(pSceneRef->GetFormFlags() >> 7) & 1))
        {
            TESObjectCELL* prefcell = pSceneRef->pParentCell;
            if (pSceneRef->GetLocationOnReference().z < prefcell->GetWaterHeight())
            {
                pSceneRef->SetFireOff(true);
                TESObjectREFR::RemoveFlames((NiNode*)pSceneRef->Get3D());
                pSceneRef->RemoveLight(false);
            }
        }
```

```cpp
// src/TESShared/TESObjectCELL.cpp:2823-2828 (GetWaterHeight dereferences this)
float TESObjectCELL::GetWaterHeight()
{
    if (!HasWater())
        return -FLT_MAX;
    return ExtraData.GetWaterHeight();
}
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Callback Registration | `TES::TES` (`TES.cpp:4671`) | N/A | Registers `TESObjectREFR::TransChangeCallback` as `bhkNiCollisionObject::pTransChangeFunc`. |
| Invoker | `bhkNiCollisionObject::SetTransform` (`bhkNiCollisionObject.cpp:419-420`) | `NO` | Invokes callback whenever an active Havok collision object (`m_uFlags & 4`) updates its `NiAVObject` transform. |
| Null Deref 1 | `TESObjectREFR::TransChangeCallback` (`TESObjectREFR.cpp:6259-6265`) | `NO` | Checks `if (pav)` on lines `6259-6263` then calls `pav->Update(0.0f, true)` unconditionally on line `6265`. |
| Null Deref 2 | `TESObjectREFR::TransChangeCallback` (`TESObjectREFR.cpp:6287-6290`) | `NO` | Checks `if (pCell)` on line `6217` then calls `prefcell->GetWaterHeight()` unconditionally on line `6289` for lit `LIGH_ID` refs. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** A lit Havok-simulated `LIGH_ID` reference (e.g., a dropped torch) has active collision (`m_uFlags & 4`) in `bhkWorld` and `TESObjectExtraData("REF")` on its `NiAVObject`, while its `pParentCell` has been cleared to `nullptr` (e.g., via `RemoveReference` without `DetachHavok`, such as a failed move/transfer or cross-cell detach gap).
- **T1:** Havok steps the body and calls `bhkNiCollisionObject::SetTransform` (`bhkNiCollisionObject.cpp:420`) -> `TESObjectREFR::TransChangeCallback(apCollision, 1)`.
- **T2:** Line `6217` (`if (pCell)`) safely skips the cell-bounds block because `pCell == nullptr`.
- **T3:** Line `6287` matches `LIGH_ID` and `!FireOff`, loads `prefcell = pSceneRef->pParentCell` (`nullptr`), and line `6289` calls `prefcell->GetWaterHeight()` -> `HasWater()` dereferences `nullptr` -> `0xC0000005`.
- *(Alternate witness for line `6265`)*: If a Havok body falls below cell bounds (`!bMoved`) while `pSceneRef->m_spData3D` is `nullptr` (despite `pSceneAV` still carrying `"REF"`), line `6265` dereferences `nullptr->Update(0.0f, true)`.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `TESObjectREFR::TransChangeCallback` (`6266`) also C-casts `apCollision->GetWorldObject()` to `bhkRigidBody*` without `NiDynamicCast` (unlike `LoadHavokDataForCollisionObject:5796` and `LoadHavokDataForCollisionObjectPreVersion81:5888`), though in practice `m_uFlags & 4` transform writeback is driven by rigid bodies.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
1. **Strict reachability of `pSceneRef->Get3D() == nullptr` or `pParentCell == nullptr` while `apCollision` is active in `bhkWorld`:** Normal `Set3D(0)` (`TESObjectREFR.cpp:3639-3649`) removes `"REF"` extra data (`sp3D->RemoveExtraData("REF")`) and calls `DetachHavok()` before zeroing `m_spData3D`, so `FindReferenceFor3D(pSceneAV)` normally returns `nullptr` once 3D is cleared. Similarly, `TESObjectCELL::RemoveReference` is normally paired with either `AddReference` to a new cell or `Set3D(0)` on cell unload. Stage-3 Carbon High should rigorously test whether any concrete gameplay path leaves a lit `LIGH_ID` ref with `pParentCell == nullptr` (or any ref with `m_spData3D == nullptr` and `"REF"` still attached) across a Havok step, or whether this should be shunted under `FP-004` (`DORMANT_BY_CALLERS`).

---

## EVIDENCE_PACKET: PKT-au1b2-06

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-au1b2-06`
- **Merged Stage-1 Leads:** `["AU-1B-2-L11"]`
- **Playbook Rule & Axes:** `PB-004` / `PB-012` (`BUFFER_ARITHMETIC`, `MOD_LIMITS`)
- **Primary Location & Symbol:** `src/TESShared/TESObjectREFR.cpp:7795-7801,7582-7586,6542-6565,6592-6613,4541-4572` (`Activate`, `ReplaceModel`, `InitAnimation`, `GetFormDetailedString`)
- **Impact Class:** `HEAP_STACK_OVERFLOW`
- **`pr_relation`:** `NONE` *(Checked `new-coke/viblivion#71`, `gnarlyman/viblivion#15`, and `ISSUE_TRACKER.md` — distinct from `G-166`/`G-169`/`G-174`/`S-43`/`S-52`.)*

### Block 2: Defect Claim & Violated Engine Invariant
**Violated Invariant:** All `sprintf`/`strcpy`/`strcat` formatting of plugin- or OBSE-controlled strings (`TESFullName`, `TESModel`, `NIFZ` filenames, `TESObjectCELL`/`TESWorldSpace` editor IDs) into fixed 260-byte (`MAX_PATH`) stack buffers must be length-bounded, and `strrchr(path, '\\')` on raw `TESModel::GetModel()` paths must be null-checked before `strcpy(pslash + 1, ...)`.
**Mechanism:** (1) `TESObjectREFR::Activate` (`7795-7801`) runs unbounded `sprintf` into `char tempString[MAX_PATH]` (`260` B) with two uncapped `TESFullName` strings whenever the activated reference is console-selected (`Interface::GetTargetREFR() == this`) -> deterministic `/GS` stack smash (`0xC0000409`); (2) `TESObjectREFR::ReplaceModel` (`7582-7586`) runs unbounded `strcpy` of uncapped `pcreature->GetModel()` into `char pfullPathFilename[260]` and immediately executes `strcpy(pslash + 1, pcreatureFileList->m_item)` with NO null check on `pslash = strrchr(..., '\\')` (writing to `0x1` -> `0xC0000005` on any backslash-free creature model path, or overflowing stack on long paths); (3) `InitAnimation` (`6542-6565`, `6592-6613`) and `GetFormDetailedString` (`4541-4572`) similarly perform unbounded `strcpy`/`strcat`/`sprintf` into `char[260]` stack buffers. *(Note: `strrchr` in `InitAnimation:6547,6596` is NOT null because `"Data\\Meshes\\"` is prepended.)*

### Block 3: Verbatim Primary & Multi-Hop Code Slices

```cpp
// src/TESShared/TESObjectREFR.cpp:7795-7801 (Activate — unbounded sprintf into char[MAX_PATH])
            if (Interface::GetTargetREFR() == this)
            {
                char tempString[MAX_PATH];
                sprintf(tempString, "'%s' activated %s '%s'", TESFullName::GetFullName(apActionRef->GetObjectReference()), GetObjectReference()->GetFormTypeString(),
                    TESFullName::GetFullName(GetObjectReference()));
                Interface::PrintLine(tempString);
            }
```

```cpp
// src/TESShared/TESObjectREFR.cpp:7582-7586 (ReplaceModel — unbounded strcpy + unchecked strrchr -> 0x1 write)
                char pfullPathFilename[260];
                strcpy(pfullPathFilename, pcreature->GetModel());
                char* pslash = strrchr(pfullPathFilename, '\\');
                strcpy(pslash + 1, pcreatureFileList->m_item);
```

```cpp
// src/TESShared/TESObjectREFR.cpp:6542-6565 (InitAnimation CREA — unbounded strcat/strcpy into char[260])
        char path[260];
        if (GetHealth() > 0.0f)
            pfileList = pModelLoader->BuildKFFileList(creature->GetModel(), 0);
        else
        {
            strcpy(path, "Data\\");
            strcat(path, "Meshes");
            strcat(path, "\\");
            strcat(path, TESModel::GetModel(GetObjectReference()));
            char* pslash = strrchr(path, '\\');
            strcpy(pslash, "\\Idle.KF");
            BSSimpleList<const char*>* pList = pModelLoader->BuildFileList(path, TESModel::GetModel(GetObjectReference()), 0);
            strcpy(pslash, "\\Death.KF");
            pfileList = pModelLoader->BuildFileList(path, TESModel::GetModel(GetObjectReference()), pList);
        }
        ...
        if (GetHealth() > 0.0f)
        {
            if (creature->HasKFFiles())
            {
                strcpy(path, creature->GetModel());
```

```cpp
// src/TESShared/TESObjectREFR.cpp:4541-4572 (GetFormDetailedString — unbounded sprintf into char[0x104])
void TESObjectREFR::GetFormDetailedString(BSStringT<char>& aString)
{
    char pbasestring[0x104];
    char pworldstring[0x104];
    char pcellstring[0x104];
    pbasestring[0] = 0;
    TESBoundObject*pbase = GetObjectReference();
    if (pbase)
        sprintf(pbasestring, " to %s form '%s' (%08X)", TESForm::GetFormTypeString(pbase->GetFormType()),
            pbase->GetFormEditorID(), pbase->GetFormID());
    pworldstring[0] = 0;
    TESObjectCELL* pcell = pParentCell;
    if (!pcell)
        pcell = GetSaveParentCell();
    if (pcell)
    {
        TESWorldSpace* pworld = pcell->GetWorldSpace();
        if (pworld)
            sprintf(pworldstring, " in WorldSpace '%s' (%08X)", pworld->GetFormEditorID(), pworld->GetFormID());
    }
    TESObjectCELL* pOwnCell = this->pParentCell;
    pcellstring[0] = 0;
    if (pOwnCell)
    {
        if (pOwnCell->GetInterior())
            { UInt32 uiID = pOwnCell->GetFormID(); sprintf(pcellstring, " in Cell '%s' (%08X)", pOwnCell->GetFormEditorID(), uiID); }
        else
        {
            sprintf(pcellstring, " in Cell '%s' (%08X) (%i, %i)", pOwnCell->GetFormEditorID(), pOwnCell->GetFormID(),
                pOwnCell->GetDataX(), pOwnCell->GetDataY());
        }
    }
    aString.SPrintF("%s Form '%s' (%08X)%s%s%s", TESForm::GetFormTypeString(cFormType), "", GetFormID(), pbasestring,
        pcellstring, pworldstring);
}
```

```cpp
// src/TESShared/TESFullName.cpp:31-35 & src/TESShared/TESModel.cpp:388-392 (Zero length cap on load)
    char* pMessage = (char*)_alloca(apFile->GetChunkSize());
    apFile->GetChunkData(pMessage, 0);
    apFullName->SetFullName(pMessage);
...
    char* pmessage = (char*)_alloca(apFile->GetChunkSize());
    apFile->GetChunkData(pmessage, 0);
    apModel->SetModel(pmessage);
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Data Source 1 | `TESFullName::Load` (`TESFullName.cpp:32-34`) / OBSE `SetName` | `NO` | Passes `maxSize = 0` (uncapped) into `GetChunkData`; `BSStringT<char>` stores arbitrary length (`<= 65535`). |
| Data Source 2 | `TESModel::Load` (`TESModel.cpp:389-391`) | `NO` | Passes `maxSize = 0` (uncapped) into `GetChunkData`; no `MAX_PATH` or backslash enforcement. |
| Overflow Sink 1 | `TESObjectREFR::Activate` (`TESObjectREFR.cpp:7797-7800`) | `NO` | Unbounded `sprintf` into `char tempString[260]` when ref is console-selected (`prid` / click). |
| Null+Overflow Sink 2 | `TESObjectREFR::ReplaceModel` (`TESObjectREFR.cpp:7582-7586`) | `NO` | Unchecked `strrchr` -> `strcpy((char*)0x1, ...)` (`0xC0000005`) on backslash-free creature model path + unbounded `strcpy` stack smash (`0xC0000409`). |
| Overflow Sink 3 | `TESObjectREFR::InitAnimation` (`TESObjectREFR.cpp:6542-6565,6592-6613`) | `NO` | Unbounded `strcat`/`strcpy` of `TESModel` path into `char path[260]`. |
| Overflow Sink 4 | `TESObjectREFR::GetFormDetailedString` (`TESObjectREFR.cpp:4541-4572`) | `NO` | Unbounded `sprintf` of `TESObjectCELL`/`TESWorldSpace` EDIDs (which ARE retained in non-CS builds) into `char[260]`. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0 (Standalone zero-`.esp` witness via `Activate`):** Launch `Oblivion64.exe` into any cell containing an activator/container/NPC `R`.
- **T1:** Select `R` in console (`prid <R>`) so `Interface::GetTargetREFR() == R`, and assign a `300`-character full name to `R`'s base object via OBSE console (`eval SetName "AAAA..."`) — or load a minimal `.esp` with a 300-char `FULL` record.
- **T2:** Activate `R` (press `Space`/interact or run `activate player` in console).
- **T3:** `TESObjectREFR::Activate` (`7795-7800`) formats `"'<player>' activated <type> '<300-char name>'"` into `char tempString[260]` via `sprintf`, smashing past the stack frame and `/GS` security cookie -> deterministic `0xC0000409` (`STATUS_STACK_BUFFER_OVERRUN`).
- **T0-alt (`ReplaceModel` null+1 write):** Load a minimal `.esp` defining a `CREA` with `MODL = "skeleton.nif"` (no `'\\'`) and a `NIFZ` entry; spawn it via `player.placeatme` -> `ReplaceModel` (`7584-7585`) calls `strcpy((char*)0x1, ...)` -> immediate `0xC0000005`.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `TESObjectREFR::InitAnimation` `NPC__ID` branch (`6592-6613`) duplicates the exact `CREA_ID` `char path[260]` overflow; `G-166` (`MagicShaderHitEffect.cpp:290`), `G-169` (`ExpressionEvaluator.cpp`), `G-174` (`Main.cpp` `DisplayDebugText`), `S-43` (`ModelLoader.cpp`), and `S-52` (`Main.cpp`) are parallel fixed-stack-buffer overflows in other units.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
1. **Console selection gate on `Activate`:** `TESObjectREFR::Activate:7795` requires `Interface::GetTargetREFR() == this` (an active console target, same debugging-UI reachability class as promoted `G-174`/`S-51` `sdt 0` + `tdt`). Meanwhile, `ReplaceModel` (`7582-7586`) and `InitAnimation` (`6542-6565`) require NO console interaction at all (triggered directly on loading any modded creature/NPC).
2. **`GetFormDetailedString` (`4541-4572`):** Non-CS `TESForm::GetFormEditorID()` returns `""` for base forms (`pbasestring` cannot overflow), but `TESObjectCELL` (`TESObjectCELL.cpp:997`) and `TESWorldSpace` (`TESDataHandler.cpp:2483`) DO retain full editor IDs in `Oblivion64.exe`, so `pcellstring[260]` and `pworldstring[260]` remain reachable on warning paths (`PackageList.cpp:120`, `TESParameters.cpp:153-199`).

---

## EVIDENCE_PACKET: PKT-au1b2-07

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-au1b2-07`
- **Merged Stage-1 Leads:** `["AU-1B-2-L14"]` *(Note: Sub-claim on `CHANGE_REFR_INVENTORY` null `pinventory` is DISPROVEN — `ExtraDataList::RemoveContainerChanges` destroys `ExtraContainerChanges` -> `delete pChanges` -> `InventoryChanges::~InventoryChanges` (`InventoryChanges.cpp:564-565`) calls `pRef->RemoveChange(CHANGE_REFR_INVENTORY)`.)*
- **Playbook Rule & Axes:** `PB-003` (`SAVELOAD_SYMMETRY`, `BUFFER_ARITHMETIC`)
- **Primary Location & Symbol:** `src/TESShared/TESObjectREFR.cpp:3747-3766,5714-5741` (`GetControllerManagerSaveSize` / `SaveControllerManager`)
- **Impact Class:** `SAVE_CORRUPTION`
- **`pr_relation`:** `NONE` *(Checked `new-coke/viblivion#71`, `gnarlyman/viblivion#15`, and `ISSUE_TRACKER.md` — untouched.)*

### Block 2: Defect Claim & Violated Engine Invariant
**Violated Invariant:** `GetControllerManagerSaveSize` and `SaveControllerManager` must serialize the exact same byte count so `TESObjectREFR::SaveGame` (`4614-4619`), `MagicModelHitEffect::SaveGame`, and `BSTempEffectParticle::SaveGame` emit accurate `.ess` block headers and consume the exact `CreateBuffer` allocation without desynchronizing `LoadAttachedAnimationForReference`.
**Mechanism:** `TESObjectREFR::GetControllerManagerSaveSize` (`3758-3759`) counts the full `UInt32 n = strlen(pseq->GetName())` into `isize`, whereas `TESObjectREFR::SaveControllerManager` (`5728-5730`) casts `strlen(pseq->GetName())` to `UInt8 clength` (`n % 256`) and writes only `clength` bytes. For any active `NiControllerSequence` with a name `>= 256` bytes (in a modded `.nif`/`.kf`), `SaveGame` records a block size `256 * k` bytes larger than `SaveControllerManager` actually writes — leaking `256 * k` bytes of uninitialized `g_formHeap` tail memory into the `.ess` record, truncating the saved sequence name so `LoadControllerManager` (`7320`) fails to match/restore animation state, and failing the exact-length assertion `(UInt8*)apBuffer + usSize + 2 != m_pBuffer` in `TESSaveLoadGame::LoadHavokDataForReference` (`TESSaveLoadGame.cpp:4273`).

### Block 3: Verbatim Primary & Multi-Hop Code Slices

```cpp
// src/TESShared/TESObjectREFR.cpp:3747-3766 (GetControllerManagerSaveSize — counts full strlen)
UInt16 TESObjectREFR::GetControllerManagerSaveSize(NiControllerManager* apManager)
{
    UInt16 isize = 2;
    if (apManager)
    {
        if (apManager->GetActive())
        {
            for (UInt32 i = 0; i < apManager->GetSequenceCount(); i++)
            {
                NiControllerSequence* pseq = apManager->m_kSequenceArray.GetAt(i);
                if (pseq && pseq->GetState())
                {
                    UInt32 n = strlen(pseq->GetName());
                    isize += (UInt16)(((BSAnimGroupSequence*)pseq)->GetSaveSize() + n + 1);
                }
            }
        }
    }
    return isize;
}
```

```cpp
// src/TESShared/TESObjectREFR.cpp:5714-5741 (SaveControllerManager — truncates clength to UInt8)
void TESObjectREFR::SaveControllerManager(NiControllerManager* apManager, float afTime)
{
    if (afTime == -1.0f)
        afTime = fCellAppTime;
    UInt16 icount = 0;
    UInt16* pcount = (UInt16*)pSaveLoadGame->GetBufferPointer();
    pSaveLoadGame->SaveGameData(&icount, 2);
    if (apManager && apManager->GetActive())
    {
        for (UInt32 n = 0; n < apManager->GetSequenceCount(); n++)
        {
            NiControllerSequence* pseq = apManager->m_kSequenceArray.GetAt(n);
            if (!pseq || !pseq->GetState())
                continue;
            UInt8 clength = (UInt8)strlen(pseq->GetName());
            pSaveLoadGame->SaveGameData(&clength, 1);
            pSaveLoadGame->SaveGameData((void*)pseq->GetName(), clength);
            ((BSAnimGroupSequence*)pseq)->SaveGame(afTime);
            icount++;
        }
    }
    *pcount = icount;
#ifdef XENON  // saves are little-endian
    NiEndian::Swap16((char*)pcount, 1);
#endif
}
```

```cpp
// src/TESShared/TESObjectREFR.cpp:4614-4620 (SaveGame writes GetAttachedAnimationSaveSize header)
    if ((aiFlags & CHANGE_REFR_ANIMATION) && !IsActor())
    {
        UInt16 isize = GetAttachedAnimationSaveSize();
        TESForm::SaveGameData(&isize, 2);
        if ((UInt16)isize)
            SaveAttachedAnimation();
    }
```

```cpp
// src/TESShared/TESObjectREFR.cpp:7306-7325 (LoadControllerManager reads UInt8 clength & fails match)
        if (pSaveLoadGame->GetCurrentVersion() < 0x15 || pSaveLoadGame->GetCurrentVersion() >= 0x17)
        {
            UInt8 clength;
            pSaveLoadGame->LoadGameData(&clength, 1);
            memset(pname, 0, MAX_PATH);
            pSaveLoadGame->LoadGameData(pname, clength);
        }
        BSAnimGroupSequence* pseq = 0;
        if (apManager)
        {
            for (UInt32 n = 0; n < isequenceCount; n++)
            {
                NiControllerSequence* pCandidate = apManager->m_kSequenceArray.GetAt(n);
                if (pCandidate && !strcmp(pCandidate->GetName(), pname))
                {
                    pseq = (BSAnimGroupSequence*)pCandidate;
                    break;
                }
            }
        }
```

```cpp
// src/TESShared/TESSaveLoadGame.cpp:4268-4277 (LoadHavokDataForReference — actually loads AttachedAnimation & asserts exact size)
void TESSaveLoadGame::LoadHavokDataForReference(TESObjectREFR* apRef, void* apBuffer)
{
    UInt8* pSaved = (UInt8*)m_pBuffer;
    m_pBuffer = (UInt8*)apBuffer;
    UInt16 usSize;
    pSaveLoadGame->LoadGameData(&usSize, 2);
    apRef->LoadAttachedAnimation(false);
    if ((UInt8*)apBuffer + usSize + 2 != m_pBuffer)
        MessageHandler::pHandler->Assert("LoadAttachedAnimations() call did not properly empty buffer.");
    m_pBuffer = pSaved;
}
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Sizer | `TESObjectREFR::GetControllerManagerSaveSize` (`TESObjectREFR.cpp:3747-3766`) | `NO` | Adds full `strlen(pseq->GetName())` to `UInt16 isize` without `UInt8` truncation or clamping. |
| Writer | `TESObjectREFR::SaveControllerManager` (`TESObjectREFR.cpp:5714-5741`) | `NO` | Truncates `clength = (UInt8)strlen(pseq->GetName())`, writing `256 * k` fewer bytes than sized. |
| Caller 1 | `TESObjectREFR::GetSaveSize` / `SaveGame` (`4589-4590,4614-4619`) | `NO` | Emits oversized `isize` header before `SaveAttachedAnimation`; subsequent fields (`CHANGE_REFR_HAVOK_MOVE` / `CHANGE_REFR_SCALE`) shift `256 * k` bytes earlier than `GetSaveSize` predicted, leaving trailing uninitialized `CreateBuffer` bytes in `.ess` AND causing `LoadGame` (`5360-5377`) to queue `isize` bytes that swallow the next fields (`Havok`/`Scale`) into `QueueAttachedAnimationLoad`! |
| Caller 2 | `MagicModelHitEffect::GetSaveSize` / `SaveGame` (`MagicModelHitEffect.cpp:86,103,114`) | `NO` | Identical sizer/writer byte-count drift corrupting `.ess` temp-effect stream. |
| Caller 3 | `BSTempEffectParticle::GetSaveSize` / `SaveGame` (`BSTempEffectParticle.cpp:105,133,137`) | `NO` | Identical sizer/writer byte-count drift; `icontrollerDataSize` mismatch causes `LoadGame` to desync subsequent fields. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** A modded animated activator/door/object NIF contains an active `NiControllerSequence` whose name is `260` characters (`>= 256`).
- **T1:** The player triggers the animation (`CHANGE_REFR_ANIMATION` set, plus e.g. `CHANGE_REFR_SCALE` or `CHANGE_REFR_HAVOK_MOVE`) and executes `save`.
- **T2:** `TESObjectREFR::GetAttachedAnimationSaveSize` -> `GetControllerManagerSaveSize` (`3758-3759`) counts `n = 260`, so `SaveGame` (`4616-4617`) writes `isize = 260 + 1 + seqSize + 4` as the animation block header.
- **T3:** `SaveAttachedAnimation` -> `SaveControllerManager` (`5728-5730`) casts `clength = (UInt8)260 = 4`, writing only `4` name bytes + `seqSize` — **256 bytes short** of `isize`. `SaveGame` then writes `CHANGE_REFR_HAVOK_MOVE` / `CHANGE_REFR_SCALE` immediately after (256 bytes before the end of `isize`).
- **T4:** On reload, `TESObjectREFR::LoadGame` (`5363-5365`) calls `QueueAttachedAnimationLoad(this, isize)` which consumes the full `isize` bytes (swallowing the adjacent `CHANGE_REFR_HAVOK_MOVE` and `CHANGE_REFR_SCALE` payloads!), and then reads `CHANGE_REFR_HAVOK_MOVE` / `CHANGE_REFR_SCALE` from the trailing uninitialized heap bytes written at the end of the `.ess` record -> **corrupt Havok size / corrupt `fRefScale` (NaN/garbage) + `LoadAttachedAnimations` assert failure + lost animation state**.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `MagicModelHitEffect` (`MagicModelHitEffect.cpp:86,103,114`) and `BSTempEffectParticle` (`BSTempEffectParticle.cpp:105,133,137`) invoke the same `GetControllerManagerSaveSize` / `SaveControllerManager` pair and suffer identical `.ess` field desynchronization.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
1. **Requires a modded `.nif`/`.kf` with an active `NiControllerSequence` name `>= 256` bytes:** Vanilla Oblivion NIF sequence names are short (`"Open"`, `"Close"`, `"Forward"`). However, NIF `NiFixedString` has no 255-byte limit, and `LoadGame` (`5363-5379`) genuinely consumes the subsequent `Havok`/`Scale` fields into `QueueAttachedAnimationLoad` whenever `SaveControllerManager` under-writes `isize`, making the save-stream desynchronization (`PB-003`) 100% deterministic if triggered.
2. **Note on `LoadControllerManager` (`7307-7312`):** `char pname[0x104]` (`260` bytes) is safely large enough for `UInt8 clength <= 255` plus zero-termination (`memset(pname, 0, MAX_PATH)`), so there is no stack overflow on load — the defect is purely `GetControllerManagerSaveSize` vs `SaveControllerManager` save-stream length asymmetry (`PB-003`).
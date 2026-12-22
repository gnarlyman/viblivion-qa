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

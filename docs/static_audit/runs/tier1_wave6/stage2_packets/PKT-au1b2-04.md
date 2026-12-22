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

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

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

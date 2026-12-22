## EVIDENCE_PACKET: PKT-au1a1b-08

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-au1a1b-08`
- **Merged Stage-1 Leads:** `["AU-1A-1b-L08"]`
- **Playbook Rule & Axes:** `PB-012` (`RAW_PTR_LIFETIME`, `SAVELOAD_SYMMETRY`)
- **Primary Location & Symbol:** `src/TESShared/TESSaveLoadGame.cpp:6043-6059` (`TESSaveLoadGame::CreateReference`), `src/TESShared/TESSaveLoadGame.cpp:6600-6615` (`TESSaveLoadGame::SaveInitialData`), `src/TESShared/TESSaveLoadGame.cpp:5880-5893` (`TESSaveLoadGame::UnloadForm`)
- **Impact Class:** `NULL_DEREF_CRASH`
- **`pr_relation`:** `NONE` *(Untouched by PRs `#71`, `#115`, `#144`.)*

### Block 2: Defect Claim & Violated Engine Invariant
Save/load reference creation and serialization must handle all valid projectile subtypes and null parent/persistent cell/worldspace pointers without null dereference. Three sites violate this:
1. **`CreateReference:6043-6059` (guaranteed crash on `MagicSprayProjectile`):** `MagicSystem::ProjectileType` defines `BALL = 0, BOLT = 1, SPRAY = 2, FOG = 3`, and `MagicProjectile::Launch` instantiates `MagicSprayProjectile` for `SPRAY = 2`. `SaveInitialData:6613` serializes `iBoundID = AddNumericIDToArray(GetProjectileType())`, but `CreateReference:6046-6057` handles only `case 0`, `case 1`, and `case 3`, leaving `pNew == nullptr` for `SPRAY = 2` (or any invalid value) and unconditionally executing `pform->SetFormID(aiFormID, true)` (`0xC0000005`).
2. **`SaveInitialData:6604`:** Even though line `6577` explicitly warns when a persistent reference has `!GetParentCell() && !GetExtra()->GetPersistentCell()`, line `6604` unconditionally dereferences `pref->GetExtra()->GetPersistentCell()->GetWorldSpace()->GetFormID()` — faulting if `GetPersistentCell()` is null OR if the persistent cell is an interior (`GetWorldSpace() == nullptr`).
3. **`UnloadForm:5889`:** When `MoveRefToNewSpace` (`TESObjectREFR.cpp:599-600`) calls `UnloadForm(apRef)` with `pParentCell == nullptr` (unloaded exterior target cell for a non-persistent low-process mobile object), `if (pParentCell && pParentCell->GetInterior())` takes the `else` branch and unconditionally calls `pref->GetWorldSpace()->GetFormID()`, faulting on null `GetWorldSpace()`.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

```cpp
// src/TESShared/Magic/MagicSystem.h:236-243 (SPRAY = 2 exists)
    enum ProjectileType
    {
        BALL                  = 0,
        BOLT                  = 1,
        SPRAY                 = 2,
        FOG                   = 3,
        PROJECTILE_TYPE_COUNT = 4,
    };
```

```cpp
// src/Oblivion/Magic/MagicProjectile.cpp:349-369 (MagicProjectile::Launch creates MagicSprayProjectile)
    switch (apAVEffect->GetProjectileType())
    {
    case MagicSystem::BALL:
        pprojectile = new MagicBallProjectile(apCaster, apSpell, apDominantEffect, pavEffect, aOrigin, aRotation,
            apData3D, apLight);
        break;
    case MagicSystem::BOLT:
        pprojectile = new MagicBoltProjectile(apCaster, apSpell, apDominantEffect, pavEffect, aOrigin, aRotation);
        break;
    case MagicSystem::FOG:
        pprojectile = new MagicFogProjectile(apCaster, apSpell, apDominantEffect, pavEffect, aOrigin, aRotation,
            apData3D, apLight);
        break;
    case MagicSystem::SPRAY:
        pprojectile = new MagicSprayProjectile(apCaster, apSpell, apDominantEffect, pavEffect, aOrigin, aRotation);
        break;
    default:
        return;
    }
    if (pprojectile)
        g_processManager.AddReference(pprojectile, PROCESS_TYPE_HIGH, 0, 0, 0);
```

```cpp
// src/TESShared/TESSaveLoadGame.cpp:6043-6060 (CreateReference — missing case 2 & unchecked pform)
    else if (pData->eType == CREATED_REFERENCE_MAGICPROJECTILE)
    {
        TESForm* pNew = 0;
        switch (pData->iBoundID)
        {
        case 0:
            pNew = new MagicBallProjectile();
            break;
        case 3:
            pNew = new MagicFogProjectile();
            break;
        case 1:
            pNew = new MagicBoltProjectile();
            break;
        }
        pform = pNew;
        pform->SetFormID(aiFormID, true);
    }
```

```cpp
// src/TESShared/TESSaveLoadGame.cpp:6573-6616 (SaveInitialData — unchecked GetPersistentCell()->GetWorldSpace() and GetDominantEffect())
    else
    {
        if (!pref->GetRefPersists())
            Warning("Error saving reference %08X: Non-persistent reference has no parent cell", pref->GetFormID());
        if (pref->GetRefPersists() && !pref->GetExtra()->GetPersistentCell())
            Warning("Error saving reference %08X:Persistent reference has no parent cell and no persistent cell extra data", pref->GetFormID());
...
    if (aiFlags & 2)
    {
        CreatedReferenceData createdData;
        if (pref->GetObjectReference())
            createdData.iBoundID = AddNumericIDToArray(pref->GetObjectReference()->GetFormID());
        createdData.RefData = refData;
        ArrowProjectile* parrowProjectile = dynamic_cast<ArrowProjectile*>(pref);
        MagicProjectile* pmagicProjectile = dynamic_cast<MagicProjectile*>(pref);
        if (pref->GetRefPersists())
        {
            createdData.eType = CREATED_REFERENCE_PERSISTENT;
            if (!createdData.RefData.iLocationID)
                createdData.RefData.iLocationID = AddNumericIDToArray(pref->GetExtra()->GetPersistentCell()->GetWorldSpace()->GetFormID());
        }
        else if (parrowProjectile)
        {
            createdData.eType = CREATED_REFERENCE_ARROWPROJECTILE;
        }
        else if (pmagicProjectile)
        {
            createdData.eType = CREATED_REFERENCE_MAGICPROJECTILE;
            createdData.iBoundID = AddNumericIDToArray(pmagicProjectile->GetDominantEffect()->GetEffectSetting()->GetProjectileType());
        }
```

```cpp
// src/TESShared/TESObjectREFR.cpp:594-603 (MoveRefToNewSpace caller passes pParentCell == pnewcell, possibly null)
    if (apRef->IsMobileObject() && !bloaded)
    {
        g_processManager.AddActorToTempChangeList((MobileObject*)apRef);
        if (!apInterior && ((MobileObject*)apRef)->GetDesiredProcessLevel() == PROCESS_TYPE_LOW && !apRef->GetRefPersists())
        {
            apRef->SetParentCell(pnewcell);
            pSaveLoadGame->UnloadForm(apRef);
            apRef->SetParentCell(apInterior);
        }
    }
```

```cpp
// src/TESShared/TESSaveLoadGame.cpp:5880-5893 (UnloadForm — null GetWorldSpace() when pParentCell == nullptr)
        TESObjectREFR* pref = dynamic_cast<TESObjectREFR*>(apForm);
        if (pref)
        {
            TESObjectCELL* pParentCell = pref->GetParentCell();
            if (pParentCell && pParentCell->GetInterior())
            {
                m_pInteriorCellMap->AddReference(pParentCell->GetFormID(), pref->GetFormID());
            }
            else
            {
                UInt32 uiFormID = pref->GetFormID();
                UInt32 uiWorldID = pref->GetWorldSpace()->GetFormID();
                m_pExteriorCellMap->AddReference(uiWorldID, uiFormID, pref->GetLocationOnReference());
            }
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Producer | `MagicProjectile::Launch` (`MagicProjectile.cpp:362-369`) | `NO` | Creates `MagicSprayProjectile` (`ProjectileType == 2`) for any `SPRAY` effect. |
| Saver | `TESSaveLoadGame::SaveInitialData` (`TESSaveLoadGame.cpp:6604,6613`) | `NO` | Writes `iBoundID = AddNumericIDToArray(2)` for spray; dereferences `GetPersistentCell()->GetWorldSpace()->GetFormID()` unchecked; dereferences `GetDominantEffect()->GetEffectSetting()` unchecked. |
| Loader | `TESSaveLoadGame::CreateReference` (`TESSaveLoadGame.cpp:6043-6059`) | `NO` | Missing `case 2:` and missing `if (pform)` before `pform->SetFormID(aiFormID, true)`. |
| Unload Caller | `TESObjectREFR::MoveRefToNewSpace` (`TESObjectREFR.cpp:599-600`) | `NO` | Sets `pParentCell = pnewcell` (which can be `nullptr` when moving to an unloaded exterior cell) before calling `UnloadForm(apRef)`. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- `T0` (`CreateReference` crash): Cast a spell whose `EffectSetting::GetProjectileType()` is `MagicSystem::SPRAY` (`2`) (via `.esp` or OBSE `SetMagicEffectProjectileType`), creating a live `MagicSprayProjectile` (`MagicProjectile::Launch:363`).
- `T1`: Save the game while the projectile is in flight (`SaveInitialData:6613` writes `eType = CREATED_REFERENCE_MAGICPROJECTILE`, `iBoundID = AddNumericIDToArray(2)`).
- `T2`: Load that save (`LoadGame` -> `CreateReference:6043-6059`).
- `T3`: `switch (pData->iBoundID)` hits no case (`2` omitted), leaving `pform == nullptr`; line `6059` executes `pform->SetFormID(aiFormID, true)` -> immediate `0xC0000005` crash.
- `T4` (`SaveInitialData:6604` crash): A dynamically created persistent reference (`CREATED_REFERENCE_PERSISTENT`, `iflags & 2`) with `pParentCell == nullptr` (e.g., detached during `LoadInitialData:6812` `pref->SetParentCell(0)` on missing cell/plugin, or created in an interior persistent cell) is saved -> `SaveInitialData:6604` dereferences null `GetPersistentCell()` or null `GetWorldSpace()` -> `0xC0000005`.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `CreateReference` lines `6029-6039` properly guard `pbound` for non-magic references, and `else` at `6061` leaves `pform == 0` safely because `if (pform)` guards line `6066` — only the `CREATED_REFERENCE_MAGICPROJECTILE` branch calls `pform->SetFormID` unconditionally.
- **Sink Call-Site Siblings:** `UnloadForm:5898` also calls `pcell->GetWorldSpace()->GetFormID()` when `iflags & 4` (`CHANGE_CELL_CREATED`), though created cells are exterior.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- Vanilla `Oblivion.esm` may not define any `MGEF` using `ProjectileType::SPRAY` (2), though the engine enum, `MagicProjectile::Launch`, and `MagicSprayProjectile` class are fully compiled in `Oblivion64.exe` and mods/OBSE can set projectile type `2` (and a malformed `.ess` with any `iBoundID != 0,1,3` also crashes `CreateReference:6059` immediately).
- In `SaveInitialData:6562`, `ReferenceData refData;` default constructor initializes `iLocationID = 0`; when `pParentCell == nullptr`, `createdData.RefData.iLocationID` is `0`, unconditionally entering line `6604`. Note that `LoadInitialData:6806-6814` explicitly detaches persistent references (`pref->SetParentCell(0)`) when their saved location cannot be resolved (e.g. missing plugin), which directly arms `SaveInitialData:6604` on the very next save!

---

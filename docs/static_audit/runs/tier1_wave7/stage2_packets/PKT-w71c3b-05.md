## EVIDENCE_PACKET: PKT-w71c3b-05

### (1) Header & Dedup Metadata
- **Packet ID:** `PKT-w71c3b-05`
- **Source Leads:** `L-w7-1c3b-10`
- **Audit Unit / Slice:** `AU-1C-3-2` / `AU-1C-3b` (`origin/main` @ `81c0ecd`)
- **Primary File / Symbol:** `src/Oblivion/AI/PlayerCharacter.cpp:10636-10717` (`PlayerCharacter::PositionPlayer`)
- **Rule / Invariant Axes / Severity:** `PB-012` | `RAW_PTR_LIFETIME` | **`HIGH`**
- **PR Relation:** `NONE`
- **Dedup Check (`G-154..G-183`, `S-1..S-108`):** Distinct from all `G-*` / `S-*`.

### (2) Defect Claim & Violated Invariant
- `PlayerCharacter::PositionPlayer(NiPoint3 aPos, NiPoint3 aAngle, TESObjectCELL* apCell, bool abResetWeather)` has two unchecked null-pointer dereferences on `apCell` / `ptargetworld`:
  1. **Unchecked `apCell = ptargetworld->GetCellFromCellCoord(iparamcellx, iparamcelly)` (`10703`) -> `apCell->AddReference(this)` (`10716`):** In the exterior branch (`10666-10705`), `PositionPlayer` saves the input cell's `(iparamcellx, iparamcelly)`, calls `tes->ClearAllCells(false, true)` when changing worldspaces (`10680`), and calls `tes->LeaveInterior(&aPos)` (`10701`) which loads the `uGridsToLoad` grid centered around **`aPos`** — NOT around `(iparamcellx, iparamcelly)`. Line `10703` then unconditionally overwrites `apCell = ptargetworld->GetCellFromCellCoord(iparamcellx, iparamcelly)` (without checking `ptargetworld != nullptr` OR checking whether `GetCellFromCellCoord` returned `nullptr`) and line `10716` dereferences `apCell->AddReference(this)`. Whenever an exterior `PositionCell` (or mismatched door/script teleport) specifies coordinates outside the `uGridsToLoad` radius of `apCell`'s `(DataX, DataY)` (or `apCell` was unloaded by `ClearAllCells`), `GetCellFromCellCoord` returns `nullptr` (`TESWorldSpace.cpp:1759`) and line `10716` crashes deterministically with `0xC0000005`.
  2. **Unchecked `apCell->GetWorldSpace()` (`10639`) before 5 `if (apCell)` guards (`10652,10670,10678,10683,10761`):** Callers such as `Main.cpp:2989` (`GetCellFromWorldCoord(...)` unchecked during cell tests) and `PlayerCharacter.cpp:8225` (`GoToJail` passing `ptel->GetTeleportCell()` unchecked) can pass `apCell == nullptr`, faulting immediately at `10639`.

### (3) Verbatim Primary & Multi-Hop Code Slices (`var\audit_tree\`)
```cpp
// src/Oblivion/AI/PlayerCharacter.cpp:10636-10718 (PlayerCharacter::PositionPlayer)
void PlayerCharacter::PositionPlayer(NiPoint3 aPos, NiPoint3 aAngle, TESObjectCELL* apCell, bool abResetWeather)
{
    TESWorldSpace* pcurrworld = GetWorldSpace();
    TESWorldSpace* ptargetworld = apCell->GetWorldSpace(); // unchecked despite if (apCell) below
    ...
    if (apCell && apCell->GetInterior())
    {
        ...
    }
    else
    {
        SInt32 iparamcellx = 0x7FFFFFFF;
        SInt32 iparamcelly = 0x7FFFFFFF;
        if (apCell)
        {
            iparamcellx = apCell->GetDataX();
            iparamcelly = apCell->GetDataY();
        }
        if (pcurrworld && pcurrworld != ptargetworld && !pSaveLoadGame->GetLoading())
        {
            if (apCell)
                tes->RemoveCellFromExteriorBuffer(apCell, false);
            tes->ClearAllCells(false, true);
            tes->CleanUpUnusedTextures(false);
        }
        if (apCell)
        {
            ...
            tes->SetWorldSpace(ptargetworld);
        }
        tes->LeaveInterior(&aPos);
        apCell = ptargetworld->GetCellFromCellCoord(iparamcellx, iparamcelly); // nullable!
    }
    ...
    TESObjectREFR::SetParentCell(0);
    apCell->AddReference(this); // CRASH if GetCellFromCellCoord returned nullptr!

// src/TESShared/TESWorldSpace.cpp:1749-1762 (TESWorldSpace::GetCellFromCellCoord)
TESObjectCELL* TESWorldSpace::GetCellFromCellCoord(SInt32 aiX, SInt32 aiY)
{
    if (aiX > 0x7FFF || aiY > 0x7FFF || aiX < -0x8000 || aiY < -0x8000)
    {
        Warning("Trying to get exterior cell for invalid cell coordinate. Values must be between %i and %i.", -0x8000, 0x7FFF);
        return 0;
    }
    TESObjectCELL* pCell = 0;
#ifdef VIBLIVION
    ScopedCellMapLock kCellMapLock;
#endif
    if (pCellMap->GetAt(GetKeyForCellCoord(aiX, aiY), pCell))
        return pCell;
    return 0;
}

// src/TESShared/TESScriptFunctions.cpp:7476-7480 (Script::PositionCellFunction)
    if (apRefObject == pPlayer)
    {
        if (pCell)
            pPlayer->PositionPlayer(position, rotation, pCell, 1);
    }

// src/Oblivion/Misc/Main.cpp:2989 (unchecked GetCellFromWorldCoord caller)
            pPlayer->PositionPlayer(*pPos, *pRot, tes->GetWorldSpace()->GetCellFromWorldCoord(pPlayer->GetLocationOnReference()), 0);
```

### (4) Defense-Counsel Counter-Evidence Check (`FP-001..FP-013`)
- **Dropped sub-claim (`paudio` at `10807-10812, 10818`):** Verified `Main::Main` (`Main.cpp:7014`) unconditionally allocates `pAudioManager = new AudioManager(hWnd);` at startup and only deletes it in `Main::~Main` (`Main.cpp:475`) at process exit; even without an audio device, `appMain->GetAudioManager()` is non-null (`FP-004`, dropped).
- **Primary claim verified:** `Script::PositionCellFunction` (`TESScriptFunctions.cpp:7456-7480`) accepts any named `TESObjectCELL*` (including exterior cells) and arbitrary `(fX, fY, fZ)` without checking that `(fX >> 12, fY >> 12)` matches `(pCell->GetDataX(), pCell->GetDataY())`. When changing worldspaces (`ClearAllCells` at `10680`) or moving from interior (`LeaveInterior(&aPos)` at `10701`), `pCell`'s coordinates are absent from `ptargetworld->pCellMap`, so `GetCellFromCellCoord` returns `nullptr` and `apCell->AddReference(this)` at `10716` faults deterministically. None of `FP-001..FP-013` apply.

### (5) Minimal Stage-4 Runtime Repro Sketch
- Launch `Oblivion64.exe`, load any save (e.g., inside `TestingHall` or `Tamriel` exterior).
- Open console (`~`) and run `PositionCell` targeting a named exterior cell in another worldspace (or far from `(200000, 200000)`), e.g.:
  `player.PositionCell 200000 200000 0 0 AnvilWorld` (or any exterior cell EditorID such as `ICMarketDistrict` / `BravilWorld` whose `(DataX, DataY)` lies outside the grid around `(48, 48)`).
- **Oracle:** Immediate `0xC0000005` null dereference at `PlayerCharacter::PositionPlayer` (`PlayerCharacter.cpp:10716`, `apCell->AddReference(this)`).

---

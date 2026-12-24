## EVIDENCE_PACKET: PKT-w81c5mh-07

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81c5mh-07`
- **Merged Stage-1 Leads:** `["w8_1c5_mh-L11"]`
- **Playbook Rule & Axes:** `PB-003`, `PB-001` (`SAVELOAD_SYMMETRY`, `RAW_PTR_LIFETIME`)
- **Primary Location & Symbol:** `src/Oblivion/AI/MiddleHighProcess.cpp:3084-3156, 2113-2118, 3074-3079, 1928-1934, 1971-1973` (`MiddleHighProcess::Revert`, `LoadGame`, `InitLoadGame`, `SaveGame`)
- **Impact Class:** `UAF_CRASH`
- **`pr_relation`:** `NONE` *(Untouched by open PRs or tracked `G-*`/`S-*` issues.)*

### Block 2: Defect Claim & Violated Engine Invariant
`MiddleHighProcess::Revert` clears `pCurrentFurniture`, `pCommandingActor`, `pLastBoundWeapon`, and `pCurrentWeaponEffect`, but **omits** three raw non-refcounted form/target pointers: `pCurrentSpell` (`MagicItem*`), `pCurrentPackageSpell` (`MagicItem*`), and `pDesiredTarget` (`MagicTarget*`). Because `MobileObject::Revert` (`MobileObject.cpp:391-400`) keeps `pCurrentProcess` alive on enabled non-deleted persistent actors across save-load and world reset, any persistent actor that held a Session-A created `0xFFxxxxxx` `MagicItem*` (crafted spell/potion/enchantment) or `0xFFxxxxxx` `MagicTarget*` retains dangling pointers into freed Session-A memory whenever Session B does not overwrite them (unmodified actor in target save, New Game after Exit-to-Main-Menu, or `< 0x71` saves for `pCurrentPackageSpell`), crashing in `SaveGame`, `ProcessFlee`, `ProcessChooseSpell`, or `Actor::UpdateMagic`.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

`src/Oblivion/AI/MiddleHighProcess.h:662-663, 690`
```cpp
    MagicItem* pCurrentSpell;                      // 144. Name src: OR PDB
    MagicItem* pCurrentPackageSpell;               // 148. Name src: OR PDB
```
```cpp
    MagicTarget* pDesiredTarget;        // 178. Name src: OR PDB
```

`src/Oblivion/AI/MobileObject.cpp:390-401` (`pCurrentProcess` survives `Revert` on live persistent actors)
```cpp
    TESObjectREFR::Revert(aiFlags);
    if (pCurrentProcess)
        // BaseProcess::Unk_101
        this->pCurrentProcess->Revert(aiFlags, this);
    if (pSaveLoadGame->GetRevertAfter() && pSaveLoadGame->GetRevertingCurrentChanges()
        && pCurrentProcess && (GetDisabled() || GetDelete()))
    {
        g_processManager.RemoveReference(this, (PROCESS_TYPE)pCurrentProcess->GetProcessLevel());
        delete pCurrentProcess;
        pCurrentProcess = 0;
    }
}
```

`src/Oblivion/AI/MiddleHighProcess.cpp:3108-3156` (`Revert` clears siblings but omits `pCurrentSpell`, `pCurrentPackageSpell`, `pDesiredTarget`)
```cpp
    if (pSaveLoadGame->GetRevertBefore())
    {
        if ((aiFlags & CHANGE_REFR_ANIMATION) && pAnimation)
            this->pAnimation->Revert((Actor*)pmob);
        ActiveEffect::RevertActiveEffectList(pActiveEffectList, pactor);
        if (pactor)
            EndMoveMessage(pactor);
        bWantWeaponDrawn = 0;
        SetSitSleepState(pactor, SIT_SLEEP_NORMAL, 0, 0x7F);
        pCurrentFurniture = 0;
        cCurrentFurnitureIndex = 0x7F;
        DeadDetectList.RemoveAll();
        bWeaponBow = 0;
        bWeaponStaff = 0;
        iSoul = -1;
        pCommandingActor = 0;
        pLastBoundWeapon = 0;
        fWeaponValue = -1.0f;
        pPathSystem = 0;
        iRunOnceProcedureIndex = 0;
        bWeaponDrawn = 0;
        iNumberItemsActivate = 0;
        fPursueTimer = 0.0f;
        bBeenAttacked = 0;
        fTorchEvalTimer = 0.0f;
        eUseItem = POTYPE_NONE;
        fEquippedWeight = 0.0f;
        bCheckMagicNode = 0;
        pCurrentWeaponEffect = 0;
        fAlphaMult = 1.0f;
        fScriptRefractPower = 0.0f;
        uiFlareFlags = 0;
        bRefreshFlareFlags = false;
        bDoneOnce = 1;
        fEssentialDownTimer = 0.0f;
        bPickPocketed = 0;
        bDoneClothesChange = 0;
        bRefreshMagicShaderEffects = false;
        pSavedAquireObject = 0;
        bDetectLifeDetected = 0;
        RefListChairBed.RemoveAll();
        if (pAttachedArrowList)
        {
            this->pAttachedArrowList->RemoveAll();
            delete pAttachedArrowList;
            pAttachedArrowList = 0;
        }
    }
```

`src/Oblivion/AI/MiddleHighProcess.cpp:1927-1934, 1970-1974` (`SaveGame` virtual-call deref sinks)
```cpp
        UInt32 icurrentSpellID = 0;
        if (pCurrentSpell)
            icurrentSpellID = ((MagicItem*)pCurrentSpell)->GetMagicItemFormID();
        pSaveLoadGame->SaveNumericID(&icurrentSpellID, 4);
        UInt32 idesiredTargetID = 0;
        if (pDesiredTarget)
            idesiredTargetID = pDesiredTarget->GetMagicTargetFormID();
        pSaveLoadGame->SaveNumericID(&idesiredTargetID, 4);
```
```cpp
        if (pSaveLoadGame->GetCurrentVersion() >= 0x71)
        {
            UInt32 icurrentPackageSpellID = 0;
            if (pCurrentPackageSpell)
                icurrentPackageSpellID = ((MagicItem*)pCurrentPackageSpell)->GetMagicItemFormID();
            pSaveLoadGame->SaveNumericID(&icurrentPackageSpellID, 4);
        }
```

`src/Oblivion/AI/MiddleHighProcess.cpp:2113-2118, 3074-3079` (`< 0x71` version skip for `pCurrentPackageSpell`)
```cpp
    if (pSaveLoadGame->GetCurrentVersion() >= 0x71)
    {
        UInt32 icurrentPackageSpellID;
        pSaveLoadGame->LoadNumericID(&icurrentPackageSpellID, 4);
        pCurrentPackageSpell = (MagicItem*)(uintptr_t)icurrentPackageSpellID;
    }
```
```cpp
    if (pSaveLoadGame->GetCurrentVersion() >= 0x71)
    {
        UInt32 icurrentPackageSpellID = (UInt32)(uintptr_t)pCurrentPackageSpell;
        if (icurrentPackageSpellID)
            pCurrentPackageSpell = (MagicItem*)MagicItem::GetMagicItemByNumericID(icurrentPackageSpellID);
    }
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Write Sites | `Actor.cpp:2463-2478,7205,10275,11504,11596,12828`; `MiddleHighProcess.cpp:173` | `NO` | Stores raw `MagicItem*` (including `0xFFxxxxxx` crafted potions/spells/enchantments) and `MagicTarget*` (including `0xFFxxxxxx` actors and `NonActorMagicTarget`). |
| Teardown Sink 1 | `MiddleHighProcess::Revert` (`MiddleHighProcess.cpp:3084-3156`) | `NO` | Omits `pCurrentSpell = 0`, `pCurrentPackageSpell = 0`, `pDesiredTarget = 0`. |
| Teardown Sink 2 | `ProcessLists::ReferDestructorNullOut` (`ProcessLists.cpp:3606-3609`) | `PARTIAL` | Scrubs `pDesiredTarget` only for `apActor->IsActor()` in lists `0..4` (skips `pPlayer`, non-actor `MagicTarget`s, and never scrubs `pCurrentSpell` / `pCurrentPackageSpell`). |
| Deref Sinks | `MiddleHighProcess::SaveGame:1929,1933,1972`; `ProcessFlee:3817`; `ProcessChooseSpell:1472`; `Actor.cpp:5317`; `HighProcess.cpp:5436,9148` | `NO` | Virtual calls `GetMagicItemFormID()`, `GetMagicTargetFormID()`, `IsLoaded()`, `GetCostliestEffect()` on dangling pointers. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** In Session A (`Oblivion64.exe --guard-heap 1`), `pPlayer` (or a persistent NPC in `HighProcess`/`MiddleHighProcess`) holds a `0xFFxxxxxx` crafted potion/spell/enchantment in `pCurrentSpell` (e.g., via `Actor::DrinkPotion` / `Actor::AttackHandling` at `Actor.cpp:2463-2478, 11596, 12828`) and/or a `0xFFxxxxxx` summoned creature in `pDesiredTarget` (`Actor.cpp:2464`).
- **T1:** Load Session B (a save where that persistent NPC has no saved `MiddleHighProcess` change block, or load a pre-`0x71` save for `pCurrentPackageSpell`, or Exit-to-Main-Menu -> New Game where `pPlayer` / persistent actors revert). `TESSaveLoadGame` deletes all Session-A `0xFFxxxxxx` created forms and invokes `Actor::Revert` -> `MobileObject::Revert` -> `MiddleHighProcess::Revert`.
- **T2:** `MiddleHighProcess::Revert` (`:3108-3156`) never clears `pCurrentSpell`, `pCurrentPackageSpell`, or `pDesiredTarget`, and `MobileObject::Revert` (`:394-400`) keeps `pCurrentProcess` alive on enabled persistent actors.
- **T3:** Next `SaveGame` (`MiddleHighProcess.cpp:1929, 1933, 1972`) or AI spell evaluation (`Actor.cpp:5317`, `HighProcess.cpp:5436`) makes a virtual call on the freed Session-A `MagicItem*` / `MagicTarget*` -> deterministic `0xC0000005` UAF under `--guard-heap 1`.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `pCurrentFurniture` and `pCommandingActor` ARE cleared in `MiddleHighProcess::Revert` (`:3118, :3124`), proving the omission of `pCurrentSpell`, `pCurrentPackageSpell`, and `pDesiredTarget` is an oversight.
- **Sink Call-Site Siblings:** `HighProcess.cpp:5434-5445, 9146-9161`, `Actor.cpp:5158-5159, 5312-5326`, `MiddleHighProcess.cpp:1470-1481, 3815-3826`.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- For `pPlayer`, `LoadGame` always loads a `PlayerCharacter` record (`>= 0x71` on modern v1.2 saves), which overwrites `pCurrentSpell`, `pDesiredTarget`, and `pCurrentPackageSpell` during `LoadGame`; thus for `pPlayer` the bug requires either (a) a pre-`0x71` save (for `pCurrentPackageSpell`), (b) Exit-to-Main-Menu + New Game (if `pPlayer`'s process is reverted rather than recreated), or (c) runtime deletion of a `0xFFxxxxxx` `MagicItem` / `pDesiredTarget` without `LoadGame`. For persistent NPCs whose process was promoted to `MiddleHigh`/`High` in Session A but had no change record in Session B, `Revert` runs without `LoadGame`, leaving all three fields dangling immediately.

---

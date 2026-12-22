## EVIDENCE_PACKET: PKT-w71c3b-07

### (1) Header & Dedup Metadata
- **Packet ID:** `PKT-w71c3b-07`
- **Source Leads:** `L-w7-1c3b-15` (`AdvanceSkill:8314`, `RecloneInventory3D:7011`), `L-w7-1c3b-06` (`CloneInventory3D:9070,9145` uninitialized `pInventoryAnimation` / unchecked `spInventoryPC`)
- **Audit Unit / Slice:** `AU-1C-3-2` / `AU-1C-3b` (`origin/main` @ `81c0ecd`)
- **Primary File / Symbol:** `src/Oblivion/AI/PlayerCharacter.cpp:8306-8315,8354` (`PlayerCharacter::AdvanceSkill`), `:9069-9070,9138-9146` (`PlayerCharacter::CloneInventory3D`), `:7002-7012` (`PlayerCharacter::RecloneInventory3D`)
- **Rule / Invariant Axes / Severity:** `PB-012` | `RAW_PTR_LIFETIME` | **`HIGH`**
- **PR Relation:** `NONE`
- **Dedup Check (`G-154..G-183`, `S-1..S-108`):** Distinct from all `G-*` / `S-*`.

### (2) Defect Claim & Violated Invariant
- Two distinct, deterministically reachable null-pointer dereferences in UI/inventory-3D transitions:
  1. **`AdvanceSkill:8314` (`phudMainMenu->IsLevelUpIconVisible()` when `HUDMainMenu` does not exist):** `AdvanceSkill` initializes `HUDMainMenu* phudMainMenu = 0;`, conditionally populates it only `if (phudMainTile)`, and then unconditionally calls `phudMainMenu->IsLevelUpIconVisible()` (`8314`) whenever a major skill reaches `iSkillAdvanceCount >= iLevelUpSkillCount` (`HUDMainMenu::IsLevelUpIconVisible` at `HUDMainMenu.cpp:493` reads `this->pLevelupIcon`, NOT null-`this`-safe). During a New Game, `PositionPlayer:10804` opens `RaceSexMenu` (`cMenuMode > 1`) **before** `InterfaceManager::Idle:3021-3024` has ever seen `cMenuMode == 1` to call `HUDMainMenu::Create()`, so `Tile::GetMenuByClass(Interface::eHUDMainMenu)` is `nullptr` throughout initial character creation (and at Main Menu, where `p1stPersonAnimation` at `8354` is also `nullptr`). Any major skill advance reaching 10 (via book, script, or `CalculateSkillAdvancementUses` — and exact horizontal sibling `Script::AdvancePCSkill` at `TESScriptFunctions.cpp:9474`) immediately crashes with `0xC0000005`.
  2. **`CloneInventory3D:9070,9145` -> `RecloneInventory3D:7011` (`pSequence->GetOffset()`):**
     - Line `9069-9070`: `spInventoryPC = pobj ? pobj->IsNode() : 0; spInventoryPC->RemoveAllControllers();` dereferences `spInventoryPC` immediately after a null-anticipating ternary.
     - Line `9138-9146`: Allocates `pInventoryAnimation = new Animation;`, then if `TESModel::GetModel(pBase)` has no backslash (`if (!pslash) return 0;`), returns early leaving `spInventoryPC != nullptr`, `g_bForceNonProjectiveShadows == true` leaked permanently, and `pInventoryAnimation` **uninitialized** (`pCurrentSequence[AGS_LOWER_BODY] == nullptr`).
     - In `RecloneInventory3D:7009-7011` (invoked on inventory equip/3D update from `HighProcess.cpp:1884` and `PlayerCharacter.cpp:6957`), `pSequence = pInventoryAnimation->GetCurrentSequence(AGS_LOWER_BODY)` returns `nullptr` (both after `CloneInventory3D:9145` early return AND whenever `Idle.KF` fails to load or no lower-body sequence is active yet), causing `pSequence->GetOffset()` (`7011`) to immediately crash with `0xC0000005`.

### (3) Verbatim Primary & Multi-Hop Code Slices (`var\audit_tree\`)
```cpp
// src/Oblivion/AI/PlayerCharacter.cpp:8306-8316, 8351-8356 (AdvanceSkill)
        HUDMainMenu* phudMainMenu = 0;
        Tile* phudMainTile = (Tile*)Tile::GetMenuByClass(Interface::eHUDMainMenu);
        if (phudMainTile)
            phudMainMenu = dynamic_cast<HUDMainMenu*>(phudMainTile->GetMenu());
        char pstring[500];
        bool bShowIncreased = false;
        if (bMajor && iSkillAdvanceCount >= iLevelUpSkillCount.uValue.i)
        {
            if (phudMainMenu->IsLevelUpIconVisible()) // CRASH when phudMainMenu == nullptr!
        ...
            Animation* pFirstPerson = p1stPersonAnimation;
            pFirstPerson->FreePowerAttacks(); // unchecked if p1stPersonAnimation == nullptr
            pFirstPerson->LoadPowerAttacks(this, 0);

// src/Oblivion/Interface/Menus/HUDMainMenu.cpp:493-498 (IsLevelUpIconVisible — dereferences this)
bool HUDMainMenu::IsLevelUpIconVisible()
{
    if (pLevelupIcon && pLevelupIcon->GetFloat(Tile::eVisible) == 2.0f)
        return true;
    return false;
}

// src/Oblivion/Interface/InterfaceManager.cpp:3021-3025 (HUDMainMenu only created on cMenuMode == 1)
    if (cMenuMode == 1)
    {
        if (!Tile::GetMenuByClass(Interface::eHUDMainMenu))
            HUDMainMenu::Create();

// src/Oblivion/AI/PlayerCharacter.cpp:9069-9070, 9138-9146 (CloneInventory3D)
            spInventoryPC = pobj ? pobj->IsNode() : 0;
            spInventoryPC->RemoveAllControllers();
            ...
            pInventoryAnimation = new Animation;
            TESForm* pBase = GetObjectReference();
            char defaultAnim[0x104];
            sprintf(defaultAnim, "%s", TESModel::GetModel(pBase));
            char* pslash = strrchr(defaultAnim, '\\');
            if (!pslash)
                return 0; // leaves spInventoryPC != 0, pInventoryAnimation uninit, g_bForceNonProjectiveShadows == true!

// src/Oblivion/AI/PlayerCharacter.cpp:7002-7012 (RecloneInventory3D)
void PlayerCharacter::RecloneInventory3D()
{
    InterfaceManager* pim = InterfaceManager::Instance(false, true);
    if (!spInventoryPC || !pCurrentProcess || !pim || !pim->GetPlayer3D() || pim->GetPlayer3D()->GetAppCulled())
        return;
    UInt16 sanimGroup = pInventoryAnimation->GetGroup(AGS_LOWER_BODY);
    UInt32 eaction = pInventoryAnimation->GetGroupAction(AGS_LOWER_BODY);
    NiControllerSequence* pSequence = (NiControllerSequence*)pInventoryAnimation->GetCurrentSequence(AGS_LOWER_BODY);
    float ftime = pInventoryAnimation->GetTime();
    ftime += pSequence->GetOffset(); // CRASH if pSequence == nullptr!
```

### (4) Defense-Counsel Counter-Evidence Check (`FP-001..FP-013`)
- **Explicitly REFUTED sub-claim from `L-w7-1c3b-15` (`DisplayDebugText:10474` `pAdvance->ItemsInList()`):** Checked `src/BSShared/NiTSimpleList.inl:74-83`:
  ```cpp
  template <class T> inline UInt32 NiTSimpleList<T>::ItemsInList() const
  {
      UInt32 uiCount = 0;
      for (const NiTSimpleList<T>* pNode = this; pNode; pNode = pNode->m_pkNext)
      { if (pNode->m_item) uiCount++; }
      return uiCount;
  }
  ```
  Like `FP-011`, MSVC x64 retains `pNode != nullptr` for `this == nullptr`, returning `0` cleanly without dereferencing `this` (and `PlayerCharacter::PlayerCharacter():4490` calls `ResetAttributeSkillCount()`, which always keeps `pAttributeSkillCounts` non-null in normal play). Excluded from this packet.
- **Surviving claims (`AdvanceSkill:8314` & `CloneInventory3D:9145`/`RecloneInventory3D:7011`):** Both dereference `nullptr` unconditionally via non-null-safe member reads (`this->pLevelupIcon`, `pSequence->GetOffset()`). `HUDMainMenu` is proven absent during New Game `RaceSexMenu` (before `InterfaceManager::Idle` sees `cMenuMode == 1`). None of `FP-001..FP-013` apply.

### (5) Minimal Stage-4 Runtime Repro Sketch
- **Zero-mod repro (`AdvanceSkill:8314` / sibling `TESScriptFunctions.cpp:9474`):** Launch `Oblivion64.exe`, click **New Game** so initial `RaceSexMenu` opens (before `HUDMainMenu` is ever created). Open console (`~`) and advance a major skill of the default chargen class (`Acrobat` / `CharacterGen` class) by 10 (e.g., `advskill blade 10` for sibling `TESScriptFunctions.cpp:9474`, or `player.additem <SkillBookID> 1` / read 10 major skill books / `player.useSkill` loop triggering `PlayerCharacter::AdvanceSkill`).
- **Oracle:** Immediate `0xC0000005` null dereference in `HUDMainMenu::IsLevelUpIconVisible()` called with `this == nullptr` from `PlayerCharacter::AdvanceSkill` (`PlayerCharacter.cpp:8314`).

---

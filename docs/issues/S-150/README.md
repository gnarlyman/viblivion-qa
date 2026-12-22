# S-ISSUE: Null `phudMainMenu` dereference in `PlayerCharacter::AdvanceSkill` (`:8314,:8354` & `TESScriptFunctions.cpp:9474`) and null `spInventoryPC`/`pSequence` dereference in `CloneInventory3D`/`RecloneInventory3D`

- **Classification:** Game Issue — Engine / `PlayerCharacter` Null-Pointer Dereference (`PB-012` / `RAW_PTR_LIFETIME`)
- **Severity:** HIGH | **PR Relation:** NONE

## Root Cause
1. `PlayerCharacter.cpp:8306-8314` (and `:8354`, plus sibling `TESScriptFunctions.cpp:9474`) resolves `HUDMainMenu* phudMainMenu = 0` via nullable `Tile::GetMenuByClass(Interface::eHUDMainMenu)`, then calls `phudMainMenu->IsLevelUpIconVisible()` (`HUDMainMenu.cpp:493`, reads `this->pLevelupIcon`) without checking `if (phudMainMenu)`.
2. `CloneInventory3D:9069-9070` guards `pobj ? pobj->IsNode() : 0` then immediately calls `spInventoryPC->RemoveAllControllers()`; `:9138-9146` returns early after `pInventoryAnimation = new Animation` without initializing or nulling it; `RecloneInventory3D:7009-7011` calls `pSequence->GetOffset()` without guarding null `GetCurrentSequence(AGS_LOWER_BODY)`.

## Standalone Repro (`Oblivion64.exe`, zero `.esp`)
1. Launch `Oblivion64.exe` -> New Game and wait for `RaceSexMenu` (before `HUDMainMenu` is created).
2. Open console (`~`) and advance a default Warrior major skill (`Blade`) 10 times (`player.incpcs blade` x10 / major-skill books for `AdvanceSkill:8314`, or `player.advskill blade 10` for sibling `TESScriptFunctions.cpp:9474`).
3. Observe `0xC0000005` in `HUDMainMenu::IsLevelUpIconVisible` (`this == nullptr`).

- **Audit Unit / Packet:** `AU-1C-3-1` / `PKT-w71c3b-07` (`origin/main` @ `81c0ecd`, Wave 7 `Helium -> Neon -> Carbon`, Playbook `v1.5`)

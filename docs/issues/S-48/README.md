# S-48: WinMain Omits Native OBSE Exit-to-Main-Menu and Game-Exit Lifecycle Hooks

- **Domain:** Game Issue -> OBSE Runtime Integration (`PB-011`)
- **Severity:** MEDIUM
- **Location:** `src/Oblivion/Misc/Main.cpp:5223-5229, 5251-5299`, `src/OBSE/Hooks.h`, `src/OBSE/obse.cpp`

## Root Cause
`EventManager.cpp:289-295, 898-900` and `PluginAPI.h:94-100` define OBSE's `"exitgame"` (`kMessage_ExitGame`), `"mainmenu"` (`kMessage_ExitToMainMenu`), and `"qqq"` (`kMessage_ExitGame_Console`) lifecycle events, but `WinMain` (`Main.cpp`) and `Script::QuitGame` (`TESScriptFunctions.cpp:5611`) never dispatch them when `VIBLIVION_OBSE` replaced OBSE's x86 hooks with direct C++ calls. In addition, `WinMain`'s `bResetGame` block does not call `InventoryReference::Clean()` before `PerformDeferredDeletions()` frees temporary dynamic `TESObjectREFR` containers.

## Proposed Fix
Add `OBSEHooks::ExitToMainMenu()`, `OBSEHooks::ExitGame()`, and `OBSEHooks::ExitGameConsole()` in `src/OBSE/Hooks.h` / `obse.cpp` (dispatching `PluginManager::Dispatch_Message` + `EventManager::HandleOBSEMessage` and cleaning `InventoryReference` / `g_gameLoaded` on `bResetGame`), and invoke them from `WinMain` and `Script::QuitGame`.

- **Audit Unit / Packet:** `AU-0-3-2` / `PKT-au032-02` (`origin/main` @ `81c0ecd`, Tier-0 direct `Gemini Carbon (High)`, Playbook `v1.3`)
- **PR Relation:** `NONE`

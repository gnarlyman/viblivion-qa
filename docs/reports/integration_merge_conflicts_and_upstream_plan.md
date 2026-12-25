# Integration Branch Merge Conflicts & Upstream Landing Plan (`gnarlyman/viblivion`)

> **Companion Documents:**
> - [`docs/OBSE_NATIVE_EXTENSIONS_PLAN.md`](../OBSE_NATIVE_EXTENSIONS_PLAN.md) — Native OBSE Extensions & Two-Room Clean-Room Roadmap (Waves 1–4)
> - [`docs/reports/obse_audit_and_fixes_2026-12-24.md`](obse_audit_and_fixes_2026-12-24.md) — Core xOBSE v22.15 Audit & Fixes (`#68`–`#71`)
> - [`docs/specs/obse_blockhead_spec.md`](../specs/obse_blockhead_spec.md) — Wave 2 Clean-Room Blockhead v11.1 Specification
> - [`docs/specs/obse_menuque_spec.md`](../specs/obse_menuque_spec.md) — Wave 3 Clean-Room MenuQue v16b Specification
> - [`docs/specs/obse_conscribe_spec.md`](../specs/obse_conscribe_spec.md) — Wave 4A Clean-Room ConScribe v10.0 Specification
> - [`docs/specs/obse_elys_uncapper_spec.md`](../specs/obse_elys_uncapper_spec.md) — Wave 4B Clean-Room Oblivion -Elys- Uncapper v0.96 Specification

---

## 1. Purpose & Branch Architecture

While upstream reviews on `new-coke/viblivion` are paused over the holidays, all active work lives strictly on **`gnarlyman/viblivion`** across two tiers:

1. **Review-Sized Feature/Fix Branches (`gnarlyman/viblivion` PRs targeting `fork/main`):**
   - Each PR is branched directly from `fork/main` (`80ce0bc`, synced 1:1 with `new-coke/viblivion:main`) so every fix or clean-room extension wave remains isolated, minimal, and ready to open upstream individually in January.
2. **Combined Playtest & QA Integration Branch (`gnarlyman/viblivion:integration/obse-native-mods`):**
   - Merges all open mergeable PRs authored by `gnarlyman` on both `new-coke/viblivion` (15 PRs) and `gnarlyman/viblivion` (19 core/engine PRs), upstream save-safety PR `#144`, and the clean-room Native OBSE Extension Waves (Wave 1 `#72`, Wave 2 `#73`, Wave 3 `#74`, Wave 4A `#76`, and Wave 4B `#77`).

---

## 2. Full PR Inventory on `integration/obse-native-mods`

### Included PRs

| Group | PRs Included | Notes |
| :--- | :--- | :--- |
| **Open Mergeable Upstream PRs (`new-coke/viblivion` by `gnarlyman`, 15)** | `#152`, `#161`, `#162`, `#163`, `#164`, `#165`, `#166`, `#167`, `#168`, `#169`, `#170`, `#171`, `#172`, `#173`, `#174` | Audio, Actor/AI UAF scrubs, OBSE runtime/VarCache fixes, GuardHeap, RefMap/ModelMap. |
| **Selected Upstream Save-Safety PR (1)** | `new-coke/viblivion#144` (`bugfix/oblivion_save_corruption`) | Atomic `.ess.pending` + `.obse.pending` staged save writes (`H-513` note: omits null `HeadTrackTarget` extra-data type `79`, causing expected benign `extra_data_mismatch` against Retail `.ess`). |
| **Open Mergeable Fork Engine/Lifecycle PRs (`gnarlyman/viblivion`, 15)** | `#10`, `#39`, `#40`, `#53`, `#54`, `#56`, `#57`, `#58`, `#59`, `#61`, `#63`, `#64`, `#65`, `#66`, `#67` | Shadow PCF, VolumetricFireCS, shutdown/IO/ModelLoader/NiSemaphore fixes, reference teardown scrubs, OBSE IR/loop unwind. |
| **Core xOBSE Hardening & `PluginAPI` PRs (`gnarlyman/viblivion`, 4)** | `#68`, `#69`, `#70`, `#71` | `StringVar`/co-save bounds, `CExpression`/UDF/TLS fixes, `EventManager` FormID filters & SDL input, complete `PluginAPI` + 2-pass `PluginManager::Init()`. |
| **Clean-Room Native OBSE Extension Waves (`gnarlyman/viblivion`, 5)** | `#72` (Wave 1: SkyBSA + USV + `FileExists`), `#73` (Wave 2: Blockhead v11.1), `#74` (Wave 3: MenuQue v16b), `#76` (Wave 4A: ConScribe v10.0), `#77` (Wave 4B: Elys Uncapper v0.96) | Built-in `OBSEExtension` modules (`0x27F0` Blockhead, `0x25D0`+ MenuQue, `0x25A0` ConScribe, zero-opcode Elys Uncapper) with zero external DLL dependencies. |

### Intentionally Excluded Upstream PRs

| Upstream PR | Author & State | Reason Excluded |
| :--- | :--- | :--- |
| `new-coke/viblivion#115` | `gnarlyman` (Draft, `CONFLICTING`) | Experimental fixed-60Hz physics/interpolation branch with existing `main` conflicts. |
| `new-coke/viblivion#105`, `#147`, `#148` | Other contributors (`CONFLICTING`) | Conflicting with `main` and outside requested scope. |
| `new-coke/viblivion#71`, `#146`, `#160` | Other contributors (`MERGEABLE`) | Not authored by `gnarlyman` and not requested in the integration set. |

---

## 3. Merge Conflicts Found & Resolved

Every non-trivial three-way merge conflict encountered while assembling and extending `integration/obse-native-mods` falls into **5 well-defined hotspot clusters**. No architectural incompatibilities exist between any of the PRs; all conflicts are **additive adjacency collisions** where multiple independent PRs insert `#ifdef VIBLIVION` / `#ifdef VIBLIVION_OBSE` hooks at the exact same teardown, header, or project-file insertion point.

### Hotspot A — Reference Destruction & Disable Teardown (`TESObjectREFR.cpp`, `ProcessLists.cpp`, `MobileObject.cpp`)

Eight AI/pointer-lifetime PRs add dangling-pointer scrubs to `TESObjectREFR::~TESObjectREFR()`, `TESObjectREFR::Disable()`, `ProcessLists::ReferDestructorNullOut()`, and `MobileObject::LoadGame()` / `FinishInitLoadGame()`:

| Integration Merge Commit | Colliding PRs | Files Affected | Conflict & Resolution |
| :--- | :--- | :--- | :--- |
| `6c66c1a0` | `up#167` vs `up#170` | `src/Oblivion/AI/MobileObject.cpp`, `src/TESShared/TESObjectREFR.cpp` | Both insert `#ifdef VIBLIVION` cleanup around `delete pCurrentProcess`: `up#167` calls `ClearSharedCreatedPackageExtra()` *before* deleting the AI process, while `up#170` clears `m_Extra.SetHeadTrackTargetExtra(0)` *after* `pCurrentProcess = 0`. **Resolution:** Kept both in exact lifecycle order (`ClearSharedCreatedPackageExtra()` -> `delete pCurrentProcess` -> `SetHeadTrackTargetExtra(0)`). |
| `883103f4` | `up#170` / `up#172` vs `fork#56` | `src/Oblivion/AI/ProcessLists.cpp`, `src/TESShared/TESObjectREFR.cpp` | `fork#56` widens `if (GetTargeted())` to `if (GetTargeted() \|\| IsFurniture())`, adds `ExtraPackage::ClearPackageTarget` + `ExtraFollower::ClearFollower` in `~TESObjectREFR`, and scrubs `RefListChairBed`, `pGreetActor`, `plastDetected`, `pTeleportFadeRef`, `TempDetectList`, `pArraylastFourObjects`, and `CommandingActor` in `ReferDestructorNullOut`, adjacent to `up#170` (`ExtraHeadingTarget`) and `up#172` (`ExtraAction::ClearActionRef`). **Resolution:** Combined all scrubs inside a single `#ifdef VIBLIVION` block per function. |
| `fdddeeff` | `fork#56` / `up#172` vs `fork#57` | `src/TESShared/TESObjectREFR.cpp` | `fork#57` adds `ArrowProjectile::DeleteAttachedArrows(this, 1)` after `FinishMagicHitEffect(this)` in `~TESObjectREFR`, adjacent to `fork#56` + `up#172`. **Resolution:** Preserved both blocks sequentially. |
| `8ba2457f` | `up#170` / `up#172` / `fork#56` vs `up#171` | `src/Oblivion/AI/ProcessLists.cpp`, `src/TESShared/TESObjectREFR.cpp` | `up#171` adds `ExtraTravelHorse` scrubs in `ReferDestructorNullOut` (per-actor loop and `pPlayer`) and `ExtraTravelHorse::ClearTravelHorse(this)` in `~TESObjectREFR`, at the same lines as `up#170` (`ExtraHeadingTarget`) and `up#172` (`ExtraAction`). **Resolution:** Combined `ExtraHeadingTarget` + `ExtraTravelHorse` in `ProcessLists.cpp` and `ExtraAction` + `ExtraTravelHorse` in `TESObjectREFR.cpp`. |
| `f11ec5c5` | `fork#57` / `up#170` vs `fork#58` | `src/TESShared/TESObjectREFR.cpp` | `fork#58` adds `if (pPlayer) pPlayer->ClearReferencePointers(this);` in both `~TESObjectREFR` (next to `DeleteAttachedArrows`) and `TESObjectREFR::Disable` (next to `SetHeadTrackTargetExtra(0)`). **Resolution:** Preserved both scrubs in `~TESObjectREFR` and `Disable`. |
| `8720c626` | `fork#58` vs `fork#59` | `src/TESShared/TESObjectREFR.cpp` | `fork#59` adds `pDataHandler->ClearBarterReference(this);` in `~TESObjectREFR` immediately after `FinishMagicHitEffect(this)`. **Resolution:** Appended `pDataHandler->ClearBarterReference(this)` directly under `pPlayer->ClearReferencePointers(this)`. |

> **Wave 2 Interaction (`fork#73`):** Wave 2 (`Ext_Blockhead`) also adds a 3-line `OBSEHooks::BlockheadOnRefDeleted(this)` call in `TESObjectREFR::~TESObjectREFR`, placed cleanly at the top of the destructor outside the `!pDataHandler->GetClearingData()` hotspot so it did not collide with Hotspot A.

---

### Hotspot B — Save Filename Generation & OBSE Save Lifecycle (`TESSaveLoadGame.cpp`, `src/OBSE/Hooks.h`)

| Integration Merge Commit | Colliding PRs | Files Affected | Conflict & Resolution |
| :--- | :--- | :--- | :--- |
| `95f0a741` | `fork/main` (POSIX/Switch UTF-8 scrub) & `fork#65` vs `up#144` | `src/TESShared/TESSaveLoadGame.cpp`, `src/OBSE/Hooks.h` | 1. In `TESSaveLoadGame::GenerateSaveGameFilename`, `main` added an `#if defined(VIBLIVION) && (defined(__SWITCH__) \|\| defined(__APPLE__))` loop scrubbing bytes `>= 0x80` in `acName` right above `sprintf(acPath, ...)`, while `up#144` replaced `sprintf(acPath, ...)` with bounds-checked `snprintf` + length guard. **Resolution:** Preserved the Switch/macOS UTF-8 `acName` scrub first, followed immediately by `up#144`'s `snprintf` bounds guard.<br>2. In `src/OBSE/Hooks.h`, `up#144` wrapped `RenameGame` in `#ifndef VIBLIVION` right next to `fork#65`'s `ExitToMainMenu()` / `ExitGame()` / `ExitGameConsole()` declarations. **Resolution:** Kept `#ifndef VIBLIVION` around `RenameGame` and retained `fork#65`'s exit hooks directly below `NewGame()`. |

---

### Hotspot C — OBSE Core Includes (`src/OBSE/obse.cpp`)

| Integration Merge Commit | Colliding PRs | Files Affected | Conflict & Resolution |
| :--- | :--- | :--- | :--- |
| `13c63235` | `fork#65` vs `fork#66` | `src/OBSE/obse.cpp` | `fork#65` added `#include "OBSE/GameMenus.h"` at the top of `obse.cpp`, while `fork#66` added `#include "OBSE/Loops.h"` and `#include "OBSE/Hooks_Script.h"` at the exact same include line. **Resolution:** Retained all three `#include` directives. |

---

### Hotspot D — Native OBSE Extension Shared Registry & Project Files (`Hooks.h`, `Oblivion.vcproj`, `Ext_Builtin.cpp`, `Commands_Inventory.cpp`, `Main.cpp`)

Because each clean-room extension wave (`fork#72` Wave 1, `fork#73` Wave 2, and Wave 3 MenuQue) is branched independently off `fork/main` (`80ce0bc`) so it can be reviewed standalone, merging Waves 1 + 2 + 3 together onto `integration/obse-native-mods` touches five shared registration/build files:

1. **`src/Oblivion.vcproj` (and `toolchain/build_x64.py` file discovery):**
   - Wave 1 adds `src/OBSE/Ext_Builtin.cpp`.
   - Wave 2 adds `src/OBSE/Ext_Blockhead.{h,cpp}` (branched from `fork/main` without `Ext_Builtin.cpp`).
   - Wave 3 adds `src/OBSE/Ext_MenuQue.{h,cpp}` (branched from `fork/main` without `Ext_Builtin.cpp` / `Ext_Blockhead.{h,cpp}`).
   - **Resolution Pattern:** Keep all extension `<File RelativePath=".\OBSE\Ext_*.{h,cpp}">` entries sorted alphabetically under the `OBSE` filter in `Oblivion.vcproj`.
2. **`src/OBSE/Hooks.h` & `src/Oblivion/Misc/Main.cpp`:**
   - `fork#65`, `fork#66`, `up#144`, Wave 2 (`Blockhead*` hooks), and Wave 3 (`MenuQue*` hooks) each append declarations at the bottom of `namespace OBSEHooks` in `src/OBSE/Hooks.h` and per-frame/reset hooks in `Main.cpp` / `obse.cpp`.
   - **Resolution Pattern:** Keep each extension's hook declarations grouped under its own comment banner (`// Native Blockhead v11.1 engine hooks`, `// Native MenuQue v16b engine hooks`) at the end of `namespace OBSEHooks`.
3. **`src/OBSE/Commands_Inventory.cpp` (`Cmd_FileExists_Execute` Built-In DLL Bridge):**
   - Wave 1 (`fork#72`) introduced `IsBuiltinExtensionDllPath` so `FileExists "Data\OBSE\Plugins\<PluginName>.dll"` returns `1` for registered built-in extensions (`SkyBSA`, `OBSE_Elys_USV`, `Blockhead`).
   - Wave 3 extends virtual DLL path recognition for MenuQue's multi-DLL layout (`OBSE_Kyoma_MenuQue.dll`, `MenuQue.dll`, and `MenuQue\Submodule.Game.dll`).
   - **Resolution Pattern:** Superset `IsBuiltinExtensionDllPath` on `integration/obse-native-mods` (and rebase Wave 3 cleanly onto Wave 1 when upstreaming).
4. **Prerequisite Dependency Between Wave 2 / Wave 3 and Core OBSE PR `#71`:**
   - Waves 2 and 3 are branched from `fork/main` (`80ce0bc`) so their diffs remain pure Wave 2 / Wave 3 code, and include guarded compatibility fallbacks where needed, while relying at runtime on `#71`'s 2-pass `PluginManager::Init()` and completed `QueryInterface` (`kInterface_CommandTable`, `kInterface_EventManager`, `kInterface_Input`) once merged onto `integration/obse-native-mods` (or rebased after `#71` lands upstream).

*(See Section 3.5 below for the exact Wave 3 merge commits `bf8805cb` -> `83c5166c` and per-file conflict resolution details.)*

### 3.5 Exact Wave 3 Merge Audit (`feat/obse-wave3-menuque` `53ac75a4` -> `integration/obse-native-mods` `83c5166c`)

Because Wave 3 placed its engine hook declarations in its own self-contained header (`src/OBSE/Ext_MenuQue.h`) rather than appending to `src/OBSE/Hooks.h`, and inserted `Ext_MenuQue.{cpp,h}` next to `Commands_Inventory.h` in `src/Oblivion.vcproj` (disjoint from `Ext_Builtin.cpp` and `Ext_Blockhead.{cpp,h}`), **42 of 43 files merged cleanly with zero conflicts** in initial merge `bf8805cb` (and all subsequent Wave 3 parity follow-up merges `12b91740`, `d4b87f87`, and `83c5166c` merged cleanly with zero conflicts), leaving only one expected 3-way conflict and one semantic deduplication in an auto-merged file:

| Integration Merge Commit | Colliding PRs | Files Affected | Conflict & Resolution |
| :--- | :--- | :--- | :--- |
| `bf8805cb` | `fork#72` (Wave 1) vs Wave 3 (`feat/obse-wave3-menuque` `26416db9`) | `src/OBSE/Commands_Inventory.cpp` | **3-Way Content Conflict (`UU`):** Both Wave 1 (`fork#72`, branched from `fork/main`) and Wave 3 (`feat/obse-wave3-menuque`, also branched from `fork/main` `4b5297a4`) added `IsBuiltinExtensionDllPath` above `Cmd_FileExists_Execute`. Wave 1's version stripped leading `.\` and leading `/` or `\` for top-level `<PluginName>.dll` lookups in `g_pluginManager`; Wave 3's version additionally recognized MenuQue's multi-DLL aliases (`obse_kyoma_menuque.dll`, `menuque.dll`, and 1-level submodule `menuque\submodule.game.dll`) whenever `"OBSE_Kyoma_MenuQue"` is registered. **Resolution:** Combined Wave 1's leading-slash normalization with Wave 3's top-level `g_pluginManager.GetInfoByName` check and MenuQue multi-DLL alias match.<br>**Upstream Rebase Note:** When Wave 3 is rebased onto `main` after Wave 1 (`#72`) merges upstream, Wave 3 becomes a 3-line addition at the end of Wave 1's `IsBuiltinExtensionDllPath`. |
| `bf8805cb` | `fork#71` (`PluginAPI`) vs Wave 3 (`feat/obse-wave3-menuque` `26416db9`) | `src/OBSE/CommandTable.h`, `src/OBSE/CommandTable.cpp` | **Clean Git Auto-Merge -> Manual Semantic Deduplication:** Because Wave 3 was branched off `fork/main` (prior to `fork#71`), it added `m_pluginBases` + `CommandTable::GetPluginBase` to check the parent plugin of `DumpActorValueF`, while `fork#71` had already added `m_parentPlugins` + `CommandTable::GetParentPlugin`. Git auto-merged both maps into `CommandTable::Add`. **Resolution:** Removed the duplicate `m_pluginBases` map in `bf8805cb` and pointed `CommandTable::GetPluginBase` directly at `fork#71`'s `m_parentPlugins`.<br>**Upstream Rebase Note:** Once `fork#71` lands upstream in Stage 3, Wave 3 can drop its `CommandTable.{h,cpp}` hunks completely and call `g_scriptCommands.GetParentPlugin(...)` directly. |

### 3.6 Exact Wave 4A & Wave 4B Merge Audit (`feat/obse-wave4a-conscribe` `7c8bce92` & `feat/obse-wave4b-uncapper` `4f46a2d8` -> `integration/obse-native-mods` `e84740fb`)

To avoid `Oblivion.vcproj` adjacency conflicts across all five waves, Wave 4A placed `Ext_ConScribe.{cpp,h}` directly after `Commands_Console.h` and Wave 4B placed `Ext_Uncapper.{cpp,h}` directly after `Commands_ActorValue.h`. Both `Oblivion.vcproj` hunks and `Hooks.h` hunks merged with **zero conflicts**, leaving only the expected `Commands_Inventory.cpp` and `obse.cpp` adjacency resolutions:

| Integration Merge Commit | Colliding PRs | Files Affected | Conflict & Resolution |
| :--- | :--- | :--- | :--- |
| `4c3bd4ec` & `e84740fb` | `fork#72` / `fork#74` vs Wave 4A (`fork#76`, `feat/obse-wave4a-conscribe` `7c8bce92`) | `src/OBSE/Commands_Inventory.cpp` | **3-Way Content Conflict (`UU`):** Wave 4A (branched from `fork/main` `4b5297a4`) added `IsBuiltinExtensionDllPath` and `LiveFileExists` (bypassing `FileFinder.cpp`'s startup-only loose-file snapshot for runtime-written logs/INIs, plus `#include <io.h>` adjacent to Wave 3's `<cctype>` / `<string_view>`). **Resolution:** Retained `<cctype>`, `<io.h>`, and `<string_view>`, kept the superset `IsBuiltinExtensionDllPath` (covering `g_pluginManager.GetInfoByName` + MenuQue's 3 DLL aliases), and wired `Cmd_FileExists_Execute` to `IsBuiltinExtensionDllPath(filePath) \|\| LiveFileExists(filePath)`. |
| `296478b8` | `fork#72` / `fork#74` / `fork#76` vs Wave 4B (`fork#77`, `feat/obse-wave4b-uncapper` `4f46a2d8`) | `src/OBSE/Commands_Inventory.cpp`, `src/OBSE/obse.cpp` | **3-Way Content Conflict (`UU`):** Wave 4B (branched from `fork/main` `4b5297a4`) also carried standalone `IsBuiltinExtensionDllPath` in `Commands_Inventory.cpp` and added `#include "OBSE/Ext_Uncapper.h"` + `OBSEHooks::IsUncapperActive()` in `obse.cpp` adjacent to Wave 4A's `#include "OBSE/Ext_ConScribe.h"` and `fork#66`'s `ScriptRunGuard`. **Resolution:** Kept the superset `Commands_Inventory.cpp` implementation and retained both `#include`s and hook wrappers in `obse.cpp`.<br>**Upstream Rebase Note:** Once Wave 1 (`#72`) lands upstream in Stage 4, Wave 4B drops its `Commands_Inventory.cpp` hunk completely (`g_pluginManager.GetInfoByName("OBSE_Elys_Uncapper")` is handled automatically by Wave 1), and Wave 4A reduces to adding `LiveFileExists` in `Commands_Inventory.cpp`. |

---

## 4. Upstream Landing Plan (`new-coke/viblivion` — January Order)

To minimize rebasing churn when upstream reviews resume, propose and merge PRs in **4 dependency stages**:

### Stage 1 — Zero-Conflict Standalone Engine & OBSE Fixes (Parallel / Any Order)
- **Already Open Upstream (`new-coke/viblivion`):** `#152`, `#161`, `#162`, `#163`, `#164`, `#165`, `#166`, `#168`, `#169`, `#173`, `#174`.
- **Promote from `gnarlyman/viblivion` (0 conflicts with Stage 1):** `#10`, `#39`, `#40`, `#53`, `#54`, `#61`, `#63`, `#64`, `#67`.

### Stage 2 — Reference Teardown Scrub Sequence (Rebase Sequentially on `TESObjectREFR.cpp`)
Land in this order so each subsequent rebase is a 3-line fast-forward in `TESObjectREFR::~TESObjectREFR` / `ProcessLists::ReferDestructorNullOut`:
1. `up#167` (`ClearSharedCreatedPackageExtra`)
2. `up#170` (`EXTRA_HEAD_TRACK_TARGET` scrub)
3. `up#172` (`ExtraAction` scrub)
4. `up#171` (`ExtraTravelHorse` scrub)
5. `fork#56` (`ExtraPackage` / `ExtraFollower` / `HighProcess` / `Furniture` scrubs)
6. `fork#57` (`DialoguePackage::Speak` self-delete + `ArrowProjectile` scrub)
7. `fork#58` (`PlayerCharacter::ClearReferencePointers` scrub)
8. `fork#59` (`InventoryChanges::CleanUpBadData` + `ClearBarterReference` scrub)

### Stage 3 — Core xOBSE v22.15 Hardening & Save Lifecycle (`src/OBSE/*`)
All 4 core audit PRs (`#68`–`#71`) were authored with **disjoint file ownership** (`git merge-tree --write-tree` exit `0` across `#68`, `#69`, `#70`, `#71`, `#65`, `#66`, and `up#144` except for the single 2-line `#include` adjacency in `obse.cpp` between `#65` and `#66` and 4-line `Hooks.h` adjacency between `#65` and `up#144`):
1. `fork#65` (`InventoryReference` lifecycle + `ExitToMainMenu` hooks) & `fork#66` (`ScriptRunGuard` loop/override RAII unwind)
2. `up#144` (staged `.ess.pending` + `.obse.pending` atomic save writes, keeping the Switch/macOS UTF-8 `acName` scrub from Hotspot B)
3. `fork#68` (`StringVar` leaks/bounds & `.obse` co-save safety)
4. `fork#69` (`CExpression` `0x4000` token buffers, `$var` string-arg bounds, 64-bit UDF `RefVar`s, `ModLocalData`, TLS)
5. `fork#70` (`EventManager` 32-bit `FormID` filters, SDL `MenuTapKey` & Gamepad controls, virtual UI `GetCursorPos`)
6. `fork#71` (Complete `PluginAPI` interfaces, 2-pass `PluginManager::Init()`, nested compiler depth, LF batch/preprocessor)

### Stage 4 — Clean-Room Native OBSE Extensions (Sequential After `#71`)
Once `fork#71` is merged upstream, rebase and propose Waves 1–4 in order so `Oblivion.vcproj`, `Hooks.h`, `obse.cpp`, and `Commands_Inventory.cpp` advance cleanly without conflicts:
1. **Wave 1 (`fork#72`):** Native `SkyBSA` (`v1.1.0`), `OBSE_Elys_USV` (`v0.93`), and `Cmd_FileExists_Execute` built-in extension `.dll` bridge.
2. **Wave 2 (`fork#73`):** Clean-room native `Blockhead` (`v11.1`, `0x27F0`–`0x27FD`), unlocking **OCOv2** with `99.7%` SSIM visual parity against Retail + 32-bit `Blockhead.dll`.
3. **Wave 3 (`fork#74`, `feat/obse-wave3-menuque` at `53ac75a4`):** Clean-room native `MenuQue` (`v16b`, `"OBSE_Kyoma_MenuQue"` v16, `0x25D0`–`0x25EE`, `0x26B0`–`0x26CF`, `0x27B0`–`0x27CA`), verified against Retail + 32-bit `MenuQue.dll` v16b across **HUD Status Bars 5.3.2**, **LINK 2.0.2 + Enhanced Hotkeys 2.3.1**, and **Dynamic Map 2.1.1 + TileImage `<rotation>`**.
4. **Wave 4A (`fork#76`, `feat/obse-wave4a-conscribe` at `7c8bce92`, merged onto `integration/obse-native-mods` at `e84740fb`, Build `#368`):** Clean-room native `ConScribe` (`v10.0`, `"ConScribe"` `0x0A0181FD` / `167870973`, `0x25A0`–`0x25A6`) + live-disk `Cmd_FileExists_Execute` probing for runtime-created files; verified against Retail + 32-bit `ConScribe.dll` v10.0 in `s_conscribe_link_persistence` (`V#14082` vs `R#14078`, `visual_pct = 98.08%`, `worst_pct = 97.93%`, `0/2` HUD gate fails) and standalone `@repro` (`V#14086`, `15/15 PASS`).
5. **Wave 4B (`fork#77`, `feat/obse-wave4b-uncapper` at `4f46a2d8`, merged onto `integration/obse-native-mods` at `e84740fb`, Build `#368`):** Clean-room native `Oblivion -Elys- Uncapper` (`v0.96`, `"OBSE_Elys_Uncapper"` v94 / `0x5E`, all 28 cap/formula adjustments across `LevelUpMenu`, `PlayerCharacter`, `CombatFormulas`, and `MagicFormulas`); verified against Retail + 32-bit `OBSE_Elys_Uncapper.dll` v0.96 in `s_uncapper_attributes_and_skills` (`V#14083` vs `R#14075`, `visual_pct = 99.36%`, `hud_pct = 99.99%`, `0/5` HUD gate fails), standalone `@repro` (`V#14095`, `13/13 PASS`), full regressions (`s_menuque_hud_status_bars` `V#14094` `99.13%` HUD, `s_menus_tour` `V#14090` `98.82%` visual, `s_ocov2_cities_and_racemenu` `V#14089` `87.09%` visual, `s_obse_core_runtime` `V#14091` `0` errors), and unlocked Tier-0 performance (`V#14092`, `1,601.4` avg FPS, `2,499.4` median FPS, `p99 = 1.36 ms`).

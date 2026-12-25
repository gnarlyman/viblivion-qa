# Native xOBSE Audit, Core Fixes & Mod Architecture Report (`viblivion`)

> **Companion Native Extensions Roadmap:** [`docs/OBSE_NATIVE_EXTENSIONS_PLAN.md`](../OBSE_NATIVE_EXTENSIONS_PLAN.md)
>
> **Audit Resolution Update (`gnarlyman/viblivion` PRs `#68`–`#71`):** All newly audited core OBSE findings (`C-1` through `C-13`), an additional `CExpression` `0x40`/`0x200` OBSE token stack-buffer overflow uncovered during in-game verification (`C-14`), and the `PluginAPI` / `PluginManager` extension prerequisites have been fixed, verified in-game via standalone x64 `@repro` suites (`61/61` total assertions passed), and opened against `gnarlyman/viblivion` (`main` at `80ce0bc`, which already includes merged Fork PRs `#46`, `#48`, `#49`). Zero merge conflicts (`git merge-tree --write-tree` exit `0`) against `origin/main` and open companion PRs (`#65`, `#66`, and upstream `#144`, `#162`, `#163`, `#171`).

---

## Resolution & PR Tracker (`gnarlyman/viblivion`)

| PR | Branch & Commit | Scope Fixed | Verification (`build_x64.py --link` / `lint.py` / x64 `@repro`) |
| :--- | :--- | :--- | :--- |
| **[gnarlyman/viblivion#68](https://github.com/gnarlyman/viblivion/pull/68)** | `fix/obse-stringvar-cosave-safety` (`35a7f0f`) | **C-1, C-2, C-3, C-5, C-7 (part), C-11 (part):** `StringVar` heap leaks, `modified` reset & `STVR` trailing-NUL parity; `UInt32` slice wraparound & `sv_ToNumeric` OOB guard; `(unsigned char)` CRT `ctype` guards; dynamic `.obse` loader buffers (>16 KB); `s_pluginCallbacks` / `s_preloadModRefIDs[0x100]` / `ReadGlobals` bounds; `s_preloaded` failed-load protection & `s_hadGameSession` cross-save reset. | Build `0` errors; Lint `0` problems (6 files); In-game `@repro`: **PASS (`16/16`)** |
| **[gnarlyman/viblivion#69](https://github.com/gnarlyman/viblivion/pull/69)** | `fix/obse-eval-udf-string-args` (`f79f4c0`) | **C-6, C-7 (part), C-10, C-12 (part), C-14:** `CExpression` `0x40`/`0x200` -> `0x4000` OBSE `'X'` token buffers; unified `$var`, `$Quest.var`, `"%e"` & `0x100`-capped string args across `ResolveStringArg`, `v_ExtractArgsEx`, `ConvertDefaultArg`; `ExpressionEvaluator::Error` null/`va_end` + `memcpy` bytecode reads; 64-bit UDF `RefVar` zeroing & subnormal-safe `ScriptToken::GetBool()`; `ModLocalDataManager` leaks; case-insensitive `ModTable::AliasMap`; worker-thread `thread_local` RAII cleanup. | Build `0` errors; Lint `0` problems (12 files); In-game `@repro`: **PASS (`14/14`)** |
| **[gnarlyman/viblivion#70](https://github.com/gnarlyman/viblivion/pull/70)** | `fix/obse-events-input-session-state` (`082e44d`) | **C-4, C-7 (part), C-12 (part), C-13:** `EventCallback` 32-bit `FormID` storage + dynamic `0xFFxxxxxx` pruning on load/new game; `EventManager::Tick()` deferred queue fixes; `std::string` `eventName` (>= 32 chars) & 64-bit `-1` input wildcard fix; `Commands_Input` & `Hooks_Input` bounds (`ctrl < 29`, wheel `8`/`9`, `IsControl`); SDL `MenuTapKey`/`MenuHoldKey`/`MenuReleaseKey` + SDL Gamepad control bridging; virtual UI `GetCursorPos`; `CellScanInfo`, `s_lastDroppedItem`, `s_lastPlayerCell` FormIDs; `TESDescription` destructor scrub. | Build `0` errors; Lint `0` problems (12 files); In-game `@repro`: **PASS (`20/20`)** |
| **[gnarlyman/viblivion#71](https://github.com/gnarlyman/viblivion/pull/71)** | `fix/obse-pluginapi-compiler-batch` (`3ba0b36`) | **C-7 (part), C-8, C-9, `PluginAPI`:** `OBSEInputInterface` & `OBSEEventManagerInterface` + `QueryInterface` wiring (`Console`, `CommandTable`, `Input`, `EventManager`) + `GetParentPlugin`; `OBSEHooks::Init()` pre-plugin init order; 2-pass `PluginManager::Init()`; broadcast `RegisterListener(..., NULL, ...)` index-0 fix; `s_parsingExpressionDepth` counter; LF/CR/CRLF & UTF-8 BOM support in `Preprocessor::AdvanceLine`, `RunBatchScript`, and `MenuConsole::Idle` (`bat`); `PrintToFile` null/`%` hardening; POSIX INI/batch path separators. | Build `0` errors; Lint `0` problems (11 files); In-game `@repro`: **PASS (`11/11`)** |
| **[gnarlyman/viblivion#72](https://github.com/gnarlyman/viblivion/pull/72)** | `feat/obse-wave1-skybsa-usv` | **Wave 1 Native Extensions:** Built-in `SkyBSA` (`v1.1.0`) loose-over-BSA timestamp priority, `OBSE_Elys_USV` (`v0.93`) unvoiced dialogue hold duration, and `Cmd_FileExists_Execute` built-in `.dll` bridge. | Build `0` errors; Lint `0` problems; Verified on `integration/obse-native-mods`. |
| **[gnarlyman/viblivion#73](https://github.com/gnarlyman/viblivion/pull/73)** | `feat/obse-wave2-blockhead` | **Wave 2 Clean-Room Native Blockhead (`v11.1`, `0x27F0`–`0x27FD`):** 3-tier `PerNPC`/`PerRace`/scripted head, body, hair, age, `_BLKD_` anim & equipment UDF overrides + `RaceSexMenu` camera parity (`docs/specs/obse_blockhead_spec.md`). | Build `0` errors; Lint `0` problems; OCOv2 v2.03 `s_ocov2_races_and_ages` `95.83%` visual match, `ShowRaceMenu` `0.9968` SSIM, `1,080.8` avg uncapped FPS. |
| **[gnarlyman/viblivion#74](https://github.com/gnarlyman/viblivion/pull/74)** | `feat/obse-wave3-menuque` (`53ac75a4`, integration `83c5166c` `#366`) | **Wave 3 Clean-Room Native MenuQue (`v16b`, `"OBSE_Kyoma_MenuQue"` v16, `0x25D0`–`0x25EE`, `0x26B0`–`0x26CF`, `0x27B0`–`0x27CA`):** All 90 opcodes, XML string/rotation/locus/active operators & `InsertXML`/`InsertXMLTemplate`, extra font slots `7`–`31`, UI UDF events & widgets, synchronous `ShowGenericMenu`, world/local map & custom skill hooks (`docs/specs/obse_menuque_spec.md`). | Build `0` errors; Lint `0` problems (43 files); In-game `@repro`: **PASS (`24/24`)**; Differential parity vs Retail `MenuQue.dll` across **HUD Status Bars 5.3.2** (`97.82%` HUD, `988.0` avg uncapped FPS), **LINK 2.0.2 + Enhanced Hotkeys 2.3.1** (`99.30%` visual, `99.97%` HUD), and **Dynamic Map 2.1.1** (`96.78%` visual, `0/11` total HUD gate fails). |
| **[gnarlyman/viblivion#76](https://github.com/gnarlyman/viblivion/pull/76)** | `feat/obse-wave4a-conscribe` (`7c8bce92`, integration `e84740fb` `#368`) | **Wave 4A Clean-Room Native ConScribe (`v10.0`, `"ConScribe"` `0x0A0181FD` / `167870973`, `0x25A0`–`0x25A6`):** All 7 opcodes (`Scribe`, `RegisterLog`, `UnregisterLog`, `GetRegisteredLogNames`, `ReadFromLog`, `GetLogLineCount`, `DeleteLinesFromLog`), `ConScribe.ini` auto-creation & settings, `Per-Mod\` / `Per-Script\` / console capture (`Static`, `PerSession`, `PerLoad`) & backup rotation, v3 `CSMN`/`CSRL`/`CSDI`/`CSEC` co-save persistence, and live-disk `Cmd_FileExists_Execute` probing (`docs/specs/obse_conscribe_spec.md`). | Build `0` errors; Lint `0` problems (8 files); Standalone unit harness `406/406`; In-game `@repro`: **PASS (`15/15`, `V#14086`)**; Differential parity vs Retail `ConScribe.dll` v10.0 + **LINK 2.0.2** (`s_conscribe_link_persistence` `V#14082` vs `R#14078`: **`98.08%` visual, `97.93%` worst shot, `0/2` HUD gate fails**). |
| **[gnarlyman/viblivion#77](https://github.com/gnarlyman/viblivion/pull/77)** | `feat/obse-wave4b-uncapper` (`4f46a2d8`, integration `e84740fb` `#368`) | **Wave 4B Clean-Room Native Oblivion -Elys- Uncapper (`v0.96`, `"OBSE_Elys_Uncapper"` v94 / `0x5E`):** All 28 cap and formula adjustments raising player skill use & `LevelUpMenu` attribute gains from `100` to `200` and scaling weapon damage, Hand to Hand damage, and spell magicka cost across `100..200` (`docs/specs/obse_elys_uncapper_spec.md`). | Build `0` errors; Lint `0` problems (10 files); In-game `@repro`: **PASS (`13/13`, `V#14095`)**; Differential parity vs Retail `OBSE_Elys_Uncapper.dll` v0.96 (`s_uncapper_attributes_and_skills` `V#14083` vs `R#14075`: **`99.36%` visual, `99.99%` HUD, `0/5` HUD gate fails**); Unlocked Tier-0 FPS (`V#14092`: **`1,601.4` avg FPS, `2,499.4` median FPS, `p99 = 1.36 ms`**). |

---

## 1. Architecture Summary: How xOBSE Lives in `viblivion`

In commit `57c2bee`, xOBSE **v22.15** (`OBSE_VERSION_INTEGER = 22`, `OBSE_VERSION_INTEGER_MINOR = 15` in `src/OBSE/obse_version.h`) was ported statically into the executable under `src/OBSE/` (~82k LOC) behind `#ifdef VIBLIVION_OBSE`:

- **100% Core xOBSE Opcode Parity (`0x1400`–`0x22xx`):** `src/OBSE/CommandTable.cpp` registers the full xOBSE 22.15 command table in exact opcode order. `src/OBSE/stubs/` is empty (**0 unported stub commands**).
- **Direct C++ Engine Hooks Instead of x86 Detours:** Where retail xOBSE binary-patched `Oblivion.exe`, `viblivion` calls directly into `namespace OBSEHooks` (`src/OBSE/Hooks.h`) and accesses private decomp fields via `friend struct OBSEAccess` (`src/OBSE/Access.h`).
- **In-Game Compiler Included (`OBSE_COMPILER = 1`):** `src/OBSE/obse_prefix.h` compiles both the runtime evaluator and the editor expression/loop/UDF compiler into the game, powering console `eval`/`Let`, `RunScriptLine`, `RunBatchScript`, and `@repro`.
- **`.obse` Co-Save Format Preserved:** `src/OBSE/Serialization.cpp` writes binary-compatible `'OBSE'` v1 co-saves (`MODS`, `STVS`/`STVR`/`STVE`, `ARVS`/`ARVR`/`ARVE`, `GLOB`, plus per-extension chunks keyed by `opcodeBase`).
- **Built-In `OBSEExtension` Mechanism Instead of 32-Bit DLLs:** `src/OBSE/PluginAPI.h` defines `OBSE_REGISTER_EXTENSION(query, load)` so native extension ports (Blockhead, MenuQue, etc.) compile directly into the executable while retaining their historical `opcodeBase`, `PluginInfo` name/version, and `.obse` co-save chunks.

---

## 2. Status of Pre-Existing PRs & Residual Gaps

| PR / Commit | Repo & State | What It Fixes | Residual Gap Resolution Status |
| :--- | :--- | :--- | :--- |
| **Upstream `#51`** (`a477d9f`) | `new-coke/viblivion` **MERGED** | Fixed 64-bit pointer offset math in `ISingleton.h`. | Clean. |
| **Upstream `#108`** (`24f31ba`) | `new-coke/viblivion` **MERGED** | Cleared stale `pRefObj->pForm` when ref var FormID becomes `0`; bounds-checked `CommandNameAt` in `ExpressionEvaluator`. | ~~`Error(...)` missing `va_end` and null `cEditorID.m_data` `%s`~~ -> **Resolved in [#69](https://github.com/gnarlyman/viblivion/pull/69) (`f79f4c0`)**. |
| **Upstream `#154` / `4af699c`** | `new-coke/viblivion` **MERGED** | Validated `TryGetReference` via `LookupFormByID` before RTTI `dynamic_cast` on all platforms. | ~~`EventCallback` raw `TESForm*` filter pointers~~ -> **Resolved in [#70](https://github.com/gnarlyman/viblivion/pull/70) (`082e44d`)**. |
| **Upstream `#159`** (`68a9569`) | `new-coke/viblivion` **MERGED** | Handled both `\` and `/` in `GetOblivionDirectory()`. | ~~`Settings.cpp` hardcoded `Data\\OBSE\\obse.ini` backslashes~~ -> **Resolved in [#71](https://github.com/gnarlyman/viblivion/pull/71) (`3ba0b36`)**. |
| **Fork PR `#46`** (`fix/obse-runtime-crashes`) | `gnarlyman/viblivion` **MERGED** (`80ce0bc`) | Fixed `ExtractFormattedString` 16 KB `sprintf` overflow & `%` crashes (`G-191`), `ShowError`/`Print`/`PrintD` format-string crashes (`G-192`), negative/OOB string slice crashes (`G-193`), and null `curToken` deref (`G-172`). | ~~`Cmd_PrintToFile_Execute` unchecked `fileptr` & raw `fprintf` `%`~~ -> **Resolved in [#71](https://github.com/gnarlyman/viblivion/pull/71) (`3ba0b36`)**. |
| **Fork PR `#48`** (`fix/g183-travel-horse-uaf`) | `gnarlyman/viblivion` **MERGED** (`80ce0bc`) | Tracks and scrubs `ExtraTravelHorse::pHorse` on ref destruction; null-guards `Get/SetTravelHorse`. | Clean. |
| **Fork PR `#49`** (`fix/obse-varcache-uaf`) | `gnarlyman/viblivion` **MERGED** (`80ce0bc`) | Evicts `VarCache` in `VarMap::State::Insert`, `Delete`, and `Reset` to stop freed `ArrayVar*` UAF (`G-195`/`S-211`). | Clean. |
| **Fork PR `#65`** (`fix/wave4-obse-lifecycle-ir`) | `gnarlyman/viblivion` **OPEN** (`04cf631`) | Runs `InventoryReference::Clean()` before `DoDeferredDelete()`, cleans IRs on load/exit, wires `ExitToMainMenu`/`ExitGame`/`ExitGameConsole`, invalidates sibling IRs, converts `g_LastCreated*` & trade caches to FormIDs. | ~~`s_lastDroppedItem` raw `TESForm*`~~ -> **Resolved in [#70](https://github.com/gnarlyman/viblivion/pull/70) (`082e44d`)** (`GameMenus.cpp` left untouched to avoid merge conflicts with `#65`). |
| **Fork PR `#66`** (`fix/wave4-script-unwind-loops`) | `gnarlyman/viblivion` **OPEN** (`6ac6549`) | Validates `ContainerIterLoop` snapshot pointers against live `InventoryChanges` and adds RAII `ScriptRunGuard` unwinding `LoopManager` and `ExtractArgsOverride::s_stack` on early `Return`/error. | Clean; zero merge conflicts with `#68`–`#71`. |
| **Upstream `#144`** (`bugfix/oblivion_save_corruption`) | `new-coke/viblivion` **OPEN** | Atomic `.ess.pending` + `.obse.pending` staged writes with `.rollback` recovery so failed saves never desync `.ess` and `.obse`. | Zero merge conflicts with `#68`–`#71`. |
| **Upstream Issue `#97`** | `new-coke/viblivion` **OPEN** | `bat` and `RunBatchScript` fail on LF line endings and non-VFS paths on Linux/POSIX. | ~~LF line endings in `bat`, `RunBatchScript`, and `Preprocessor::AdvanceLine`~~ -> **Resolved in [#71](https://github.com/gnarlyman/viblivion/pull/71) (`3ba0b36`)**. |

---

## 3. Audited Core OBSE Findings & Resolution Evidence

### P0 — Critical Memory Leaks, Buffer Overflows, Crashes & Save Contamination

- ~~**C-1. Pervasive Heap Leak on Every `StringVar::String()` and `StringVar::SubString()` Call + Unreset `modified` Flag**~~ — **RESOLVED in [#68](https://github.com/gnarlyman/viblivion/pull/68) (`35a7f0f`)**
  - *Classification:* Game Issue (`viblivion` -> OBSE `StringVar` heap lifecycle).
  - *Fix & Evidence:* Freed temporary `new char[]` buffers returned by `ConvertToMultibyteString()` in `StringVar::String()` and `StringVar::SubString()`, default-initialized `multibyte_len = 0` and `modified = true`, and reset `modified = false` in `StringVar::GetCString()`. Verified via `build_x64.py --link`, `lint.py` (`0` problems), and in-game x64 `@repro` (`16/16 PASS`).

- ~~**C-2. Cross-Save Contamination & Co-Save Bloat When Loading Saves Without `.obse` or Starting a New Game**~~ — **RESOLVED in [#68](https://github.com/gnarlyman/viblivion/pull/68) (`35a7f0f`)**
  - *Classification:* Game Issue (`viblivion` -> OBSE Serialization Lifecycle).
  - *Fix & Evidence:* Tracked `s_preloaded` so early-failing `TESSaveLoadGame::LoadGame` calls (before `OBSEHooks::PreLoadGame`) never wipe live `g_StringMap`/`g_ArrayMap`, invoked `preload(numChunks = 0)` when loading a vanilla `.ess` with no `.obse` co-save, and tracked `s_hadGameSession` so post-session `NewGame` resets `g_StringMap` and `g_ArrayMap` while preserving initial startup main-menu quest variables. Verified via in-game x64 `@repro` (`16/16 PASS`).

- ~~**C-3. Stack Buffer Overflows in Co-Save Loaders (`StringVarMap::Load`, `ArrayVarMap::Load`, `ReadModListFromCoSave`) + Off-by-One Null Byte in `STVR`**~~ — **RESOLVED in [#68](https://github.com/gnarlyman/viblivion/pull/68) (`35a7f0f`)**
  - *Classification:* Game Issue (`viblivion` -> Stack Buffer Overflow & `.obse` Co-Save Format Parity).
  - *Fix & Evidence:* Replaced fixed `0x4000` (16 KB) and `0x104` stack buffers in `StringVarMap::Load`, `ArrayVarMap::Load`, and `ReadModListFromCoSave` with exact-sized `std::string` buffers (plus `ReadGlobals` `dataLen < 4` underflow guard), and excluded trailing NUL from `multibyte_len` so `STVR` matches classic OBSE length. Verified via in-game x64 `@repro` (`16/16 PASS`, including 20,000-byte `StringVar` & `ArrayVar` `.obse` save/load round-trip).

- ~~**C-4. `EventManager` Lifecycle Hazards: `Tick()` Hang/Crash, Cross-Save Handler Leaks, and Raw Filter Pointer `dynamic_cast` UAF**~~ — **RESOLVED in [#70](https://github.com/gnarlyman/viblivion/pull/70) (`082e44d`)**
  - *Classification:* Game Issue (`viblivion` -> 64-Bit / Pointer-Lifetime UAF & Deferred Queue Logic).
  - *Fix & Evidence:* Stored 32-bit `FormID`s for non-input `EventCallback` filters (`source`, `object`, `callingObj`) and `script`, resolving via `LookupFormByID` before RTTI/`EffectSetting` casts; pruned stale `0xFFxxxxxx` dynamic-form callbacks on `LoadGame`/`NewGame`; fixed `EventManager::Tick()` removed-callback increment, `SetInUse(false)`, and guarded `erase()`. Verified via in-game x64 `@repro` (`20/20 PASS`).

- ~~**C-5. `Serialization::HandleLoadGame` Out-of-Bounds Vector Write When a Built-In Extension Has No Save Callback**~~ — **RESOLVED in [#68](https://github.com/gnarlyman/viblivion/pull/68) (`35a7f0f`)**
  - *Classification:* Game Issue (`viblivion` -> Out-of-Bounds Container Access).
  - *Fix & Evidence:* Added `pluginIdx < s_pluginCallbacks.size()` bounds checks before indexing `s_pluginCallbacks` and widened `s_preloadModRefIDs` from `0xFF` to `0x100`. Verified via in-game x64 `@repro` (`16/16 PASS`).

- ~~**C-6. Unbounded `strcpy` / `memcpy` Into Command Stack Buffers When Passing Long `StringVar`s**~~ — **RESOLVED in [#69](https://github.com/gnarlyman/viblivion/pull/69) (`f79f4c0`)**
  - *Classification:* Game Issue (`viblivion` -> Stack Buffer Overflow & String-Var Resolution Parity).
  - *Fix & Evidence:* Unified `$var`, `$Quest.var`, and `"%e"` resolution and bounded caller stack-buffer copies to `0xFF` chars + NUL (`0x100` bytes) across `OBSEHooks::ResolveStringArg`, `v_ExtractArgsEx`, and `ExpressionEvaluator::ConvertDefaultArg`, and widened `Get/SetSoundAttenuation` `whichStr` to `0x100`. Verified via in-game x64 `@repro` (`14/14 PASS`).

- ~~**C-7. 64-Bit & ARM64 Bugs in `SetEventHandler` Input Wildcards, `Commands_String`, `Commands_Input`, and `Commands_Console`**~~ — **RESOLVED in [#68](https://github.com/gnarlyman/viblivion/pull/68), [#69](https://github.com/gnarlyman/viblivion/pull/69), [#70](https://github.com/gnarlyman/viblivion/pull/70), and [#71](https://github.com/gnarlyman/viblivion/pull/71)**
  - *Classification:* Game Issue (`viblivion` -> `64-bit / x64` & ARM64 Portability / Bounds Safety).
  - *Fix & Evidence:*
    - `ExtractEventCallback` 64-bit `-1` input wildcard (`SInt32` -> `intptr_t` sign extension), dynamic `std::string eventName` (>= 32 chars), `Cmd_SetEventHandler_Parse` guard, and `GetFormFromMod` `refIDString[0x100]`: **PR `#70` (`082e44d`, `20/20 PASS`)**.
    - `Cmd_sv_ToNumeric_Execute` `startPos` bounds check & `UInt32` slice wraparound guards: **PR `#68` (`35a7f0f`, `16/16 PASS`)**.
    - `Commands_Input` & `Hooks_Input` `g_inputGlobal` null guards, `ctrl < 29`, `keyCode < kMaxMacros`, wheel `8`/`9` bounds checks, and `IsControl` empty-set guard: **PR `#70` (`082e44d`, `20/20 PASS`)**.
    - `Cmd_PrintToFile_Execute` null `fileptr` check & `%` sanitization: **PR `#71` (`3ba0b36`, `11/11 PASS`)**.
    - `ExpressionEvaluator::Error` `va_end` + null `cEditorID.m_data` guards & `memcpy` unaligned `SCDA` bytecode reads: **PR `#69` (`f79f4c0`, `14/14 PASS`)**.

---

### P1 — Compiler, Cross-Platform, UDF & Session State Bugs

- ~~**C-8. `Preprocessor::AdvanceLine` Only Splits on `"\r\n"` (Breaks LF Console Paste & Linux/macOS Scripts)**~~ — **RESOLVED in [#71](https://github.com/gnarlyman/viblivion/pull/71) (`3ba0b36`)**
  - *Classification:* Game Issue (`viblivion` -> Cross-Platform Compiler & Console Batch Parsing, Related to Upstream `#97`).
  - *Fix & Evidence:* Added `\r\n`, `\n` (LF-only), `\r`, and UTF-8 BOM handling across `Preprocessor::AdvanceLine`, `Cmd_RunBatchScript_Execute`, and `MenuConsole::Idle` (`bat`), plus POSIX `/` separator normalization in `Settings.cpp` and batch paths. Verified via in-game x64 `@repro` (`11/11 PASS` with pure-LF `\n` batch file).

- ~~**C-9. `ParseNestedFunction` Clobbers `s_bParsingExpression` on Doubly-Nested Calls**~~ — **RESOLVED in [#71](https://github.com/gnarlyman/viblivion/pull/71) (`3ba0b36`)**
  - *Classification:* Game Issue (`viblivion` -> OBSE Compiler Nesting State).
  - *Fix & Evidence:* Replaced `bool s_bParsingExpression` with `UInt32 s_parsingExpressionDepth` (reset in `OBSEHooks::BeginCompile`). Verified via in-game x64 `@repro` (`11/11 PASS`).

- ~~**C-10. User-Defined Function (`FunctionScripts`) `RefVar` High-Dword Hazard & Subnormal `double` Risk**~~ — **RESOLVED in [#69](https://github.com/gnarlyman/viblivion/pull/69) (`f79f4c0`)**
  - *Classification:* Game Issue (`viblivion` -> `64-bit / x64` & IEEE-754 Subnormal FTZ/DAZ Safety).
  - *Fix & Evidence:* Zeroed all 64 bits (`*(UInt64*)&var->fValue = formID`) when populating UDF `eVarType_Ref` parameters and changed `ScriptToken::GetBool()` for `kTokenType_RefVar` to `*(UInt32*)&value.var->fValue != 0`. Verified via in-game x64 `@repro` (`14/14 PASS`).

- ~~**C-11. Signed `char` `ctype` UB in `StringVar` & `Commands_String`**~~ — **RESOLVED in [#68](https://github.com/gnarlyman/viblivion/pull/68) (`35a7f0f`)**
  - *Classification:* Game Issue (`viblivion` -> CRT `ctype` Undefined Behavior on Bytes >= `0x80`).
  - *Fix & Evidence:* Cast `char` to `(unsigned char)` in `StringVar::GetCharType` / `CharToAscii` and guarded `wchar_t <= 0xFF` in `ToUpper`/`ToLower`. Verified via in-game x64 `@repro` (`16/16 PASS`).

- ~~**C-12. Dangling Session Caches, `ModLocalDataManager` Leaks, Case-Sensitive `ModTable::AliasMap`, and `ThreadLocal` Teardown**~~ — **RESOLVED in [#69](https://github.com/gnarlyman/viblivion/pull/69) (`f79f4c0`) and [#70](https://github.com/gnarlyman/viblivion/pull/70) (`082e44d`)**
  - *Classification:* Game Issue (`viblivion` -> Pointer-Lifetime UAF & Memory Leaks).
  - *Fix & Evidence:* Fixed `ModLocalDataManager` `delete[]` and `ArrayElement*` leaks, case-insensitive `ModTable::AliasMap`, and worker-thread `thread_local` RAII cleanup in `#69` (`14/14 PASS`); converted `CellScanInfo`, `s_lastDroppedItem`, and `s_lastPlayerCell` to `FormID`s and scrubbed `s_descriptionChanges` in `TESDescription::~TESDescription` in `#70` (`20/20 PASS`).

- ~~**C-13. Gamepad / Steam Deck / Switch Blindness in OBSE Input, `MenuTapKey`, & UI Cursor Commands**~~ — **RESOLVED in [#70](https://github.com/gnarlyman/viblivion/pull/70) (`082e44d`)**
  - *Classification:* Game Issue (`viblivion` -> `UI / Menu / Input` SDL & Gamepad Integration).
  - *Fix & Evidence:* Wired `OBSEHooks::InputFakeBufferedKey` into SDL builds (`MenuTapKey`/`MenuHoldKey`/`MenuReleaseKey`), bridged `ControlDisableMask` and SDL Gamepad controls in `Controls` and `OSInputGlobalsEx`, and switched `Cmd_GetCursorPos_Execute` to `InterfaceManager` virtual UI coordinates. Verified via in-game x64 `@repro` (`20/20 PASS`).

- ~~**C-14. (Uncovered During Verification) `CExpression` `0x40` / `0x200` Stack-Buffer Overrun on OBSE `'X'` Command Tokens**~~ — **RESOLVED in [#69](https://github.com/gnarlyman/viblivion/pull/69) (`f79f4c0`)**
  - *Classification:* Game Issue (`viblivion` -> Console / Script Dispatch Stack Buffer Overflow `0xC0000409`).
  - *Fix & Evidence:* Widened `CExpression` `m_Infix`, `m_Postfix`, `token`, `tokenBuffer`, and `postfix` buffers from `0x40`/`0x200` to `0x4000` with explicit bounds guards under `#ifdef VIBLIVION_OBSE`. Verified via in-game x64 `@repro` (`14/14 PASS`).

- ~~**Section 5 `PluginAPI` / `PluginManager` Prerequisites for Native Extensions**~~ — **RESOLVED in [#71](https://github.com/gnarlyman/viblivion/pull/71) (`3ba0b36`) and [#68](https://github.com/gnarlyman/viblivion/pull/68) (`35a7f0f`)**
  - *Classification:* Game Issue (`viblivion` -> OBSE `PluginAPI` & Init Lifecycle).
  - *Fix & Evidence:* Added `OBSEInputInterface` and `OBSEEventManagerInterface`, wired `kInterface_Console`, `kInterface_CommandTable`, `kInterface_Input`, and `kInterface_EventManager` in `PluginManager::QueryInterface`, recorded `GetParentPlugin` opcode bases, initialized serialization/TLS/`EventManager` before `CommandTable::Init()` loads extensions, made `PluginManager::Init()` two-pass (`query` then `load`), and included index `0` (`"OBSE"`) in broadcast `RegisterListener(..., NULL, ...)`. Verified via in-game x64 `@repro` (`11/11 PASS`).

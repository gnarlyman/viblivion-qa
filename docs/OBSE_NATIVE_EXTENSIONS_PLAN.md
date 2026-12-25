# Native OBSE Extensions & Clean-Room Mod Compatibility Plan

> **Companion Audit & Core Fix Tracker:** [`docs/reports/obse_audit_and_fixes_2026-12-24.md`](reports/obse_audit_and_fixes_2026-12-24.md) (covering core xOBSE v22.15 fixes in `gnarlyman/viblivion` PRs `#46`, `#48`, `#49`, `#65`, `#66`, and `#68`–`#71`, plus clean-room Native Extensions Waves 1–4 in `#72`, `#73`, `#74`, `#76`, and `#77`).
> **Integration Merge Conflicts & Upstream Sequence:** [`docs/reports/integration_merge_conflicts_and_upstream_plan.md`](reports/integration_merge_conflicts_and_upstream_plan.md) (`gnarlyman/viblivion:integration/obse-native-mods` at `e84740fb`, Build `#368`).
> **Clean-Room Factual Specifications:** [`docs/specs/obse_blockhead_spec.md`](specs/obse_blockhead_spec.md) (Wave 2 Blockhead v11.1), [`docs/specs/obse_menuque_spec.md`](specs/obse_menuque_spec.md) (Wave 3 MenuQue v16b), [`docs/specs/obse_conscribe_spec.md`](specs/obse_conscribe_spec.md) (Wave 4A ConScribe v10.0), and [`docs/specs/obse_elys_uncapper_spec.md`](specs/obse_elys_uncapper_spec.md) (Wave 4B Elys Uncapper v0.96).

---

## 1. Executive Summary & Architectural Decision

Popular "OBSE mods" fall into two distinct categories:
1. **Pure Scripted OBSE Mods (`.esp` / `.esm` + assets, opcodes `0x1400`–`0x22xx`):** Execute directly in `viblivion`'s built-in xOBSE v22.15 runtime (`src/OBSE/`). With core robustness PRs `#46`, `#48`, `#49`, `#65`, `#66`, and `#68`–`#71` landed, their script runtime is native 64-bit across Windows, Linux, macOS, and Nintendo Switch.
2. **Classic OBSE C++ DLL Plugins (`Data\OBSE\Plugins\*.dll`, opcodes `>= 0x2000`):** Shipped as 32-bit x86 Windows binaries (`Blockhead.dll`, `OBSE_Kyoma_MenuQue.dll`, `SkyBSA.dll`, `OBSE_Elys_USV.dll`, etc.).

### Architectural Decision: Native Built-In `OBSEExtension` (Not External 64-Bit DLLs)

**Decision:** Integrate Tier-1 ecosystem OBSE plugins (**SkyBSA**, **Universal Silent Voice**, **Blockhead**, **MenuQue**) **natively inside `viblivion`'s C++ source tree** as self-contained built-in `OBSEExtension` modules (`src/OBSE/Extensions/<Name>.{h,cpp}`) paired with narrow `#ifdef VIBLIVION_OBSE` engine hooks—not as externally loaded 64-bit `.dll`/`.so` files.

#### Why "Recompile Existing OBSE Plugins as 64-Bit DLLs" Fails
- **Only ~15% of a classic OBSE plugin uses `PluginAPI.h`:** Opcode registration (`SetOpcodeBase`), co-save serialization, messaging, and `StringVar`/`ArrayVar` helpers use `OBSEInterface`.
- **The other ~85% is raw 32-bit x86 binary patching against 2006 `Oblivion.exe`:** Classic Oblivion exposed no API for overriding FaceGen head parts, swapping biped body textures, injecting dynamic UI XML traits, or moving the `RaceSexMenu` camera. Plugins like `Blockhead` and `MenuQue` implemented those via `_declspec(naked) __asm` trampolines, `WriteRelJump`/`WriteRelCall` patches into hardcoded `0x00400000..0x00B40000` retail addresses, and reverse-engineered 32-bit struct headers (`obse/GameForms.h`) with 4-byte pointer padding.
- **Rewriting hooks against `viblivion`'s C++ classes is required either way:** MSVC x64 has no inline `__asm`, Linux/macOS/Switch use System V x86-64 / ARM64 calling conventions, retail addresses do not exist, and all engine classes (`TESRace`, `TESNPC`, `Actor`, `Tile`, `Menu`) have native 64-bit struct layouts.

#### Architectural Comparison

| Criterion | External 64-Bit C++ DLL (`Blockhead64.dll` importing engine classes) | Built-In Native `OBSEExtension` (`src/OBSE/Extensions/*`) | Future C-ABI Dynamic Plugin (`Plugins64/*.dll` using *only* `PluginAPI.h`) |
| :--- | :--- | :--- | :--- |
| **Stability & ABI Safety** | **Fragile:** editing 1 field in `Actor`, `TESRace`, or `Tile` silently breaks external DLLs; dual-CRT / `g_formHeap` cross-heap `free()` crashes. | **Compile-time verified:** single binary, single `g_formHeap`/CRT, zero struct-layout drift. | **Safe *only* if** plugins never touch internal C++ engine classes. |
| **Cross-Platform Parity** | **Poor:** separate `.dll`/`.so`/`.dylib` packaging; unavailable on static Switch `.nro` builds; blocked by Windows `SetDefaultDllDirectories` hardening. | **100% Native:** one codebase builds identically for Windows x64, Linux x64, macOS ARM64, and Switch ARM64. | Desktop only; requires per-OS loader plumbing. |
| **Performance & Threading** | Cross-DLL indirection; blocks LTO; legacy mid-function hooks risk data races with background `ModelLoader` threads. | **Fastest & thread-safe:** direct C++ calls at exact asset/UI sites without mutating shared `TESRace` globals. | Fine for script commands; unsuitable for hot engine hooks. |
| **Ease of Development** | **High friction:** requires `__declspec(dllexport)` across hundreds of engine classes and frozen C++ ABIs. | **Lowest friction:** 5–20 line C++ hooks in `TESRace.cpp` or `Tile.cpp` replace hundreds of lines of x86 assembly detours. | Easy for pure script helpers; cannot hook engine internals. |
| **Player UX** | Version-mismatch crashes whenever `Oblivion64.exe` updates without matching DLL updates. | **Zero setup:** players drop **OCOv2** or **HUD Status Bars** into `Data/` and play immediately (legacy 32-bit `.dll` files in `Data\OBSE\Plugins\` are harmlessly ignored). | Good for optional third-party script add-ons. |
| **License Hygiene** | Linking/loading GPL-3.0 plugin code tightly coupled to engine internals raises copyleft issues. | Clean-room implementation from the public Modder Contract copies **zero** GPL-3.0 or closed-source code. | Third-party plugin author owns their license. |

---

## 2. Why `PluginManager` & `PluginAPI` Still Matter Without `.dll` Files

Even though extensions are compiled into `Oblivion64.exe`, `PluginManager` (`src/OBSE/PluginManager.cpp`) and `OBSEExtension` (`src/OBSE/PluginAPI.h`, completed in `gnarlyman/viblivion#71`) remain essential as **OBSE's compatibility router and namespace isolation layer**:

1. **Mod Presence & Version Queries (`IsPluginInstalled` / `GetPluginVersion`):**
   Compiled `.esp` startup scripts check `GetPluginVersion "Blockhead" >= 11` (OCOv2) or `IsPluginInstalled "MenuQue"` (HUD Status Bars, Dynamic Map, Link, MOO). Registering each built-in `OBSEExtension` in `g_pluginManager` makes those checks succeed out of the box.
   - *Legacy `FileExists` Note:* A small number of older mods check `FileExists "Data\OBSE\Plugins\<PluginName>.dll"` (`Cmd_FileExists_Execute` in `src/OBSE/Commands_Inventory.cpp`). Having `Cmd_FileExists_Execute` also return `1` when `<PluginName>` matches an active built-in extension in `g_pluginManager` guarantees compatibility even when no dummy `.dll` file sits on disk.
2. **Sparse Hex Opcode Routing (`SetOpcodeBase`):**
   Core xOBSE opcodes start at `0x1400`. Classic OBSE plugins were assigned non-contiguous hex ranges (`0x2000` Pluggy, `0x25A0` ConScribe v10.0, `0x25D0` MenuQue, `0x27F0` Blockhead) baked directly into compiled `.esp` `SCDA` bytecode. `PluginManager::SetOpcodeBase` maps each built-in extension's commands to its exact historical opcode numbers.
3. **`.obse` Co-Save Chunk Isolation (`LookupHandleFromBaseOpcode`):**
   `.obse` co-save files store per-plugin data in chunks keyed by `opcodeBase` (`0x27F0`, `0x25D0`, etc.). Routing through `OBSESerializationInterface` isolates each extension's persisted data from core `STVS`/`ARVS` records and preserves save compatibility.
4. **Codebase Modularity & INI Kill-Switches:**
   Each built-in extension lives in its own isolated translation unit (`src/OBSE/Extensions/<Name>.{h,cpp}`), manages its own `Preload`/`Load`/`Save`/`NewGame` lifecycle, reads its standard `Data/OBSE/Plugins/<Name>.ini` user config if present, and can be toggled via `[OBSE] bBuiltin<Name>=1`.
   - *Linker Note:* Always invoke an explicit registration entrypoint from `PluginManager::Init()` (in addition to or instead of file-scope static `OBSE_REGISTER_EXTENSION`) so `/OPT:REF` / `-Wl,-dead_strip` cannot strip extension `.obj` files if `OBSE` is built as a static library target.

---

## 3. The "Modder Contract" & Two-Room Clean-Room Protocol

### Why Clean-Room Specification Works Across Nearly 100% of OBSE Plugins
No `.esp` mod or UI `.xml` file ever calls a plugin's internal C++ functions. Mods only interact with a plugin's **Modder Contract** (functional interoperability facts):
- Registered `PluginInfo` name string and integer version
- Hex opcode numbers, command names/aliases, `referenceRequired` flag, `ParamInfo` parameter signatures, and observable input/output behavior
- Asset directory paths and filename templates (e.g., `PerNPC\<ModName>\00XXXXXX_<Part>.dds`)
- Custom UI XML tags, `Tile` trait names/IDs, and expression operators
- `EventManager` custom event names and argument schemas
- Public `.ini` setting keys and `.obse` co-save record formats

### Strict Two-Room Clean-Room Workflow
Whenever an original OBSE plugin has an incompatible open-source license (e.g., **GPL-3.0** `shadeMe/Blockhead`, `ConScribe`) or is closed-source freeware (e.g., Kyoma's **MenuQue v16b**, for which an external decompilation exists):

1. **Room 1 — Specification Extraction (`viblivion-qa/docs/specs/`):**
   - Conducted strictly **outside** `viblivion` using public modder documentation, real `.esp`/`.xml` mod consumers, and (where needed for undocumented edge cases like MenuQue v16b) inspection of the external decompilation.
   - Produces a **pure factual specification Markdown file** in `viblivion-qa` (e.g., `docs/specs/obse_blockhead_spec.md`, `docs/specs/obse_menuque_spec.md`).
   - **Hard Rule:** Copy **zero** C++ source lines, decompiled expressions, internal struct definitions, internal variable/function names, or control-flow translations into the spec. Record only external inputs, outputs, constants/opcodes, data formats, and observable edge-case rules.
2. **Room 2 — Clean Native Implementation (`viblivion`):**
   - Executed by an isolated agent/session that **never reads** the GPL-3.0 repository or external decompilation directory.
   - Reads **only** the approved specification document in `viblivion-qa/docs/specs/` and `viblivion`'s own C++ codebase (`TESRace`, `TESNPC`, `Character`, `BipedAnim`, `Tile`, `Font`, `InterfaceManager`, `Menus/*`).
   - Implements idiomatic 64-bit C++ directly against `viblivion`'s engine classes.

---

## 4. Popular OBSE Plugin Ecosystem Matrix

| Plugin | Opcode Base & License | External Modder Contract | Native `viblivion` Strategy | Mods Unlocked |
| :--- | :--- | :--- | :--- | :--- |
| **SkyBSA** | None (MIT / Freeware) | Loose files in `Data/` override `.bsa` archives regardless of `ftLastWriteTime`; `"SkyBSA"` plugin check. | ~15-line loose-file priority setting in `TESShared/FileIO/Archive.cpp` (default on) + `"SkyBSA"` `OBSEExtension`. | All texture/mesh replacers on Steam/GOG installs with 2020+ BSA timestamps. |
| **Elys Universal Silent Voice** | None (Closed freeware) | Hold dialogue subtitles open (~4–8s scaled by text length) with silent voice playback when voice audio is missing; `"OBSE_Elys_USV"` check. | Native silent duration fallback in dialogue voice playback + `"OBSE_Elys_USV"` `OBSEExtension`. | Every unvoiced quest, companion, and overhaul mod. |
| **Blockhead** | `0x27F0` (GPL-3.0) | `"Blockhead"` v11, ~28 opcodes (`0x27F0`+), 3-tier Head/Body/Animation asset overrides, Equipment Override UDFs, `RaceSexMenu` free camera, `Blockhead.ini`. | Clean-room `src/OBSE/Extensions/Blockhead.{h,cpp}` + 5 narrow hooks (`TESRace`, `Character`/`TESNPC`, `Actor`/`InventoryMenu`, `BipedAnim`, `RaceSexMenu`). | **Oblivion Character Overhaul v2 (OCOv2)**, per-NPC/per-Race body replacers, custom companions. |
| **MenuQue** | `0x25D0` (Closed freeware, v16b) | `"MenuQue"` / `"OBSE_Kyoma_MenuQue"` v16, `0x25D0`+ opcodes (`InsertXML`, `Get/SetTileTrait`, etc.), custom `Tile` XML traits/operators, `Font 6+` slots, UI events & menu hooks. | Two-room clean-room spec (`docs/specs/obse_menuque_spec.md`) -> native `src/OBSE/Extensions/MenuQue.{h,cpp}` + direct `Tile` / `Font` / `Menus/*` hooks. | **HUD Status Bars**, **Dynamic Map**, **Link**, **Darnified UI extensions**, **Maskar's Oblivion Overhaul (MOO)**. |
| **Enhanced Camera / WalkBlessed** | None (INI only) | First-person visible body; diagonal movement animation smoothing. | Pure native `[Camera]` / `[Controls]` engine features in `viblivion` (no OBSE script layer required). | First-person immersion & third-person movement feel. |
| **EngineBugFixes / CobbFixes / OSR / FastExit** | None (Patches) | Crash fixes, high-FPS physics/timers, borderless window, clean exit. | Already native in `viblivion` (`FpsUnlock`, 64-bit heap, Vulkan RHI, engine bugfix PRs). | Core stability at >60 FPS and heavy load orders. |
| **NorthernUI** | Custom UI / XInput | Gamepad support + optional Skyrim-style XML skin (`xxn*` traits). | Controller UI is already native (`GamepadUI`); evaluate `xxn*` XML traits only if skin support is desired later. | Full controller/Steam Deck/Switch play. |
| **ConScribe** | `0x25A0` (GPL-3.0, v10.0) | `"ConScribe"` (`0x0A0181FD` / `167870973`), 7 opcodes (`0x25A0`–`0x25A6`: `Scribe`, `RegisterLog`, `UnregisterLog`, `GetRegisteredLogNames`, `ReadFromLog`, `GetLogLineCount`, `DeleteLinesFromLog`), `ConScribe.ini`, `Data\ConScribe Logs\*`, v3 `CSMN`/`CSRL`/`CSDI`/`CSEC` co-save. | **Implemented (Wave 4A, `#76`):** Two-room clean-room spec (`docs/specs/obse_conscribe_spec.md`) -> native `src/OBSE/Ext_ConScribe.{h,cpp}` + console capture & live-disk `FileExists`. | **LINK** in-game settings persistence & Export/Import backup (`LINK.log`), **MOO**, scripted config/diagnostic mods. |
| **Oblivion -Elys- Uncapper** | None (Closed freeware, v0.96) | `"OBSE_Elys_Uncapper"` (`version = 94` / `0x5E`), 200 ceiling for player skill use & `LevelUpMenu` attribute gains, plus `100..200` weapon/unarmed damage (`D`) and spell magicka cost (`M`) scaling. | **Implemented (Wave 4B, `#77`):** Two-room clean-room spec (`docs/specs/obse_elys_uncapper_spec.md`) -> native `src/OBSE/Ext_Uncapper.{h,cpp}` + 5 narrow `#ifdef VIBLIVION_OBSE` gameplay formula hooks. | High-level progression, **OOO / MOO / Maskar / Francesco's**, leveling & combat overhauls. |
| **Pluggy** | `0x2000` (Closed) | Scripted string/array/INI/HUD external opcodes. | Optional future shim implementing only safe sandboxed opcodes used by remaining legacy mods. | Legacy 2008–2010 pre-OBSE-v17 scripted mods. |

---

## 5. Phased Execution Roadmap & Holiday Branch Strategy

### Holiday Branching Strategy (`gnarlyman/viblivion`)
While upstream/PR reviews are quiet over the holidays until early January:
1. **Playtest Integration Branch (`integration/obse-native-mods`):**
   - Merge `fork/main` (`80ce0bc`, which includes `#46`, `#48`, `#49`) + open OBSE robustness PRs (`#65`, `#66`, `#68`, `#69`, `#70`, `#71`) + active engine bugfix PRs into one combined test branch for daily builds and real mod-stack testing.
2. **Independent Review-Ready Feature Branches:**
   - Base new extension branches off `fix/obse-pluginapi-compiler-batch` (`#71`, which provides the completed `PluginAPI`, 2-pass `PluginManager::Init()`, and pre-plugin subsystem initialization) so each wave below remains a clean, review-sized PR when reviewers return in January, then merge each into `integration/obse-native-mods`.

---

### Wave 1 — Zero-Opcode Mod Enablers (SkyBSA + Universal Silent Voice + `FileExists` Bridge)
- **Scope:**
  1. **Native SkyBSA:** Add `[Archive] bInvalidateOlderFiles` / loose-over-BSA timestamp bypass in `src/TESShared/FileIO/Archive.cpp` (default-enabled under `#ifdef VIBLIVION`) + built-in `"SkyBSA"` `OBSEExtension` entry.
  2. **Native Universal Silent Voice:** Hold unvoiced dialogue lines open for a configurable duration (~4–8s scaled by subtitle character count) with silent voice state so subtitles and facial/idle transitions behave normally without `.mp3` files + built-in `"OBSE_Elys_USV"` `OBSEExtension` entry.
  3. **`FileExists` Built-In Extension Awareness:** In `Cmd_FileExists_Execute` (`src/OBSE/Commands_Inventory.cpp`), recognize `Data\OBSE\Plugins\<Name>.dll` / `OBSE\Plugins\<Name>.dll` (case-insensitive, `/` or `\`) for active built-in extensions registered in `g_pluginManager`.
- **Verification:** `@repro` suite testing `IsPluginInstalled`, `GetPluginVersion`, `FileExists`, loose asset override with older `mtime` than `.bsa`, and unvoiced dialogue subtitle duration.

---

### Wave 2 — Native Blockhead (`0x27F0`)
Split into two focused PRs so **OCOv2** lands fast and cleanly:

#### Wave 2A: Blockhead Core + Head & Body Asset Overrides (Unlocks OCOv2)
- **Room 1 Spec (`docs/specs/obse_blockhead_spec.md`):** Document exact `"Blockhead"` v11 `PluginInfo`, all `0x27F0`+ command names/opcodes/`ParamInfo` tables from public Blockhead modder documentation, `Blockhead.ini` keys, co-save record schema, and exact `PerNPC` (`formID & 0x00FFFFFF` -> `00XXXXXX_<Part>`) / `PerRace` (`<M|F>\<RaceEditorID>_<Part>`) path templates across all 9 `RACE_HEAD_PART` slots, age texture prefixes, and 5 body slots (`UpperBody`, `LowerBody`, `Hand`, `Foot`, `Tail`).
- **Room 2 Implementation (`src/OBSE/Extensions/Blockhead.{h,cpp}`):**
  - Register `"Blockhead"` (`version = 11`) at `SetOpcodeBase(0x27F0)` with all ~28 opcodes registered in exact order (stubbing Wave 2B's anim/equip opcodes cleanly until 2B lands so no compiled `.esp` ever hits an unparsed opcode).
  - Implement 3-tier (`Scripted` -> `PerNPC` -> `PerRace` -> `Vanilla`) Head & FaceGen age asset overrides via `FileFinder` in `TESRace::GetFaceGenData` and `TESNPC::GetHeadPartModTexture` (`src/TESShared/TESRace.cpp`).
  - Implement 3-tier Body mesh & skin texture overrides (`Character` / `TESNPC` biped body resolution) and `RefreshBodyAssetOverrides`.
  - Persist scripted overrides in `.obse` under `0x27F0`, resetting all transient state on `Preload` / `NewGame`.
- **Verification:** `@repro` opcode + co-save round-trip suite + visual in-game `@screenshot` verification with **Oblivion Character Overhaul v2** confirming custom race/NPC faces render cleanly and the `"INSTALL BLOCKHEAD"` warning texture does not appear.

#### Wave 2B: Blockhead Animations, Equipment Override UDFs, & `RaceSexMenu` Camera
- **Room 2 Implementation:**
  - 3-tier `AnimationOverrides` (`PerNPC` / `PerRace`) in Actor special-anim resolution (without dirtying saved `TESNPC` `SpecialAnims` lists in `.ess`) + pain-free `InventoryMenu` 3D doll idle `.kf` override.
  - `RegisterEquipmentOverrideHandler` / `UnregisterEquipmentOverrideHandler` invoking registered OBSE UDFs during `TESBipedModelForm` slot model/texture resolution without mutating base `TESObjectARMO`/`TESObjectCLOT` forms globally.
  - `RaceSexMenu` (`src/Oblivion/Interface/Menus/RaceSexMenu.cpp`) free camera pan/orbit/zoom via WASD + mouse + `VIBLIVION_SDL` gamepad sticks/triggers (disabled while editing the character name text field).
- **Verification:** `@repro` UDF equipment override & special-anim test suite + `@screenshot` verification of `RaceSexMenu` free camera angles.

---

### Wave 3 — Clean-Room Native MenuQue (`0x25D0`)
1. **Wave 3A — Room 1 Factual Specification (`docs/specs/obse_menuque_spec.md`):**
   - Extract complete factual interface spec from MenuQue v16b documentation, real mod `.esp`/`.xml` consumers (**HUD Status Bars**, **Dynamic Map**, **Link**, **DarnUI**, **MOO**), and verification against the external MenuQue decompilation (strictly zero C++ code copied).
   - Pin exact `PluginInfo` name(s), version (`16`), full `0x25D0`+ opcode & `ParamInfo` table, custom `Tile` XML tags/traits/operators, `[Fonts]` extended slot rules (`Font 6+`), and MenuQue UI event schemas.
2. **Wave 3B — Room 2 Core XML Injection, Custom Tile Traits & Extended Fonts:**
   - Implement `src/OBSE/Extensions/MenuQue.{h,cpp}` + direct hooks in `src/Oblivion/Interface/Tile.cpp` (`InsertXML`, `InsertXMLTemplate`, custom XML operators & traits; also update `#ifdef TES4_OBSE` -> `#ifdef VIBLIVION_OBSE` on `friend struct OBSEAccess` in `Tile.h` if needed) and `src/Oblivion/Interface/Font.cpp` (`sFontFile_6+` / dynamic font loading).
3. **Wave 3C — Room 2 UI Event Dispatchers & Menu-Specific Hooks:**
   - Wire MenuQue UI events into `EventManager` and implement `MapMenu`, `MagicMenu`, `InventoryMenu`, and `QuickKeys` hooks required by **Dynamic Map**, **Link**, and **MOO**.
4. **Verification:**
   - Standalone `@repro` script tests for `0x25D0`+ commands and dynamic `InsertXML` widget creation.
   - Visual `@screenshot` inspection with **HUD Status Bars**, **Dynamic Map**, and **Link** loaded, plus a full headless `vibqa sweep --shim --weather-sync` pass verifying zero vanilla UI regressions.

---

### Wave 4 — Clean-Room Native ConScribe v10.0 (`0x25A0`) & Oblivion -Elys- Uncapper v0.96
1. **Wave 4A — Native ConScribe v10.0 (`gnarlyman/viblivion#76`):**
   - **Room 1 Spec (`docs/specs/obse_conscribe_spec.md`):** Extracted full v10.0 public contract (`PluginInfo` `infoVersion = 2`, `"ConScribe"`, `version = 0x0A0181FD` / `167870973`, `SetOpcodeBase(0x25A0)` opcodes `0x25A0`–`0x25A6`, all 7 `ConScribe.ini` keys & first-run auto-creation, `Per-Mod\` / `Per-Script\` / `Static Log.log` / `Log of <time>.log` routing & backup rotation, v3 `CSMN`/`CSRL`/`CSDI`/`CSEC` co-save schema, and `LINK.esp` consumer contract).
   - **Room 2 Implementation (`src/OBSE/Ext_ConScribe.{h,cpp}`):** Clean-room 64-bit extension (`[Extensions] bBuiltinConScribe=1` default) + console output capture hooks in `Interface.cpp` / `MenuConsole.cpp` + live-disk `Cmd_FileExists_Execute` probing for runtime-created/deleted files.
   - **Verification:** Differential parity against Retail + 32-bit `ConScribe.dll` v10.0 (`s_conscribe_link_persistence`, `V#14082` vs `R#14078`: `visual_pct = 98.08%`, `worst_pct = 97.93%`) and standalone `@repro` (`V#14086`: `15/15 PASS`).
2. **Wave 4B — Native Oblivion -Elys- Uncapper v0.96 (`gnarlyman/viblivion#77`):**
   - **Room 1 Spec (`docs/specs/obse_elys_uncapper_spec.md`):** Extracted complete v0.96 contract (`PluginInfo` `infoVersion = 1`, `"OBSE_Elys_Uncapper"`, `version = 94` / `0x5E`, zero plugin INI reads, and all 28 runtime cap/formula adjustments across `LevelUpMenu`, `PlayerCharacter::LevelUpAttribute`, `PlayerCharacter::UseSkill`, `CombatFormulas::CalcWeaponDamage`, `CombatFormulas::CalcHandToHandDamage`, and `MagicFormulas::AdjustMagicSpellCost`).
   - **Room 2 Implementation (`src/OBSE/Ext_Uncapper.{h,cpp}`):** Clean-room 64-bit extension (`[Extensions] bBuiltinUncapper=1` default) + narrow `#ifdef VIBLIVION_OBSE` hooks at all 5 gameplay sites.
   - **Verification:** Differential parity against Retail + 32-bit `OBSE_Elys_Uncapper.dll` v0.96 (`s_uncapper_attributes_and_skills`, `V#14083` vs `R#14075`: `visual_pct = 99.36%`, `hud_pct = 99.99%`), standalone `@repro` (`V#14095`: `13/13 PASS`), and unlocked Tier-0 FPS check (`V#14092`: `1,601.4` avg FPS, `2,499.4` median FPS, `p99 = 1.36 ms`).

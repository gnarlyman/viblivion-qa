# G-219 · HUD, subtitle, dialogue, and menu text turns permanently black after 4,096 UI 3D light allocations (NiDX9LightManager::GetFreeLightIndex)

- **Domain:** Game Issue / Original Oblivion 1.2.0416 Bug / Rendering (`NiDX9LightManager`)
- **Status:** IN PROGRESS
- **Reported on:** Veyrala (`vanilla_new_evil_039`, `PID 33584`, Build `#408` / `qa-live-rc9`, `0811746f6293aa4fb7e8e3196579d0d0354d078f`)

## Summary

After a long-running session allocates 4,096 fixed-function hardware light indices (e.g. from timed active-effect HUD icons cloning `meshes\menus\spell effect timer\timer.nif`), `NiDX9LightManager::GetFreeLightIndex()` wraps around `m_uiNextAvailableIndex == 4096` and returns stale `0` instead of the free index it just marked occupied. That lets a newly cloned `timer.nif` `NiDirectionalLight` overwrite `"MainSceneLight"` (slot `0`) with black ambient, turning all HUD, subtitle, dialogue, and menu text (`TileText` / `Font::MakeTriShape`) permanently `#000000` while icons/bars (`TileImage` / `Tile3D`, which set `SetEmittance(1,1,1)`) stay normal color. Each subsequent wrap also leaks one bitmap bit until all 4,096 bits saturate and the unbounded `do ... while (!found)` loop hangs forever.

## Live Career Onset Evidence

- All sessions `vanilla_new_evil_008..039` ran in the same `Oblivion64.exe` (`PID 33584`, Build `#408`).
- `vanilla_new_evil_025/t0083.webp` (turn `310`, `MagicMenu`): **normal** white/blue/brown text.
- Turns `315..369`: 28 `practice_cast` casts of `Protect` (`SHLD`, `duration > 0`).
- `vanilla_new_evil_025/t0112.webp` (turn `369`, `"Your Alteration skill increased."`): **pure black `#000000` text**.
- Persisted continuously across `vanilla_new_evil_025..039` (while the other 5 live careers remained normal).

## Root Cause (Confirmed Vanilla 1.2.0416 Parity)

1. `src/Oblivion/Interface/InterfaceManager.cpp:2172-2180`: `"MainSceneLight"` (`Ambient=(1,1,1)`) receives light slot `0` at startup and its `m_uiRevID` never changes again; `"CursorSceneLight"` receives slot `1`.
2. `src/Oblivion/Interface/TileImage.cpp:208-211` and `src/Oblivion/Interface/Tile3D.cpp:128-131` attach `NiMaterialProperty` with `SetEmittance(1,1,1)`. `src/Oblivion/Interface/Font.cpp:1630-1648` (`Font::MakeTriShape`) attaches no `NiMaterialProperty`, so glyph quads depend entirely on `"MainSceneLight"` ambient multiplying `SOURCE_AMB_DIFF` vertex colors.
3. `src/Oblivion/Interface/Menus/HUDMainMenu.cpp:1106` instantiates `icon_template` (cloning `meshes\menus\spell effect timer\timer.nif`, which contains `NiDirectionalLight` and `NiAmbientLight`) for timed active effects. UI NIFs load as markers (`Tile3D.cpp:102`) and render through fixed-function `NiDX9LightManager`.
4. `src/Gamebryo2.0/CORELIBS/NiDX9Renderer/NiDX9LightManager.cpp:24-44` — verified byte-for-byte against Retail `Oblivion.unpacked.exe` `1.2.0416` VA `0x00775FA0` (file offset `0x003753A0`):
   - `UInt32 result = m_uiNextAvailableIndex;` (`mov ebp, [edx+0x3C]`) is saved **before** the loop and never updated to `index` when a free bit is found.
   - Once `m_uiNextAvailableIndex` wraps past `4096`, it skips occupied slots `0` and `1`, marks bit `2` busy, returns `0`, and overwrites `"MainSceneLight"`.
5. `NiDX9LightManager::ReleaseLights()` (`lines 518-535`) never resets `m_uiNextAvailableIndex = 0` or zeroes `m_auiValidIndices`. `~NiDX9LightManager()` and `RemoveLight()` also shift signed `1 << (index & 0x1F)` instead of `1u << (index & 0x1F)`.

## Planned Fix (`#ifdef VIBLIVION`)

- `src/Gamebryo2.0/CORELIBS/NiDX9Renderer/NiDX9LightManager.cpp` (branch `fix/g219-light-manager-free-index-wrap`):
  - `GetFreeLightIndex()`: use `1u << (index & 0x1F)`, assign `result = index;` when claiming a free bit, and bound the loop with `scanned < 4096`.
  - `~NiDX9LightManager()` and `RemoveLight()`: use `1u << (index & 0x1F)`.
  - `ReleaseLights()`: reset `m_uiNextAvailableIndex = 0;` and `memset(m_auiValidIndices, 0, sizeof(m_auiValidIndices));`.

## Fix & Verification Update (Build #411 `qa-live-rc11`)
- **Fork PR:** [`gnarlyman/viblivion#119`](https://github.com/gnarlyman/viblivion/pull/119) (`3cf248d7`, `standalone` + `qa-soaking`, merged into `integration/qa-live` at `d25b31a0`).
- **QA Assets & Scenario PR:** [`gnarlyman/viblivion-qa#385`](https://github.com/gnarlyman/viblivion-qa/pull/385) (`db41a1d9`, hosting `s_g219_hud_light_index_wrap.txt`, `build_repro_g219.py`, blink GIF, and 4-panel comparison PNG).
- **UI 3D Light Source Correction:** `HUDMainMenu`'s `icon_template` `icon_timer` (`hud_main_menu.xml:97-112`) and `HUDReticle`'s `hudreticle_enemy_health` (`hud_reticle.xml:123-136`) load `Enemy Health Bar\Health_Bar01.NIF` (not `timer.nif`).
- **3-Way Empirical Parity (`s_g219_hud_light_index_wrap.txt`):** Retail `1.2.0416` (`run_7`) and Before `#410` (`vib_run_5`) match 1:1 (`Gold added.` `[126,121,91]`, Console `[127,125,116]`, Map Date `[58,29,16]`, Map Title `[27,40.5,71]`, `0.496x-0.506x`) vs After (`vib_run_6`) full brightness (`[254,244,183]`, `[255,251,233]`, `[117,59,33]`, `[52,80,142]`).
- **Standalone `@repro` (`build_repro_g219.py`, `0004E93A` + `player.dispel` x520):** Both Build `#410` (`vib_run_13`) and `g219-after` (`vib_run_14`) passed `Repro.log`; top-left notification `"Grand Elixir of Exploration added."` measured `p90 [126,121,91]` on `#410` vs `p90 [254,244,183]` after fix (`809` text-crop px diff `>20`).
- **Integration Build `#411` (`qa-live-rc11`, `d25b31a0`, 0 drafts):** `build_x64.py --link` exit `0` (`1624/1624` OK), `pe-audit ok: true`, `s_look_around` **`V#15531` PASS** (`11/11` shots, `2/2` saves, `20.61s`, `clean_quit: true`, `host_clean: true`). `certified_build.json` keeps `build_id: 408` and advances `on_game_stop_build_id` / `latest_certified_build_id` to `411`.

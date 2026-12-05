# `viblivion` Differential QA Issue Tracker

- **Tested Baseline (`origin/main`):** `7c96ed594bcafcca26f187b817a1fa4b8a510f4a` (`build_id = 8`, label `main-7c96ed5`, `Oblivion64.exe` PE audit `ok=True`)
- **Last Updated:** `2026-12-05`
- **Confirmed Scenario Suite:** `51` confirmed scenarios (full sweep: [sweep_main_7c96ed5_report.md](file:///C:/Users/mschon/repos/viblivion-qa/docs/reports/sweep_main_7c96ed5_report.md); historical `decd1bf` sweep: [full_sweep_shim_report.md](file:///C:/Users/mschon/repos/viblivion-qa/docs/reports/full_sweep_shim_report.md))
- **Latest Sweep Aggregate (`main-7c96ed5`, `shim_60hz`):** `49/51` completed (`267.15s`), `0` crashes outside unmerged PRs (`#9`, `#22`, `#23`), **Headline `75.70%`**, **Visual `62.59%`**, **State `84.12%`**, **Audio `99.74%`**, **Stability & RHI `100.00%`**

> **Maintenance Contract ([AGENTS.md](file:///C:/Users/mschon/repos/viblivion-qa/AGENTS.md)):**
> - Always classify every entry by **Domain** (`Game Issue` | `Harness / QA Issue` | `Non-Issue`) and technical **Sub-Category**.
> - Game issue repro steps must depend **only on `Oblivion64.exe`** (console / in-game actions from any save or new game — no QA harness dependencies) and demonstrate **only failing behavior**.
> - Attach visual screenshot links for any visual, UI, shader, physics-position, or gameplay-visible item.
> - Cross out resolved / superseded / non-issue entries with `~~...~~` once proven on `main`, covered by a merged PR, fixed in the QA harness, or ruled a non-issue.

---

## Summary Counts

| Domain / Bucket | Count | Status |
| --- | ---: | --- |
| **Game Issues — Open PRs Ready (`viblivion`)** | **4** | **PRs `#9`, `#22`, `#23`, `#24` open against `new-coke/viblivion:main`** |
| **Game Issues — Local Fix Ready (Needs PR)** | **1** | **`G-05`: `Sun::Update` (`0x00545830`) alpha swap in `Sun.cpp`** |
| **Needs Triage (Game vs Harness Boundary)** | **5** | **`I-01`..`I-05`: Tutorial modals, `LockpickMenu`, 1× audio `loadfail`, summon/shader diff, bridge pillar collision** |
| **Open Harness / QA / Oracle Issues** | **6** | **`H-01`..`H-06`: `FpsUnlock` `prid`/`FaceRef`/popup clicks, Retail `RW=1` sun occlusion, weather/`LVLC` variance, v4/v5 catch-up** |
| **~~Resolved / Fixed on `main` / Non-Issues~~** | **11** | **Crossed out (`R-01`..`R-11`) with PR/SHA, session links, and verification evidence** |

---

## Master Backlog

| ID | Domain | Category | Status | Summary | PR / SHA / Session |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **G-01** | Game Issue | Vanilla 1.2 Parity / Console Dispatch | **OPEN — PR #9 Ready** | Off-by-one `scriptConsole[]` shift (`>= 0x157`, `CONSOLE_OP_SHIFT=1`) | [PR #9](https://github.com/new-coke/viblivion/pull/9) / [Session `caaa8449`](conversation://caaa8449-f4ca-4458-b219-1a23cf0a4978) |
| **G-02** | Game Issue | 64-bit / x64 Pointer Truncation & Buffer Sizing | **OPEN — PR #22 Ready** | `SetGameSetting`/`GetINISetting` ptr trunc (`0xC0000005`), `g_aucSavedBipObjects` overflow (`0xC0000409`), `NiGetViewerString` `%p` (`0xC0000409`) | [PR #22](https://github.com/new-coke/viblivion/pull/22) (`049b183`) / [Session `efc743a0`](conversation://efc743a0-6c14-444c-9d4f-fff3d1410ece) |
| **G-03** | Game Issue | AI / Static Package Ownership | **OPEN — PR #23 Ready** | Double-free of static ESM `TESPackage` in `PlayerCharacter::Update` / `Actor::IsFleeing` (`0xC0000374` on exit) | [PR #23](https://github.com/new-coke/viblivion/pull/23) (`d8e6b77`) / [Session `943db922`](conversation://943db922-4c83-47a7-82d1-ec45139233f5) |
| **G-04** | Game Issue | UI / Input (`PersuasionMenu`) | **OPEN — PR #24 Open** | Persuasion wheel mouse & controller selection fix | [PR #24](https://github.com/new-coke/viblivion/pull/24) |
| **G-05** | Game Issue | Vanilla Byte-Match / Sky Rendering | **OPEN — Local Fix (Needs PR)** | `Sun::Update` (`0x00545830`) swapped `spSunBase->a` / `spSunGlare->a` | Local `Sun.cpp` / [Session `aa167282`](conversation://aa167282-5ed2-4ab6-a5b0-f3092a78873c) |
| **I-01** | Needs Triage | UI / Tutorial Quest Modals | **OPEN** | `Quest updated — Tutorial` popups block `save qa_end` in 3 scenarios | `V#261`, `V#265`, `V#295` |
| **I-02** | Needs Triage | UI / Minigame (`LockpickMenu`) | **OPEN** | `LockpickMenu` remains open after `Auto Attempt` click (`Skill: 100`, `Very Easy`) | `V#255` (`s_lockpick_sneak`) |
| **I-03** | Needs Triage | Audio / OpenAL | **OPEN** | `audio loadfail 1` in `s_wave2_services_progression_ui` (`Audio 87.5%`) | `V#289` |
| **I-04** | Needs Triage | Magic / Summons / Shaders | **OPEN** | Post-PR `#18` summon AI / `QUST 0x000224EB` & spell visual deltas | `V#280`, `V#288` |
| **I-05** | Needs Triage | Physics / Character Movement | **OPEN** | `s_door_exit` snags Weye bridge pillar (`pc_pos Δ=688u`, `Weye` vs `The Heartlands`) | `V#249` |
| **H-01** | Harness / QA | `FpsUnlock` Console (`apTargetRef`) | **OPEN** | `FpsUnlock.cpp:1333` ignores `prid` target (`10` scripts fail ref commands) | `sHarnessConsole` |
| **H-02** | Harness / QA | `FpsUnlock` Dynamic NPC Facing | **OPEN** | Static `Heading <deg>` misses moving NPCs (`face <formID>` unsupported) | `V#266`, `V#282`, `V#292` |
| **H-03** | Harness / QA | `FpsUnlock` Auto-Answer Desync | **OPEN** | `QHarnessAutoAnswer` leaves `GameplayMenu` open in `s_menus_tour` | `V#276` |
| **H-04** | Harness / QA | Retail Oracle (`RENDER_WINDOW=1`) | **OPEN** | Non-shot frames drop draws, starving `DoSunOcclusionQueury` (`spSunGlare=0`) | [Session `aa167282`](conversation://aa167282-5ed2-4ab6-a5b0-f3092a78873c) |
| **H-05** | Harness / QA | Comparator RNG (`coc` Weather / `LVLC`) | **OPEN** | Non-deterministic `coc` weather & `LVLC` count `-5` on multi-cell transition | `V#267`, `V#271`, `V#261`, `V#263` |
| **H-06** | Harness / QA | Oracle / Scenario Hygiene | **OPEN** | `s_exotic_creatures_weapons` `R#68` lacks `qa_end.ess`; `s_wave3_persuasion` no saves; 41 v4 oracles | `R#68`, `R#81` |

---

## Section A — Open Game Issues (PR Open / Ready on `new-coke/viblivion`)

### G-01 (`P0`): Console Command Table Off-by-One Shift (`>= 0x157`)
- **Domain & Classification:** **Game Issue** (`viblivion`) — *Vanilla 1.2.0416 Parity / Console Script Dispatch*
- **Status:** **OPEN — PR `#9` Ready** ([PR #9](https://github.com/new-coke/viblivion/pull/9))
- **Validated By:** [Session `caaa8449`](conversation://caaa8449-f4ca-4458-b219-1a23cf0a4978) (verified across 1.0, 1.1, and 1.2 builds that `#define CONSOLE_OP_SHIFT (OBLIVION_VERSION < OBLIVION_1_1_425)` eliminates all 43 opcode/index mismatches). *(Out-of-date note: `main @ 7c96ed5` does not yet have PR `#9` merged, so all 10 scenarios still exhibit shifted dispatch on `build_id = 8`.)*
- **Root Cause:** Deleting `PurgeCellBuffers` at `0x157` while keeping `CONSOLE_OP_SHIFT = 1` shifts `scriptConsole[]` (`TESScriptFunctions.cpp:12009, 12100-12153`) up by 1 for all commands `>= 0x157` (`ToggleDetectionStats` onward).
- **Affected Scenarios (`10`):** `s_world_weather_cmds` (`V#293`: `OutputArchiveProfile` invokes `QuitGame` `"Bye."`, losing `qa_end.ess` and `40.0%` state), `s_render_debug_cmds` (`V#286`), `s_save_load_menus` (`V#284`), `s_exotic_creatures_weapons` (`V#278`), `s_havok_alchemy_traps` (`V#279`), `s_wave2_crime_combat_havok` (`V#292`), `s_wave2_magic_vampire_shrine` (`V#294`), `s_wave2_services_progression_ui` (`V#289`), `s_wave4_prison_crime_stats_menus` (`V#282`), `s_wave4_traps_hinges_oblivion_shaders` (`V#283`).
- **Standalone In-Game Reproduction (`Oblivion64.exe` only):**
  1. Launch `Oblivion64.exe` (`main` @ `7c96ed5`), load any save (or open console on main menu).
  2. Open console (`~`) and run `OutputArchiveProfile x` -> immediately prints `Bye.` and exits the game (`QuitGame`), or run `tlb` -> prints `Missing parameter Integer.` instead of toggling lite-brite, or run `ToggleHDRDebug` -> executes `RevertWorld`.
- **Evidence:** [V#284 Harness.log](file:///E:/ViblivionQA/artifacts/vib_run_284/Harness.log), [V#293 Harness.log](file:///E:/ViblivionQA/artifacts/vib_run_293/Harness.log), and `build_id = 9` verification (`s_exotic_creatures_weapons` `V#222` visual `11.35% -> 56.51%` with `ToggleLiteBrite` restored).

### G-02 (`P0`): `SetGameSetting`/`GetINISetting` Pointer Truncation, `g_aucSavedBipObjects` `.bss` Overflow & `NiGetViewerString` `%p` Overflow
- **Domain & Classification:** **Game Issue** (`viblivion`) — *64-bit / x64 Modernization (Pointer Truncation & Buffer Sizing)*
- **Status:** **OPEN — PR `#22` Ready** ([PR #22](https://github.com/new-coke/viblivion/pull/22), commit `049b183`, companion to PR `#9`)
- **Fixed & Verified In:** [Session `efc743a0`](conversation://efc743a0-6c14-444c-9d4f-fff3d1410ece) (`build_id = 5` `s_render_debug_cmds` passed `exit_code = 0`, `10/10` shots, `qa_end.ess` saved, `99.74%` state). Still crashes on `origin/main` `7c96ed5` (`V#286`: `rc=3221225477` / `0xC0000005` after `9/10` shots).
- **Root Causes:**
  1. `SetGameSettingFunction` / `GetINISettingFunction` (`TESScriptFunctions.cpp`): 32-bit pointer truncation of `Setting*`.
  2. `g_aucSavedBipObjects` (`Character.h` / `Character.cpp`): sized as `[0x100]` raw bytes instead of `BIPOBJECT g_aucSavedBipObjects[16]`, overflowing adjacent `.bss` globals on x64 and corrupting INI settings.
  3. `NiGetViewerString(const char*, const void*)` (`NiViewerStrings.cpp`): undersized fixed buffer for 64-bit `%p` formatting (`NiSprintf` `_invoke_watson`).
- **Standalone In-Game Reproduction (`Oblivion64.exe` only, any save or new game):**
  1. Launch `Oblivion64.exe` (`main` @ `7c96ed5`) and open console (`~`).
  2. Run `SetGameSetting fJumpHeightMin 64` -> immediate `0xC0000005` Access Violation.
  3. *(Sibling repros)* Run `player.ShowViewerStrings` -> immediate `0xC0000409`; or equip/unequip armor then run `SetINISetting "bShowQuestMarkers:Gameplay" 1` -> `0xC0000409`.
- **Evidence:** [PR #22](https://github.com/new-coke/viblivion/pull/22), [V#286 Harness.log](file:///E:/ViblivionQA/artifacts/vib_run_286/Harness.log), [Session `efc743a0`](conversation://efc743a0-6c14-444c-9d4f-fff3d1410ece).

### G-03 (`P0`): `0xC0000374` Heap Corruption on Teardown (`PlayerCharacter::Update` / `Actor::IsFleeing` Static Package Double-Free)
- **Domain & Classification:** **Game Issue** (`viblivion`) — *AI / `TESPackage` Ownership (`GetIsCreated()`)*
- **Status:** **OPEN — PR `#23` Ready** ([PR #23](https://github.com/new-coke/viblivion/pull/23), commit `d8e6b77`)
- **Fixed & Verified In:** [Session `943db922`](conversation://943db922-4c83-47a7-82d1-ec45139233f5). Still crashes on `origin/main` `7c96ed5` (`V#290`: `s_actor_script_cmds` exits `rc=3221226356` / `0xC0000374` on teardown after completing all `9/9` shots and `qa_end.ess`).
- **Root Cause:** `PlayerCharacter::Update` (`PlayerCharacter.cpp:5118-5124`) and `Actor::IsFleeing` (`Actor.cpp:8247-8253`) delete `pCurrentPackage` without checking `GetIsCreated()`. When a static ESM `TESPackage` (`GetIsCreated() == false`) is assigned to the player, freeing it leaves a dangling pointer freed a second time in `TESDataHandler::ClearData` (`TESDataHandler.cpp:1903`).
- **Standalone In-Game Reproduction (`Oblivion64.exe` only, any loaded save, ~10 s):**
  1. Launch `Oblivion64.exe` (`main` @ `7c96ed5`) and load any save.
  2. Open console (`~`), run `player.AddScriptPackage 000558C5`, close console (`~`), let 1+ gameplay frame run, and quit (`qqq` or Exit to Desktop).
  3. Process terminates during teardown with `0xC0000374` (`STATUS_HEAP_CORRUPTION`).
- **Evidence:** [PR #23](https://github.com/new-coke/viblivion/pull/23), [V#290 Harness.log](file:///E:/ViblivionQA/artifacts/vib_run_290/Harness.log), [Session `943db922`](conversation://943db922-4c83-47a7-82d1-ec45139233f5).

### G-04 (`P2`): Persuasion Wheel Mouse & Controller Selection
- **Domain & Classification:** **Game Issue** (`viblivion`) — *UI / Input (`PersuasionMenu`)*
- **Status:** **OPEN — PR `#24` Open** ([PR #24](https://github.com/new-coke/viblivion/pull/24), branch `bugfix/persuasion_wheel_fix`, external PR)
- **Related Scenarios:** `s_dialogue_barter`, `s_wave3_persuasion_alchemy_crafting` (`DIVERGED` `72.39%` on `main-7c96ed5`).

---

## Section B — Open Game Issues (Local Fix Ready — Needs PR)

### G-05 (`P2`): `Sun::Update` (`0x00545830`) Swapped `spSunBase` / `spSunGlare` Vertex Alpha
- **Domain & Classification:** **Game Issue** (`viblivion`) — *Vanilla Byte-Match Discrepancy / Sky Rendering*
- **Status:** **OPEN — Local Fix Ready (Needs PR)** — fixed locally in uncommitted [Sun.cpp](file:///C:/Users/mschon/repos/viblivion/src/TESShared/Sky/Sun.cpp#L251-L262) (`build_id = 10` `local-fix-sun-alpha`, verified across `runs #215..#219`), isolated & proven in [Session `aa167282`](conversation://aa167282-5ed2-4ab6-a5b0-f3092a78873c). *(Note: the separate broad exterior HDR/glare blowout reported in `P2-2` was proven a **Retail Oracle `RENDER_WINDOW=1` artifact** — see `R-08` & `H-04`.)*
- **Root Cause:** Comparing `Sun.cpp` against byte-matched `reoblivion2` (`cluster_00545830.cpp:185-239`) showed `spSunBase->VertexColor.a` and `spSunGlare->VertexColor.a` were swapped: `viblivion` set `spSunBase` to `fAlpha` (`fGlare + fDisc`) and `spSunGlare` to `fGlare`, dropping `fDisc` during weather blends and dimming the sun disc in low-glare weather. Restoring `spSunBase->a = fFade` and `spSunGlare->a = fAlpha` matches vanilla `0x00545830`.
- **Standalone In-Game Reproduction (`Oblivion64.exe` only, any save or main-menu console):**
  1. Launch `Oblivion64.exe` (`main` @ `7c96ed5`) with `bDoHighDynamicRange=1`.
  2. Open console (`~`), run:
     ```text
     coc WeyeExterior
     set GameHour to 17.71
     fw 38EEE 1
     ```
  3. Close console, turn west (`W` on compass) toward the setting sun, wait ~1 s, then run `fw 38EF1` (`Clear` -> `Overcast`). Sun disc/glare alpha snaps instead of blending smoothly with `fDisc + fGlare`.
- **Screenshot Evidence:** [p2_2_s_door_exit_f1340_comparison.png](file:///C:/Users/mschon/.gemini/antigravity-cli/brain/aa167282-5ed2-4ab6-a5b0-f3092a78873c/evidence/p2_2_s_door_exit_f1340_comparison.png), [s_door_exit_f1340_vib_b10_fixed.png](file:///C:/Users/mschon/.gemini/antigravity-cli/brain/aa167282-5ed2-4ab6-a5b0-f3092a78873c/evidence/s_door_exit_f1340_vib_b10_fixed.png), [s_city_chorrol_f2697_vib_b10_fixed.png](file:///C:/Users/mschon/.gemini/antigravity-cli/brain/aa167282-5ed2-4ab6-a5b0-f3092a78873c/evidence/s_city_chorrol_f2697_vib_b10_fixed.png).

---

## Section C — Open Issues Requiring Investigation (Game vs Harness Boundary)

### I-01 (`P1`): `Quest updated — Tutorial` Modals Blocking `qa_end.ess` (`s_coast_fort`, `s_death_load`, `s_script_actor_queries`)
- **Domain & Classification:** **Needs Triage (`Game UI/INI` vs `FpsUnlock Harness`)** — *UI / Tutorial Quest Modal (`MessageMenu`)*
- **Status:** **OPEN** (`main-7c96ed5`, reproducible in `V#261`, `V#265`, `V#295`)
- **Observed Behavior:** At the moment `save qa_end` is dispatched on `build_id = 8`, Retail Golden is in clean gameplay (`mode=1`) and writes `qa_end.ess`, whereas `Oblivion64.exe` has a `"Quest updated — Tutorial"` modal (`"Your Health is low..."` or `"You have picked up more than you can carry..."`) open on screen, suppressing `save qa_end` and dropping State score to `40.0%` (`missing_in_cand`). Note `s_coast_fort` previously saved `qa_end.ess` on `build_id = 4` (`V#98`), yet now triggers low-health tutorial on `V#261`.
- **Visual Evidence:**
  - `s_coast_fort`: [vib_f02687.png](file:///E:/ViblivionQA/artifacts/vib_run_261/vib_f02687.png) vs [retail_f02687.png](file:///E:/ViblivionQA/golden/s_coast_fort/run_56/retail_f02687.png)
  - `s_death_load`: [vib_f02946.png](file:///E:/ViblivionQA/artifacts/vib_run_265/vib_f02946.png) vs [retail_f02946.png](file:///E:/ViblivionQA/golden/s_death_load/run_60/retail_f02946.png)
  - `s_script_actor_queries`: [vib_f16258.png](file:///E:/ViblivionQA/artifacts/vib_run_295/vib_f16258.png) vs [retail_f16258.png](file:///E:/ViblivionQA/golden/s_script_actor_queries/run_85/retail_f16258.png)
- **Next Investigation:** Check whether `viblivion` differs from Retail in `General:bDisableTutorials` / `Tutorial` quest stage timing, and check why `FpsUnlock::QHarnessAutoAnswer` dismissed non-tutorial message boxes (`s_quest_stages`) while leaving Tutorial modals open.

### I-02 (`P1`): `LockpickMenu` Remaining Open After `Auto Attempt` (`s_lockpick_sneak`)
- **Domain & Classification:** **Needs Triage (`Game LockpickMenu / RNG` vs `Shim Click Timing`)** — *UI / Minigame*
- **Status:** **OPEN** (`V#255`: `58.77%` head, `59.54%` vis, `40.0%` state, `missing qa_end.ess`)
- **Observed Behavior:** Both Retail (`R#50`) and Viblivion (`V#255`) enter `WarehouseLock` with cursor centered on `Auto Attempt` (`Skill: 100`, `Lock Level: Very Easy`, `Picks Left: 24`), yet Retail finishes unlocking and exits to gameplay (`mode=1`), while `viblivion` stays stuck inside `LockpickMenu` (`vib_f02085.png`).
- **Visual Evidence:** [vib_f02085.png](file:///E:/ViblivionQA/artifacts/vib_run_255/vib_f02085.png) vs [retail_f02085.png](file:///E:/ViblivionQA/golden/s_lockpick_sneak/run_50/retail_f02085.png).

### I-03 (`P2`): Single `audio loadfail 1` in `s_wave2_services_progression_ui` (`V#289`)
- **Domain & Classification:** **Needs Triage (`Game Audio / OpenAL` vs `Shim OpenAL Hook`)** — *Audio*
- **Status:** **OPEN** (`V#289`: `Audio 87.5%`, `audio created 121 loadfail 1 played 125 playfail 0 voices 6 music 3`, the only scenario in 49 with `Audio < 100%`).
- **Evidence:** [V#289 Harness.log](file:///E:/ViblivionQA/artifacts/vib_run_289/Harness.log#L730).

### I-04 (`P2`): Post-PR `#18` Summon AI / `QUST 0x000224EB` & Spell Visual Deltas (`s_wave4_bound_summon_fog_saveload`, `s_spells_ranged_summon`)
- **Domain & Classification:** **Needs Triage (`Game Magic / Summon AI / Shaders` vs `PR #9 / RNG`)** — *Magic & Shaders*
- **Status:** **OPEN** (`V#288`: `80.62%` head, `61.28%` vis, `99.93%` state, `QUST 0x000224EB` + `9` flag diffs; `V#280`: `68.47%` head, `37.84%` vis, `pc_pos Δ=323u`). *(Note: `s_spell_cast` improved to `96.30%` head / `92.60%` vis with `100.0%` state post-PR `#18`, and `s_wave3_particles_magic_effects` `vib_f07121.png` hands now match `retail_f07121.png`.)*

### I-05 (`P2`): `s_door_exit` (`V#249`) Player Movement Snagging Weye Bridge Pillar
- **Domain & Classification:** **Needs Triage (`Character Movement / Collision` vs `Shim Turn Timing`)** — *Physics / Movement*
- **Status:** **OPEN** (`V#249`: `73.49%` head (`-8.82`), `48.78%` vis, `pc_pos Δ=688u`, `Weye` vs `The Heartlands` in `qa_end.ess`).
- **Visual Evidence:** [vib_f01600.png](file:///E:/ViblivionQA/artifacts/vib_run_249/vib_f01600.png) vs [retail_f01600.png](file:///E:/ViblivionQA/golden/s_door_exit/run_35/retail_f01600.png).

---

## Section D — Open Harness / QA / Retail Oracle Issues (Not `viblivion` Bugs)

- **H-01 (`P1`) — `FpsUnlock.cpp:1333` (`sHarnessConsole`) Drops `prid` Target (`apTargetRef = 0`):** [FpsUnlock.cpp](file:///C:/Users/mschon/repos/viblivion) executes every scheduled line with `apTargetRef = 0`, breaking interactive `prid <refID>` commands in `10` scripts (`Activate`, `Enable`, `RemoveAllItems`, `MoveToMarker` errors in `s_havok_alchemy_traps` `V#279`, `s_water_swim_horse` `V#269`, `s_wave2_services_progression_ui` `V#289`, `s_wave3_underwater_stealth_mounted` `V#285`, etc.).
- **H-02 (`P1`) — `FpsUnlock` Static `Heading <deg>` vs Moving NPC `face <formID>`:** Upstream `FpsUnlock.cpp` lacks dynamic `FaceRef <formID>`, causing aiming at Retail's static angle to miss moving NPCs in `s_dialogue_barter` (`V#266`, `48.58%` head, `32.0%` state), `s_wave2_crime_combat_havok` (`V#292`, `40.26%` head, `24.0%` state — [vib_f10179.png](file:///E:/ViblivionQA/artifacts/vib_run_292/vib_f10179.png) shows open Dialogue `Rumors`), and `s_wave4_prison_crime_stats_menus` (`V#282`).
- **H-03 (`P2`) — `FpsUnlock::QHarnessAutoAnswer` Modal Auto-Dismiss Desync (`s_menus_tour`):** Auto-dismissing `"Menus tour message"` desyncs subsequent UI clicks so `GameplayMenu` remains open ([vib_f03825.png](file:///E:/ViblivionQA/artifacts/vib_run_276/vib_f03825.png)) at `save qa_end` (`V#276`, `85.34%` vis, `40.0%` state).
- **H-04 (`P2`) — Retail Oracle `OBLIVION_D3D_RENDER_WINDOW=1` Sun Occlusion Starvation (`d3d9.cpp`):** Dropping draws on non-shot frames causes `BSShaderAccumulator::DoSunOcclusionQueury` to return `0` passed samples (`fPercentSunOccludedStored = 1.0`), culling `spSunGlare` in exterior Retail Goldens (proven via `RW=16` control in [Session `aa167282`](conversation://aa167282-5ed2-4ab6-a5b0-f3092a78873c), `MAD=3.34`).
- **H-05 (`P2`) — Non-Deterministic `coc` Weather RNG & Multi-Worldspace `LVLC` Threshold (`ess_diff.py`):**
  - `s_broadphase_transition_crash` (`V#267`, `95.28%` head, `90.59%` vis, `99.96%` state, `pc_pos Δ=0.106u`) matched all `366 == 366` non-`LVLC` dynamic refs (including all 360 crates), differing only in exterior `LVLC` `ACRE` spawns (`173 vs 168`, `-5`), which exceeds `ess_diff.py`'s `<= 2` threshold because the scenario transitions across multiple exterior areas (sewer exit + `00005E3D` + Prison District).
  - `coc` exterior weather rolls (`sky_weather` `Clear`/`Cloudy`/`Overcast`/`Fog`) vary between Retail and Viblivion even under fixed clock (`s_city_chorrol`, `s_coast_fort`, `s_cell_tour`, `s_oblivion_plane`).
- **H-06 (`P3`) — Golden Oracle & Scenario Completeness:**
  - `s_exotic_creatures_weapons` Retail `R#68` lacks `qa_end.ess` (`missing_in_retail`, caps `V#278` state at `40.0%`).
  - `s_wave3_persuasion_alchemy_crafting` cannot save `qa_end.ess` in either Retail (`R#81`) or Viblivion (`V#291`, `TrainingMenu` open).
  - `42` scenarios still use `oracle_fingerprint` v4 Retail Goldens (`9` UI/menu scenarios refreshed to `v5`).

---

## Section E — Resolved / Fixed on `main` (`7c96ed5`) & Crossed-Out Non-Issues

- ~~**R-01 (`P0-1`): `0xC0000005` Broadphase `removeDuplicates` 64-Bit Handle Truncation (`Issue #12`, `s_save_load_menus`, `s_broadphase_transition_crash`)**~~ — **FIXED ON `origin/main` (`4b04c95`, Merged [PR #21](https://github.com/new-coke/viblivion/pull/21))** — *Game Issue (64-bit / Havok)*. Verified in [Session `85ae6bb9`](conversation://85ae6bb9-10cd-48cb-a546-1ee316097b09) (`6/6` clean `s_save_load_menus` `#167..#172` on `main-7c96ed5`), in current sweep (`s_save_load_menus` `V#284`: `rc=0`, `12/12` shots, `qa_end.ess` saved; `s_broadphase_transition_crash` `V#267`: `rc=0`, `6/6` shots, `qa_end.ess` saved), and via `s_broadphase_transition_crash` A/B regression (`build_id = 4` `rc=3221225477` at `coc ICImperialLegionHQExit01` vs `build_id = 7` `run_166` `rc=0`, `95.28%` / `89.65%`).
- ~~**R-02 (`P1-2a`): Upright Creature Double-Height Havok Capsules (`s_bow_staves`, `s_exotic_creatures_weapons`, etc.)**~~ — **FIXED ON `origin/main` (`c093b2e`, Merged [PR #20](https://github.com/new-coke/viblivion/pull/20))** — *Game Issue (Vanilla Byte-Match `0x00895190`)*. Verified in [Session `92f2a2e4`](conversation://92f2a2e4-c684-42c1-8ec8-3532dd5109ee) (`bhkCharacterController::InitShapes` resetting `top = NiPoint3::ZERO`).
- ~~**R-03 (`P2-3a`): Multi-Pass Effect Shader Z-Fighting (`s_spell_cast`, effect shaders)**~~ — **FIXED ON `origin/main` (`6a685f8`, Merged [PR #18](https://github.com/new-coke/viblivion/pull/18))** — *Game Issue (Vulkan / GLSL `invariant gl_Position`)*. Verified on `main-7c96ed5`: `s_spell_cast` `V#275` `96.30%` head / `92.60%` vis / `100.0%` state; `s_wave3_particles_magic_effects` `vib_f07121.png` first-person glow matches `retail_f07121.png`.
- ~~**R-04: High-FPS Calendar, Active Effect & Process Clock Precision (`TES4_FPS_UNLOCK`)**~~ — **FIXED ON `origin/main` (`7c96ed5`, Merged [PR #19](https://github.com/new-coke/viblivion/pull/19))** — *Game Issue (Modernization / Double-Precision Clocks)*.
- ~~**R-05: Alchemy Tile Texture Mapping 16×16 vs 64×64**~~ — **FIXED ON `origin/main` (`36419e8`, Merged [PR #15](https://github.com/new-coke/viblivion/pull/15))** — *Game Issue (UI / Tile Value)*.
- ~~**R-06 (`P1-3`): Player `ACHR` (`0x00000014`) Save Serialization Size Mismatch & Minor Ref/Flag Deltas**~~ — **NON-ISSUE (Zero `viblivion` Bug) / RESOLVED IN `viblivion-qa` (`vib_sdl2_shim` + `state_diff.py` + `ess_diff.py`)** — Verified in [Session `c7208d38`](conversation://c7208d38-aad9-4f76-86ca-5806ee0e37f1): byte decoding proved `PlayerCharacter::SaveGame` is 100% vanilla-accurate (`3007 == 3007`, `3051 == 3051`, `3095 == 3095`); deltas came from `--shim` wall-clock OpenAL dialogue desync, missing `time(0)` hook, 1-frame loading-screen edge, and blind byte-length gating. Confirmed in sweep: `s_guard_arrest_jail` (`V#256`: `84.81%`, `df=0`), `s_guard_arrest_resist` (`V#254`: `82.02%`, `df=0`), `s_inn_roxey` (`V#257`: `90.80%`, `df=0`), `s_items_use2` (`V#273`: `91.94%`, `df=0`), `s_cell_tour` (`V#271`: `df=0`).
- ~~**R-07 (`P2-1`): Menu Backdrop Alpha Bleed & Local Map Grey Player Square (`s_menus_tabs`, `s_shop_wait`, `s_menus_tour`)**~~ — **NON-ISSUE (Zero `viblivion` Bug) / RESOLVED IN RETAIL ORACLE v5 (`d3d9.cpp` + `retail_oracle.py`)** — Verified in [Session `9a987ce7`](conversation://9a987ce7-f928-44aa-a934-9df05ed7d974): sepia 3D room backdrop and Weye Shack Local Map floorplan were accurate vanilla rendering obscured by `RENDER_WINDOW=1` skipping non-shot RT frames. Confirmed in sweep: `s_menus_tabs` (`V#252`: `99.61%` `NEAR_MATCH`, `99.22%` vis), `s_shop_wait` (`V#259`: `92.19%` head, `84.39%` vis).
- ~~**R-08 (`P2-2a`): Exterior HDR/Dusk Exposure, Sky Glare & Bloom Blowout**~~ — **NON-ISSUE (Zero HDR/Bloom Engine Bug) / Retail Oracle `RENDER_WINDOW=1` Sun Occlusion Artifact** — Verified in [Session `aa167282`](conversation://aa167282-5ed2-4ab6-a5b0-f3092a78873c): `RW=16` Retail matches `viblivion` (`MAD = 3.34`, `Vib/Retail = [0.991, 1.003, 1.001]`). *(Distinct real `Sun::Update` alpha bug tracked separately in **G-05**.)*
- ~~**R-09 (`Finding #7`): `build_shim_frame_lookup` Collapsing Multi-Frame Menu Clicks**~~ — **RESOLVED IN `viblivion-qa` (`06efdcd`)** — Verified in [Session `5069d758`](conversation://5069d758-d781-473a-8233-a1c8f4f73277); recovered `s_console_menu_race` (`V#248`, `100%` state), `s_items_use` (`V#274`, `100%` state), `s_items_use2` (`V#273`, `100%` state).
- ~~**R-10 (`P1-2b`): `--shim` UCRT `GetSystemTimePreciseAsFileTime` RNG Bypass**~~ — **RESOLVED IN `viblivion-qa` (`vib_sdl2_shim.cpp` `GetProcAddress` Hook)** — Verified in [Session `92f2a2e4`](conversation://92f2a2e4-c684-42c1-8ec8-3532dd5109ee) (`GPA=1` in `shim.log`, restored deterministic `srand(time(0))` under `--shim`).
- ~~**R-11 (`P1-2c`): `s_wave3_particles_magic_effects` `SapPump01` (`0005e0b0`) Z-Ejection Divergence (`z = 104.9 vs 0.9`)**~~ — **NON-ISSUE (x87 80-bit vs x64 SSE2 Precision Boundary)** — Audited in [Session `92f2a2e4`](conversation://92f2a2e4-c684-42c1-8ec8-3532dd5109ee): all Havok character-controller math matches `Oblivion.exe` v1.2.0416; on `main-7c96ed5` `V#287` with deterministic RNG it also landed at `z = 0.913` (matching Retail `0.905`).

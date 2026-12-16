# G-131 validation matrix: fork PR #17 (`fCellAppTime` float32 fix), 2026-12-16

## Builds

| ID | What | SHA |
|---|---|---|
| 164 | `main` | `04cedf5` |
| 175 | fork #16 (#113 + #115 + fixes) | `10386f2` |
| 179 | `main` + #17 | `3b8fd81` (fork PR #17 head, parent `04cedf5`) |
| 180 | #16 + #17 | `c4d8085` = `10386f2` + cherry-pick of `3b8fd81` (clean). Branch `test/pr16-plus-pr17` on `gnarlyman/viblivion` |

All runs use `--shim`. The `@repro` runs use `s_repro_idle_long --no-load-pause --no-retail-clock --ini "General:sHarnessConsole=0.5:repro <script>"`, with `--shim-fps` matching the script's `@fps`. Verdicts come from `Repro.log`.

## 1. A-Bomb matrix (`@repro`, 2 runs per cell)

`FAIL` means 3/6 checks: the door stays in state 2 (opening) for good. That is the freeze. `PASS` means 6/6 checks.

| Script | 164 `main` | 175 #16 | 179 main+#17 | 180 #16+#17 | Expected |
|---|---|---|---|---|---|
| 600k @240 | FAIL V#9895, V#9920 | FAIL V#9896, V#9927 | PASS V#9898, V#9934 | PASS V#9899, V#9939 | fail, fail, pass, pass |
| 600k @60 | FAIL V#9901, V#9923 | FAIL V#9904, V#9931 | PASS V#9912, V#9937 | PASS V#9918, V#9945 | fail, fail, pass, pass |
| 150k @240 | FAIL V#9894, V#9921 | PASS V#9893, V#9928 | PASS V#9897, V#9935 | PASS V#9900, V#9940 | fail only on 164 |
| 150k @60 | PASS V#9902, V#9924 | PASS V#9905, V#9932 | PASS V#9915, V#9938 | PASS V#9919, V#9947 | pass |

**All 32 runs matched the prediction.**
- **Freeze thresholds:** `main` freezes at 150k only at 240 FPS (threshold 131,072 s). #115 moves the threshold to 524,288 s at any FPS. #17 removes the freeze on both bases.
- **Scripts:**
  - `docs/repro/pr115/11_cell_apptime_abomb_600k_{240,60}fps.txt` needed no timing changes. Their `@expect` timings pass unchanged on #17 builds.
  - The 150k @60 copy is the original `origin/main:docs/repro/pr115/10_cell_apptime_abomb_door_freeze.txt` with `@fps 60`.
- **Screenshots** (`door_abomb_after_load`, 600k @240, inspected): `repro600k240_b164_V9895_after_load.png` and `repro600k240_b175_V9896_after_load.png` show the door shut and frozen. `repro600k240_b179_V9898_after_load.png` and `repro600k240_b180_V9899_after_load.png` show the door open.
- **"Timeout" status:** many runs show `timeout`. `s_repro_idle_long` idles to the harness quit timer after the script ends. Every timeout run wrote its final verdict to `Repro.log`, and no `status='running'` rows were left.

## 2. Load-time rebase check (passed on #17 builds)
- **Method:** I used the 600k script plus named shots: `rb_pre_save` just before `save abomb600_mid`, then `rb_post_load_0` (the first frame after `load`), `_1` (+0.1 s) and `_2` (+0.4 s). Scripts: `E:\ViblivionQA\scratch\g131\rebase_{60,240}.txt`.
- **#17 builds:** 179 @60 V#9929/V#9952, 179 @240 V#9930/V#9955, 180 @60 V#9933/V#9966 and 180 @240 V#9936/V#9970 all PASS.
  - The door angle after load matches the pre-save angle. `_0` is the fade-in frame.
  - The door then keeps opening a little further in each later shot. It never snaps shut, never jumps to fully open, and never freezes.
  - Shots: `rebase60_b179_V9929_*.png` and `rebase240_b180_V9936_*.png`.
- **175 control:** V#9946/V#9972 @60 and V#9948/V#9979 @240 all FAIL. The door is shut and frozen before and after load (`rebase240_b175_V9948_rb_post_load_2_frozen.png`).
- **Retail:** not checked. Retail cannot run `@repro`. A cross-engine load of a >16,384 s save was not attempted.
  - The scenario's Retail saves show Retail writes and keeps the unrebased value (641,233.5 s in `qa_end.ess`, R#9922 and R#10012).
  - Retail has no rebase code, so a reloaded high-uptime save stays frozen there.
- **Code note:**
  - #17 rebases only values of 16,384 s or more, into `64 + fmod(t, 4096)` (range [64, 4160)).
  - On an in-session load when the live timer is already 16,384 s or more, `TESSaveLoadGame::LoadGlobalData` also detaches the player and runs `ClearAllCells`. After about 4.5 h of uptime, every in-game load therefore rebuilds all cells.
  - That is not a visible problem in these runs. Load cost after long sessions was not measured.

## 3. Regression check: #16+#17 (180) vs #16 (175)

| Check | Result | Evidence |
|---|---|---|
| `s_actor_script_cmds` | **passed**: identical, 100% direct both times | V#9906 vs V#9907; V#9989 vs V#9988 |
| `s_oblivion_plane` | **passed**: better against Retail both times (+5.21 / +3.21 pp headline). Candidate scored 82.97% against Retail in both runs; the baseline scored 77.76% and 79.76% | V#9910 vs V#9911; V#9990 vs V#9991 |
| `s_door_exit` | **passed, with a small reproducible parity change**: −0.43 / −0.41 pp against Retail (direct 99.47% both times). It comes from whole-image lighting or flicker differences in the interior shots (`cmp_9995_9997/diff_f00968`–`f01323`) plus small tree differences outside. Gameplay, state and saves match (state 99.99%, save 99.99%) | V#9913 vs V#9914; V#9995 vs V#9997 |
| `9_bravil_indoor_door_swing` @240 / @60 | **passed**: 6/6 checks in all 8 runs | 175: V#9949, V#9969, V#9950, V#9971. 180: V#9957, V#9982, V#9958, V#9983 |
| `4_khajiit_dodge_and_waterjump` @240 / @60 | **passed**: 4/4 checks in all 8 runs | 175: V#9951, V#9973, V#9953, V#9974. 180: V#9964, V#9984, V#9965, V#9985 |
| `6_ragdoll_corpse_fireball_blast` @240 / @60 | **passed without the shim** on 180 (V#10029–V#10032) and 175 (V#10024, V#10028). Under the shim it is **stalled**, not hung, on every #113 build ([H-280](../H-280/README.md)): the game hangs right after `player.SelectPlayerSpell 000A97E9` on both builds. It stops at frame 1180 at 240 FPS and frame 309 at 60 FPS, in all 4 runs per build, with no verdict. #17 neither causes nor changes the hang | 175: V#9954, V#9980, V#9956, V#9981. 180: V#9967, V#9986, V#9968, V#9987 |

- **Comparison runs:** `compare-builds 175 180 --shim --weather-sync`, run twice (second with `--rerun`). Reports: `E:\ViblivionQA\scratch\g131\cb_175_180_r{1,2}.json`.
- **Verdict:** I found no functional regression from #17.
- **Likely cause of the `s_door_exit` and `s_oblivion_plane` changes:** #17 also carries the float rounding remainder at normal uptimes. `weye.ess` holds `fCellAppTime = 1030.18` s, where the float step is 1.2e-4 s. Vanilla gains or loses up to about 0.4% of each 1/60 s step, so ambient animation and light-flicker phase now drift from Retail.
  - That is a small, deterministic byte-parity change. It goes one way in one scenario and the other way in the other.
- **Not checked:** `s_*` sweeps beyond these three scenarios, and builds 164 vs 179 under compare-builds.
- **Script names:** the brief's `6_*g89*` and `4_*g93a*` match no file under `origin/main:docs/repro/pr115/`. I used the numbered scripts `6_ragdoll_corpse_fireball_blast.txt` and `4_khajiit_dodge_and_waterjump.txt`.

## 4. Scenario `s_door_abomb_freeze` (60 Hz, frame-timed, `paste`)
- **What it does:**
  - Loads `weye.ess`, runs `tai`, sets faction rank, then `coc BravilMagesGuild2ndFloor` and places the player at the door.
  - Runs `SetINI "fAnimationMult:General" 600000`, closes the console for 60 frames, reopens it and sets the value back to 1.
  - Runs `prid 0005101A` + `Activate player 1` to open the door, then a second `Activate player 1` to close it.
  - Shots: 800, 1734 (before), 1863/1893/1923 (opening), 2008 (open), 2131 (closing), 2246 (closed). Exit frame 2276.
- **Registration:** the scenario was added with `vibqa.scenarios.append_scenario`, then its own entry was updated in place: 1 entry in `scenarios/index.json`, status `unconfirmed`, `owner_note` records the expected divergence for #17.
- **Two script fixes, found while running it:**
  1. **`SetNumericINISetting` does nothing on Retail.** It is an OBSE command that is built into Viblivion only. Retail ignored it, and R#9909's door swung. The vanilla `SetINI` (`Script::SetINISettingFunction`) works on both engines.
  2. **The console pauses cell animations.** `UpdateCellAnimations` gets 0 in menu mode (`Main.cpp:3084`), so the push has to run with the console closed.
     - **Use no `--weather-sync`:** its `fw` injection after `coc` delayed later events, so they fired back to back (R#9903: the console was closed for only 6 frames, so no freeze).
     - The cell is interior, so weather does not matter. Capture and run this scenario without `--weather-sync`.
- **Results**, final script (sha `4e32db8b8d38…`), 2 runs each:

| Engine | Runs | Door | `fCellAppTime` in `qa_end.ess` |
|---|---|---|---|
| Retail | R#9922, R#10012 | frozen shut in every shot | 641,233.5 |
| 175 #16 | V#9925, V#10013 | frozen shut in every shot | 641,033.56 (no change) |
| 180 #16+#17 | V#9926, V#10014 | opens (1863–1923), is open (2008), is closing (2131) and is shut (2246) | 641,040.88 (still advancing) |

- **Shots:** `scn_retail_R9922_f2008_frozen.png`, `scn_b175_V9925_f2008_frozen.png`, `scn_b180_V9926_f1893_midswing.png`, `scn_b180_V9926_f2008_open.png`.
- **`fCellAppTime`:** read with `E:\ViblivionQA\scratch\g131\ess_celltime.py`. It is the TES-class `gameModeSeconds` float in the UESP `.ess` layout.
- **Stale runs:** the earlier Retail runs R#9903 (`--weather-sync`) and R#9909 (`SetNumericINISetting`) and V#9916/V#9917 used superseded scripts. Ignore them.
- **Expected comparisons:** 175 matches Retail on this scenario. A #17 build diverges at 1863–2131 by design.

## Limitations and surprises
- **#17 does not rebase while running.** At about 640,000 s the float step is 0.0625 s, so a #17 door moves in about 16 Hz steps until the next save and load. It still reaches the right states on time: the remainder is carried, so the average speed is correct. I did not grade how smooth the motion looks.
- **The PR115-6 ragdoll repro stalls under the shim on every #113 build.** It is a harness virtual-clock problem ([H-280](../H-280/README.md)), not a game hang, and it passes without the shim.
- **Retail repro script portability:** the 600k and 150k `@repro` scripts use `SetNumericINISetting`. That is fine on Viblivion. A Retail or vanilla-console version needs `SetINI "fAnimationMult:General" <n>`.
- **Concurrency:** I ran up to 10 of my own games while other workers ran 1–2. The host total stayed at 12 or fewer. `@repro` verdicts are deterministic state checks, and every cell repeated.

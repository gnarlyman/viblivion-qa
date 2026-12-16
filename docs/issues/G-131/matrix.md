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

## 5. Follow-up checks (2026-12-16)

Same builds: 175 = fork #16 `10386f2`, 180 = #16 + #17 `c4d8085`. Retail runs are tagged build 181. Scratch files, scripts and logs are in `E:\ViblivionQA\scratch\g131c\`. No `status='running'` rows were left, and the host stayed at 12 games or fewer.

### 5.1 PR #92 repros `6_g89` and `4_g93a`: **passed**, 180 = 175

- **Scripts:** copies of `origin/main:docs/repro/pr92/6_g89.txt` and `4_g93a.txt` are saved as `{6_g89,4_g93a}_{240,60}.txt`. The `_60` copies change only `@fps 240` to `@fps 60`.
- **Run form:** `s_repro_idle_long --shim --shim-fps <F> --no-load-pause --no-retail-clock`. `headless_active=true` in every run.
- **H-280:** neither script stalled under the shim, so no unshimmed reruns were needed.

| Script | FPS | 175 #16 | 180 #16+#17 | Measured (identical in all 4 runs) |
|---|---|---|---|---|
| `6_g89` slow creep | 60 | PASS V#10033, V#10047 | PASS V#10037, V#10054 | moved 4.9062 units (needs ≥ 4) |
| `6_g89` slow creep | 240 | PASS V#10034, V#10048 | PASS V#10039, V#10055 | moved 4.9062 units |
| `4_g93a` hover-ooze | 60 | PASS V#10035, V#10049 | PASS V#10040, V#10059 | Z = 1023.9003 (needs 1023.90 ± 0.1) |
| `4_g93a` hover-ooze | 240 | PASS V#10036, V#10050 | PASS V#10041, V#10063 | Z = 1023.9003 |

All 16 runs passed with byte-identical measured values, so #17 changes nothing here. The `timeout` status of the 240 FPS runs comes from `s_repro_idle_long` idling to the quit timer. The verdict was already in `Repro.log`.

### 5.2 Sweep of 180 vs 175 (`--shim --weather-sync`, default widths): **passed**

Both sweeps compare against the same Retail goldens: R#6011 (`s_door_exit`), R#5561 (`s_oblivion_plane`) and R#5513 (`s_actor_script_cmds`). Reports: `sweep_180.json`, `sweep_175.json`, `sweep_{180,175}_plane_r2.json`, and the direct comparison `cb_175_180_norun.json` (`compare-builds --no-run` on the first-sweep runs).

| Scenario | 180 headline (vis / state) | 175 headline (vis / state) | Δ 180−175 | Direct 175↔180 (headline / state / save) | Earlier compare-builds (§3) |
|---|---|---|---|---|---|
| `s_door_exit` | 90.60% (85.60 / 93.71) V#10065 | 90.91% (86.22 / 93.71) V#10068 | **−0.31 pp** | 97.77 / 94.84 / 99.89 | −0.43 / −0.41 pp |
| `s_oblivion_plane` run 1 | 83.53% (81.96 / 78.72) V#10066 | 79.96% (74.82 / 78.72) V#10067 | **+3.57 pp** | 91.22 / 95.37 / 99.99 (IMPROVED_VS_RETAIL), from rerun pair V#10071 vs V#10070 | +5.21 / +3.21 pp |
| `s_oblivion_plane` rerun | 82.97% (80.83 / 78.72) V#10070 | 77.76% (70.42 / 78.72) V#10071 | **+5.21 pp** | | |
| `s_actor_script_cmds` | 90.23% (94.53 / 79.9) V#10064 | 90.31% (94.68 / 79.9) V#10069 | **−0.08 pp** | 99.27 / 99.99 / 99.98 | identical, 100% direct |

- **`s_oblivion_plane`:** this was the only delta over 1 pp, so I reran it. The rerun reproduced it: +3.57 and +5.21 pp, the same range as the +5.21 / +3.21 pp in §3. 180 scores 82.97% again, exactly as in §3.
  - Both builds fail the same state hard gate (state 78.72% on both), so that failure predates #17.
- **`s_door_exit` direct state 94.84%:** this is run-to-run noise, not #17. A same-build control of 180 V#9997 vs V#10065 gives state 94.90%, while 175 V#9995 vs V#10068 gives 99.93%. The 180 run in this sweep is simply a noisier run (H-31). Its score against Retail moved only −0.31 pp, in line with §3.
- **`s_actor_script_cmds` direct 99.27%:** under 1 pp, so not rerun. The earlier 100% pair (V#9906/V#9907) cannot serve as a control: comparing old against new runs of the same build gives 19.87% with state 0, so those runs were taken under different settings or an older script.
- **Verdict:** no regression from #17. The pattern from §3 repeats: `s_oblivion_plane` is better against Retail, `s_door_exit` is slightly lower, and `s_actor_script_cmds` is flat.
- **Concurrency:** 1–2 AI play sessions were running during the sweeps, so the default width was 8.

### 5.3 Retail comparison of the #17 load rebase: **passed** for the door swing, with two parity differences

**Scenarios.** Both are registered with `vibqa.scenarios.append_scenario`. Each adds only its own entry to `scenarios/index.json` (status `unconfirmed`, `world_anchor_frame` 750). Both are run without `--weather-sync`.

- **`s_door_abomb_rebase`** (sha `46620f41…`) is the form in the brief:
  - It copies `s_door_abomb_freeze` up to the door activation, with `SetINI "fAnimationMult:General" 100000` instead of 600000.
  - It then runs console `save qa_rb` with the door mid-swing, then `load qa_rb`, takes dense shots every 6 frames from 1998 to 2136, and closes the door from the console.
  - **Name change:** the save is `qa_rb`, not `abomb_rb`. The runners keep only `qa_*.ess`, and the name was needed to read `fCellAppTime`.
- **`s_door_abomb_rebase_qs`** (sha `ef130ad4…`) is a variant I added. The console `load` holds the door in Retail (see below), so the swing could not be compared after a load. This variant does this instead:
  - console `save qa_rb` (for the timer value);
  - close the console so the door swings again;
  - **F5 quicksave at frame 1926**, mid-swing with the console closed;
  - **F9 quickload at 1940**;
  - shots every 5 frames from 1946 to 2121, then close the door.
  - **Stale runs:** R#10051, V#10052 and V#10053 used an earlier version, in which `save qa_rb` lost its first characters because the console reopened only 8 frames after it closed. Ignore them.

**`fCellAppTime`** (`ess_celltime.py`):

| Engine | Console load runs | F5/F9 runs | `qa_rb.ess` (before load) | `qa_end.ess` (after load) |
|---|---|---|---|---|
| Retail | R#10042, R#10044 | R#10057, R#10062 | 107,735.05 / 107,734.37 | 107,742.74 (F5/F9). The console-load runs wrote no `qa_end`, because the console was still open |
| 175 #16 | V#10043, V#10045 | V#10058, V#10061 | 107,701–107,703 | 107,702.9–107,709.3 (not rebased) |
| 180 #16+#17 | V#10038, V#10046 | V#10056, V#10060 | 107,701.1–107,703.3 | **1,277.0–1,278.5**, in [64, 4160). That is `64 + fmod(t, 4096)` plus about 7 s of play |

**Door swing across the F5/F9 load.** I measured the x-position (in a 640 px shot) of the door's leading edge in each shot. Both runs of each engine gave identical values.

| Frame | 1924 | 1934 | 1946 | 1976 | 1981 | 1991 | 2001 | 2011 | 2021 | 2031 | 2041 | 2051 | 2061 | 2066+ |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Retail R#10057/R#10062 | 165 | 182 | 194 | 248 | 262 | 288 | 313 | 335 | 352 | 363 | 367 | 367 | 367 | 367 (open) |
| 175 V#10058/V#10061 | 164 | 180 | 194 | 243 | 256 | 283 | 308 | 331 | 349 | 361 | 366 | 367 | 367 | 367 |
| 180 V#10056/V#10060 | 166 | 185 | loading screen | black | 183 | 206 | 232 | 260 | 288 | 315 | 337 | 355 | 365 | 367 |

Closed is 148 and fully open is 367.

- **180 continues the swing correctly.** It reappears at 183, which is the angle around the quicksave (166–185). There is no jump, no snap shut, no restart from closed and no freeze.
- **Same motion as Retail:** from the matching angle on, the curve and speed match Retail within about 2 px. Retail goes 248 → 262 → 275 → 288 → 301 → 313 → … → 367; 180 goes 246 → 260 → 274 → 288 → 302 → 315 → … → 367.
- **0.5 s behind Retail:** 180 runs about 30 frames behind, because the door does not move during its loading screen. Retail keeps it moving through a short black fade.
- **Opening and closing complete on all engines:** all three engines show the door fully open (2066–2190), mid-close (2420) and closed (2520).
- **175 matches Retail** within a few pixels in every frame.

**Two parity differences on 180.** Both happen only when the live timer is ≥ 16,384 s. They are side effects of #17's in-session load path (`LoadGlobalData` detaches the player and runs `ClearAllCells`, §2). They are not door bugs.

1. **Same-cell load shows a full loading screen on 180.**
   - Retail and 175 reload the same interior with only a black fade: frames 1951–1971 with F5/F9, and 1998–2022 with the console load.
   - 180 shows the "Loading..." screen (1946–1961 and 1998–2010), then a fade.
   - Every save/load after about 4.5 h of uptime therefore costs a visible loading screen and about 0.5 s more than vanilla.
2. **Menu state after the load differs.**
   - **Console `load`:** Retail and 175 keep the console open after "Game Loaded", so the door stays held in menu mode until the console closes. On 180 the console is closed after the load and the door resumes at once.
   - **Effect on this scenario:** the scripted console toggle at 2240 closes the console on Retail and 175 but opens it on 180. The close-door command therefore runs only on 180. On Retail and 175 it is typed into the game and casts the equipped spell (Retail/175 shot 2380).
   - **F5/F9:** 180 shows a HUD message after the load, "You can't Quickload while the game is paused." Retail and 175 do not (V#10056, frames 1981–2150).
   - **Probable cause, not verified:** F9 is read a second time during 180's longer load, while the game is paused.

**Shots** (inspected):

- [`rebase_qs_side_by_side.png`](rebase_qs_side_by_side.png): F5/F9 variant. Rows are Retail R#10057, 175 V#10058 and 180 V#10056. Columns are the pre-save shots (1924, 1934), then the shots after the load.
- [`rebase_console_side_by_side.png`](rebase_console_side_by_side.png): console-load form. Rows are Retail R#10042, 175 V#10043 and 180 V#10038.
  - Retail and 175 keep the console open, and the door holds its pre-save angle from 1888 to 2220. 180 shows a loading screen at 2004 and resumes at the same angle (2028), then opens and closes.

**Not checked:**

- Loading a high-uptime save across engines, for example a 180 save loaded in Retail.
- Loads from a different cell.
- Whether the loading screen also appears on 180 when the timer is under 16,384 s. By the code it should not, but I did not run that case.

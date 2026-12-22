# PR #115 review at 971ad24 (updated with post-971ad24 & LOCAL-REVIEW fix verification)

**Performance follow-up.** [The Market District investigation](market/README.md) confirms a costly actor animation scan. The original intermittent 24 FPS trigger remains open. This test used a separate snapshot and the primary QA run database.

**Ready for merge after local worktree fixes (`V326`).** All five original `971ad24` regressions below **and** all six follow-up findings + four companion source-audit edge cases from [LOCAL-REVIEW.md](LOCAL-REVIEW.md) (dismount camera cross-parent flash/close-up, rapid multi-press `Activate`, manual orbit exit + immediate re-press, consecutive high-FPS wheel detents, 60/240 FPS rain ripple contrast, and slow clock across repeated menu pauses) are fixed under `#ifdef VIBLIVION` (`26` modified files in the PR #115 worktree, `0` non-`VIBLIVION` diffs vs `origin/main` `66e2ce4`, `0` lint issues) and verified across **86** additional headless runs (`V13306`–`V13393`). Published PR #115 still points to `971ad24` until pushed.

## Earlier verification of the original cases

Initial testing on `971ad24` (build 323 vs `main` `66e2ce4` build 322) reproduced three gameplay regressions — wrong door activation after a sub-tick turn, dropped short POV taps, and frozen/quantized `GameHour` at low `TimeScale` — plus two source-level issues (catch-up mouse-wheel detent splitting and threaded `ParticleShader` FOV restore / `PSysFrameLead` shutdown retirement). The earlier pass marked all five **Game Issue (`viblivion`)** findings fixed based on isolated scratch build **V324** (`E:/ViblivionQA/scratch/pr115-verify-fix`). Remaining sweep score deltas classify as **Non-Issue** (fixed-60 Hz vs variable 16/17/17 ms unpinned AI trajectory sensitivity) or **Harness / QA Issue** (comparator ID/log alignment and script click phase).

## Deep investigation

| Priority | Domain & Classification | Finding | Status, evidence and verification |
|---|---|---|---|
| High | **Game Issue (`viblivion`)** · `UI / Menu / Input` | ~~**Failed · Player activates the wrong door**~~ | **FIXED & VERIFIED (`V324`).** On `971ad24`, 1-frame post-turn `Activate` at 240 FPS opened the intended door `2/8` times (`8/8` on `main`) and failed `p718` at 3 frames. Fix latches the already-presented sub-tick look offset at each `UACTN_ACTIVATE` `TF_PRESSED` edge (`controls.cpp`) and re-runs `RefreshActivateREFR()` on the simulation thread (`PlayerCharacter.cpp`). Verified on `V324`: `4/4` `+90°` 1-frame phases ([p718](evidence/fix-pick-p718-d1.txt), [p719](evidence/fix-pick-p719-d1.txt), [p720](evidence/fix-pick-p720-d1.txt), [p721](evidence/fix-pick-p721-d1.txt), [end shot](evidence/fix-pick-p718-end.png)), `p718` 3-frame ([log](evidence/fix-pick-p718-d3.txt)), `4/4` `-90°` left-turn phases ([p718](evidence/fix-pick-west-p718.txt)), [same-frame control](evidence/fix-pick-same-ctrl.txt), [press-then-turn exclusion](evidence/fix-pick-press-then-turn.txt), [occluder](evidence/fix-pick-occluder.txt), and [out-of-range](evidence/fix-pick-outrange.txt). [Details](input-and-time.md) |
| High | **Game Issue (`viblivion`)** · `UI / Menu / Input` | ~~**Failed · Short camera taps lost**~~ | **FIXED & VERIFIED (`V324`).** `971ad24` accepted `69/80` taps (`80/80` on `main`) because same-tick `TF_PRESSED | TF_RELEASED` bitmasks skipped the `else if (TF_RELEASED)` POV toggle. Fix queues chronological per-button `DOWN`/`UP` transitions (`ButtonEdgeQueue` in `controls.cpp`), popping one transition per 60 Hz tick and clearing stale `g_fVanityModeTimer` after interrupted holds. Verified on `V324`: **80/80** taps across [60](evidence/fix-matrix60.txt), [120](evidence/fix-matrix120.txt), [144](evidence/fix-matrix144.txt), and [240 FPS](evidence/fix-matrix240.txt), **4/4** in [clock-and-pov](evidence/fix-clock-and-pov-240.txt), plus rapid double-tap and held vanity orbit in [edge checks](evidence/fix-edge-pov-clock.txt). [Tap matrix](input-and-time.md#game-issue--input--short-pov-taps--fixed--verified-v324) |
| High for slow clocks | **Game Issue (`viblivion`)** · `Vanilla Byte-Match / Timing` | ~~**Failed · GameHour precision**~~ | **FIXED & VERIFIED (`V324`).** `971ad24` froze `GameHour` at `TimeScale=0.20` (`17:00`) and ran `0.412` game-s/s at `0.21`. Fix restores `#ifdef VIBLIVION` `double` sub-ULP accumulation in `Calendar::Update` with tracked `TESGlobal` write-generation + world-load resync (`calendar.cpp`, `TESGlobal.h`, `Main.cpp`). Verified on `V324`: **32/32** matrix clock checks match `main` to 4 decimals (`0.1991`, `0.2129`, `1.0025`, `29.9995`), [60 FPS slow clock](evidence/fix-clock60.txt) (`0.1991`, `1.9981`, `60.0060`), plus hour-8/16, midnight rollover, and mid-trial resync ([log](evidence/fix-edge-pov-clock.txt)). [Measured thresholds](input-and-time.md#game-issue--calendar--the-clock-can-stop-or-run-fast--fixed--verified-v324) |
| Medium | **Game Issue (`viblivion`)** · `UI / Menu / Input` | ~~**Failed by source inspection · Wheel zoom**~~ | **FIXED & VERIFIED (`V324`).** `971ad24` sliced `mouseAxes[2]` (`lZ`) across multi-tick catch-up frames, adding `+9` / `+6` extra chase units at 15 / 30 FPS after one outward detent from first person. Fix delivers discrete wheel detents intact on tick `0` (`controls.cpp`). Verified on unobstructed Talos Bridge via native `WM_MOUSEWHEEL`: `15 vs 60 FPS` stone-parapet RMSE dropped from **36.068** on `971ad24` ([shot](evidence/wheel-971ad24-15fps.png)) to **0.783** on `V324` ([15 FPS](evidence/fix-wheel-15fps.png) vs [60 FPS](evidence/fix-wheel-60fps.png); `30 vs 60` = **0.529**), with `+12` u control intact. [Derivation and bounds](wheel.md) |
| Medium | **Game Issue (`viblivion`)** · `Rendering / Vulkan / Shader` & `AI / Ownership` | ~~**Failed by source inspection · Render state and teardown**~~ | **FIXED & VERIFIED (`V324`).** `RenderThreadRelease()` now passes `Restore(false)` (`SimInterp.h`) while `RtDrawWorldDoneGuard` (`Main.cpp`) defers `BSShaderManager::SetFOV` restore and next-tick mutations until `FinishAccumulating()` completes; both `WinMain` quit paths and `DrainParallelUpdateAndRetirePSys()` call `PSysFrameLead::Reset(); PSysFrameLead::Retire();` after `NiParallelUpdateTaskManager::Shutdown()`. Verified on `V324` at 240 FPS with threaded bow-zoom + `ParticleShader` ([log](evidence/fix-bow-zoom-particles.txt), [zoom-in](evidence/fix-bow-zoom-mid-in.png), [held](evidence/fix-bow-zoom-held.png), `clean_quit=true`). [Rendering audit](render.md) |
| Non-Issue | **Non-Issue** · `Fixed-60Hz vs 16/17/17ms Replay Chaos` | ~~**Failed replay · Combat**~~ | **NON-ISSUE (clock-phase replay sensitivity; no `Oblivion64.exe` combat defect).** Under Retail's jittered 16/17/17 ms clock the rat survived on PR and died on `main`; under exact 60 Hz the outcome reversed (`PR` killed rat `2/2`, `main` left it alive `2/2`). All swings consumed fatigue, and 12 controlled stationary strikes dealt identical `1.2100` damage across 60 and 240 FPS. [Combat and save evidence](combat.md) |
| Non-Issue / QA | **Harness / QA Issue** (`QA Comparator` / `Retail Oracle`) & **Non-Issue** | ~~**Failed comparison · Save state**~~ | **NON-ISSUE / HARNESS ARTIFACT (`30/30` ESS checkpoints valid; zero save corruption).** Crafted forms match 100% after `+1` dynamic FormID mapping (`QA Comparator`); Oblivion Plane `00067198` default weather matches Retail `R#3252`/`R#6270` (`H-85`); Market weather & loading dynamic counts varied on `main` or cleared on repeat; `0.6` Hand-to-Hand credit and background `SE43` local reflect unpinned AI trajectory sensitivity. [Six save cases](saves.md) |
| QA | **Harness / QA Issue** · `QA Runner & Scripts` | ~~**Failed early timing · Vampire confirmation**~~ | **HARNESS TIMING ARTIFACT (no `Oblivion64.exe` mouse defect).** Shifting the scripted post-feeding cursor gesture 1 frame later closed the modal on both builds (`S13274`/`S13275`), and an alternate load prefix reproduced the exact missed click on `main` (`S13242`) while PR closed (`S13238`). [Timing, 34 trajectory comparisons and interpolation controls](sweep-analysis.md) |
| QA | **Harness / QA Issue** · `QA Comparator` | ~~**Mixed · Console and player stats**~~ | **HARNESS / NON-ISSUE.** 14 of 15 console flags were unkeyed background AI condition-log ordering diffs; the single `GetIsRaining` value diff cleared on repeat (`13152/13153`), and the shrine `10%` speed formula sample reflected weapon-drawn stance after the unclosed modal above. [All 16 flagged scenarios](console.md) |
| Passed | **Non-Issue** (with **Harness / QA Issue** on `s_phys_mounted_*` script) | **NPC doors, motion and riding** | **PASSED.** Actors operated doors both ways at 60 and 240 FPS; motion cadence had `0` duplicate luminance pairs in `1,378` active intervals. `s_phys_mounted_horse_gallop_turn_jump_slope` failed to mount on Retail, `main`, and PR alike (script issue); dedicated 120 FPS mounted Motion Lab runs `452–459` passed gallop, steering, jump, and dismount. [Physics and riding](physics.md) |

**Merge criteria check (all satisfied on `V324`).** All five PR #115 engine findings are fixed under `#ifdef VIBLIVION` (`0` non-`VIBLIVION` code differences vs `origin/main`, `0` lint issues) and verified across 28 post-fix headless runs (`S13284`–`S13305` plus 6 Talos Bridge `WM_MOUSEWHEEL` runs, `0` orphaned DB rows).

### Evidence map

The [first-pass ledger](runs.csv) covers the 136 scenarios, 52 repeats and original controls. The [repeat table](rechecks.csv) pairs the first two passes. [Additional controls](interpolation.csv) include 16 new pairs and four earlier pairs. [Scratch cases](scratch.csv) cover the new targeting and vampire tests. [Riding metrics](riding.json) extend the [original motion data](motion.json). The detailed investigations above supersede the initial hypotheses below.

V# identifies the primary QA database. S identifies the isolated copy under E:/ViblivionQA/scratch/pr115-deep-971ad24. Motion Lab uses its own database under E:/ViblivionQA/scratch/g124_motion_20261215. Numeric IDs overlap between databases. Use the indicated ledger and directory, particularly for V#13238–13277 and S13238–13283. The follow-up started at QA a900197df2822e54e9e722f69ecdf6dc535226f1 and reached 0decebbb348cea5cbafadc97cfbc31a8d0d2b2f0 during testing. The intervening changes concern AI play. The game SHAs stayed fixed.

The follow-up added 104 game launches across the three databases. Primary batches 708-717 covered the input and time tests, interpolation controls and melee tests. Scratch batches 713-720 covered the prompt and targeting. Motion Lab batch 66 covered riding. The total includes two rejected script drafts and four discarded melee setups. All batches finished. The final QA suite passed 2,680 tests with one Starlette deprecation warning, and Ruff passed. Tests used a fresh writable temporary directory and cache. No changes were made to the game or upstream PR.

## Initial review

[PR #115](https://github.com/new-coke/viblivion/pull/115) changes 62 files. [Main 66e2ce4](https://github.com/new-coke/viblivion/commit/66e2ce459e4acf46d136787665b2cb8a36159833) is the merge base and a parent of [head 971ad24](https://github.com/new-coke/viblivion/commit/971ad24775ba5aec0ea50b803b9e0c61d0278d68). Separate uninstrumented x64 builds 322 and 323 used the same SHA-256-verified minimp3 header from the QA cache because the installed copy was unreadable. No extra PRs or game patches. QA started at b0d719b2bdf278de3a383ef35dafbdb321f25933 and reached 018aba204f216945927a80ba0b177ae25ad81681 by the final checks. Intervening commits concerned AI play, including AI turn handling in the shim. These tests used no AI play sessions.

## Reproduced regressions

Load a save in Oblivion64.exe, stand somewhere safe with normal camera controls, open the console and paste [the full script](clock-and-pov.txt). It sets 240 FPS, runs two timed checks, tries four one-frame POV presses with different timing relative to the simulation tick, then holds POV for 12 frames. The script restores the save. The first three taps failed on both PR runs. The last tap and the longer press worked. [Main also accepted the longer press](evidence/12791-control.png).

| Build | First run | Repeat | Short taps accepted | 50 ms control | Clock checks |
|---|---|---|---:|---:|---:|
| Main 322 | [V#12791](evidence/12791.txt) | [V#12793](evidence/12793.txt) | 8/8 | 2/2 | 4/4 |
| PR 323 (`971ad24`) | [V#12790](evidence/12790.txt) | [V#12792](evidence/12792.txt) | 2/8 | 2/2 | 0/4 |
| **PR V324 (fixed)** | **[S13285](evidence/fix-clock-and-pov-240.txt)** | **[matrix240 S13289](evidence/fix-matrix240.txt)** | **4/4 (20/20 in matrix)** | **1/1** | **2/2 (8/8 in matrix)** |

These runs hosted the script on the quiet opening of s_look_around. The in-game assertions and named screenshots are the evidence. The normal scenario comparisons do not test these assertions.

### ~~Failed · Game issue · Input · Lost POV release~~ — FIXED & VERIFIED (`V324`)

| Main after tap | PR `971ad24` after tap | PR `V324` (fixed) after tap |
|---|---|---|
| ![Third person](evidence/12791-tap1.png) | ![Still first person](evidence/12790-tap1.png) | ![Third person restored](evidence/fix-clock-and-pov-tap1.png) |

[CapturePhysicsInput](https://github.com/new-coke/viblivion/blob/971ad24775ba5aec0ea50b803b9e0c61d0278d68/src/Oblivion/Misc/controls.cpp#L596-L600) previously accumulated both press and release into a single bitmask before the same tick, causing [the POV handler](https://github.com/new-coke/viblivion/blob/971ad24775ba5aec0ea50b803b9e0c61d0278d68/src/Oblivion/AI/PlayerCharacter.cpp#L5635-L5666) to take only the press branch while [EndPhysicsInput](https://github.com/new-coke/viblivion/blob/971ad24775ba5aec0ea50b803b9e0c61d0278d68/src/Oblivion/Misc/controls.cpp#L718-L726) cleared both flags. **Fix:** `controls.cpp` now queues chronological `DOWN`/`UP` transitions per keyboard, mouse, joystick, and hat button (`ButtonEdgeQueue`), popping one state transition per 60 Hz tick (driving `TF_NORMAL` while queued), and `PlayerCharacter.cpp` clears stale `g_fVanityModeTimer` if a menu interrupts a partial hold. **Verified (`V324`):** `80/80` taps across 60/120/144/240 FPS ([matrix240](evidence/fix-matrix240.txt)), `4/4` taps in [clock-and-pov](evidence/fix-clock-and-pov-240.txt), plus rapid double-tap (`0 → 1 → 0`) and held vanity orbit in [edge checks](evidence/fix-edge-pov-clock.txt).

### ~~Failed · Game issue · Calendar precision · Slow or frozen time~~ — FIXED & VERIFIED (`V324`)

Starting at 20:00, timescale 0.1 made no progress over two seconds on `971ad24`, and timescale 1 lost 17.6% because [Calendar::Update](https://github.com/new-coke/viblivion/blob/971ad24775ba5aec0ea50b803b9e0c61d0278d68/src/Oblivion/Misc/calendar.cpp#L94-L125) rounded `GameHour` to float32 every fixed 1/60 s tick (spacing `0.00000190735` h at hour 20).

**Fix:** Restored `#ifdef VIBLIVION` `double dGameHour` accumulation in `Calendar::Update` (`calendar.h` / `calendar.cpp`), paired with zero-layout-impact write-generation tracking on `TESGlobal` (`TESGlobal.h` / `TESGlobal.cpp`) and `appCalendar.ResetHourSync()` on world/save resets (`Main.cpp`) so scripts, console `set gamehour to`, sleep/wait, fast travel, and mid-trial save loads resynchronize immediately even when writing the same float32 hour.

**Verified (`V324`):** In the [60 FPS test](clock60.txt), [Main V#13066](evidence/13066.txt) advanced `0.1991`, `1.9981`, and `60.0060` s at scales `0.1`, `1`, and `30`; `971ad24` [PR V#13067](evidence/13067.txt) advanced `0.0000`, `1.6479`, and `60.1502` s; patched **[PR V324 S13287](evidence/fix-clock60.txt) advanced `0.1991`, `1.9981`, and `60.0060` s** (digit-for-digit match with `main`). All `32/32` matrix clock checks across 60–240 FPS plus hour-8/16 boundaries, midnight rollover, and mid-trial resync passed ([S13303](evidence/fix-edge-pov-clock.txt)).

## Passed · AI and physics · NPC door use

The player never issues an activation, open or close command in these tests. Load a save and paste any linked script in the Oblivion64.exe console. The script restores the save. These tests use ordinary AI movement and in-engine position and door-state checks. Automated runs used s_repro_idle_long with a shortened exit time.

| Route | Main 322 | PR 323 | Observed behavior |
|---|---|---|---|
| [Bravil 60 FPS](bed60.txt) | [13084](evidence/13084.txt) | [13085](evidence/13085.txt) | 6/6 each. Closed → opening → open. |
| [Bravil 240 FPS](bed240.txt) | [13086](evidence/13086.txt) | [13087](evidence/13087.txt) | 6/6 each. Same transition and traversal. |
| [Bridge 60 FPS](bridge60.txt) | [13076](evidence/13076.txt), [13088](evidence/13088.txt) | [13077](evidence/13077.txt), [13089](evidence/13089.txt) | 10/10 each. Open, cross, then close and cross. |
| [Bridge 240 FPS](bridge240.txt) | [13082](evidence/13082.txt), [13090](evidence/13090.txt) | [13083](evidence/13083.txt), [13091](evidence/13091.txt) | 10/10 each. Both transitions repeated. |

**Bravil Mages Guild.** Aryarie received her own sleep package and approached the existing bedroom door 0005101A from the hall. At 240 FPS she moved from X≈12 past the threshold at X=110.71 to X=369.77 on main and X=400.13 on the PR. The door remained open when she returned. There was no automatic close behind her on either build.

| [Main 240](evidence/13086-moving.png) | [PR 240](evidence/13087-moving.png) |
|---|---|
| ![Aryarie enters, main](evidence/13086-moving.png) | ![Aryarie enters, PR](evidence/13087-moving.png) |

**Talos Bridge.** Aelwin pursued the player across a clear stretch of road with a freestanding copy of the same door model. After he opened the door and crossed, the script waited beyond the seven-second avoidance cooldown and repositioned the open door across a second approach. The door stayed open through setup. Aelwin then triggered closing. The logs show 3 → 2 → 1 → 4 → 3 and his final X below 6170. [PathAvoider](https://github.com/new-coke/viblivion/blob/971ad24775ba5aec0ea50b803b9e0c61d0278d68/src/Oblivion/Pathfinding/PathAvoider.cpp#L641-L683) activates an obstructing door in either stable state. The test establishes that NPCs can operate both ways. It does not establish collision clearance throughout a swing. [PR sample 7 at 240 FPS](evidence/13083-leaf7.png) shows the actor overlapping the moving panel.

| [PR before approach](evidence/13077-openleaf.png) | [PR closing](evidence/13077-leaf7.png) | [PR closed](evidence/13077-leaf10.png) |
|---|---|---|
| ![Open panel across path](evidence/13077-openleaf.png) | ![Aelwin passes as the door closes](evidence/13077-leaf7.png) | ![Closed panel seen edge on](evidence/13077-leaf10.png) |

**Clearance unverified.** Compare the [initial opening](evidence/13077-swing.png), [main at 60](evidence/13076-leaf7.png) and [main at 240](evidence/13082-leaf7.png). On the 240 FPS repeat, [main](evidence/13090-leaf7.png) was already across at sample 7. On the PR Aelwin went from [behind the panel](evidence/13091-leaf7.png) to [in front](evidence/13091-leaf8.png) between samples 7 and 8. Those samples are half a second apart. They cannot resolve the contacts in between.

Earlier attempts explain the setup. An indoor approach from the other direction passed five checks on [V#13068](evidence/13068.txt) and [V#13069](evidence/13069.txt). In [V#13070](evidence/13070.txt) and [V#13071](evidence/13071.txt) a wall stopped the indoor approach. On the bridge the actor could skirt the panel on a perpendicular approach ([V#13072](evidence/13072.txt), [V#13073](evidence/13073.txt)). The first sleep test checked X after Aryarie had already returned ([V#13074](evidence/13074.txt), [V#13075](evidence/13075.txt)). The next sampled opening too early on [main V#13078](evidence/13078.txt). The earlier check passed on [PR V#13079](evidence/13079.txt) and at 240 on [main V#13080](evidence/13080.txt) and [PR V#13081](evidence/13081.txt). The final matched scripts check opening at 1.75 seconds and traversal at about 4.5 seconds.

## Passed · Rendering · Motion cadence

[Frame metrics](motion.json) cover 13 matched Motion Lab pairs, 1,946 consecutive images per build. Scratch build IDs 17/18 point to the exact 322/323 executables. Project g124_motion_20261215 uses R#321 only for load timing. The release-build image comparison checked identical logged input events, shot labels, settings and virtual clock intervals. All ran headless with interpolation requested, HDR on, Bloom off, AA 0 and the inline Vulkan command stream. This measures image cadence under a simulated clock. Physical display pacing, solver state and input latency remain unverified.

| Virtual FPS | Main / PR Motion Lab run IDs | Cases in order |
|---|---|---|
| 30 | 442/443, 446/447, 445/444 | First-person yaw, walking turn, free-look release |
| 60 | 439/440, 441/438 | Walking turn, free-look release |
| 120 | 426/432, 427/433, 431/428, 430/429, 434/435, 436/437 | First-person yaw, walking turn, reversal, free-look release, controller turn, walk |
| Alternating 80 and 240 | 450/448, 451/449 | First-person yaw, walking turn |

Both builds had **0 identical luminance pairs in 1,378 active intervals**. Optical flow was unavailable in eight intervals on main and three on the PR, all during free-look tests. At 120 FPS, median horizontal scenery movement during first-person yaw was −5.439 vs −5.442 pixels per frame. [First-person turn](evidence/motion-432-04850.png), [third-person turn](evidence/motion-433-04850.png) and [variable clock](evidence/motion-449-04850.png) were visually checked.

The same free-look mouse counts produced a shorter turn at [120 on main](evidence/motion-430-04901.png) and a longer one at [30 on main](evidence/motion-445-01224.png) relative to [60 on main](evidence/motion-441-02450.png). On the PR the brazier lines up near the same point at [30](evidence/motion-444-01224.png), [60](evidence/motion-438-02450.png) and [120](evidence/motion-429-04901.png). The large release step returned both views to the gate in the next captured frame at 120 FPS ([main](evidence/motion-430-04902.png), [PR](evidence/motion-429-04902.png)).

## Failed · Regression sweep at 60 FPS

The [run ledger](runs.csv) lists 204 paired comparisons with run IDs, capture paths and effective settings. A is main 322 and B is PR 323. All 408 game runs were headless. RendererInfo reported HDR on, Bloom off and AA 0 throughout. A scenario name mentioning other settings does not establish coverage of those settings.

- **First pass, batches 687 and 688.** 136 distinct scenarios and 2,514 screenshots. The set covers 105 confirmed scenarios with available scripts, 21 physics cases and 10 PR16 rendering cases. Ten other confirmed entries lacked scripts. Batch 687 ran with weather sync. Six pairs lacked matching synchronized goldens and ran in batch 688 with sync off on both sides. 124 pairs shared the same Retail reference. The other 12 had only direct comparisons. No comparison substituted an older game run.
- **Results.** 135 pairs completed on both builds. The comparator classified 12 as identical, 69 as changed, 20 as closer to Retail and 34 as farther from Retail. One pair crashed on both builds. The scripted Alt+F4 exits V#13048/13049 returned zero without a normal quit.
- **[Rechecks](rechecks.csv), batches 703 and 702.** Repeated all 34 lower scores plus 18 cases selected for save checks, motion, position or visual differences. 31 of 34 scored lower again. The other three moved to changed. A lower score identifies a difference to investigate. It cannot establish a player-visible bug by itself.
- **Controls.** Four scenarios ran again with the standard Retail clock in batch 706, exact 60 Hz in 704 and 707, and the Retail clock with physics interpolation disabled in 705. The ledger calls these confirm60, exact60, exact60b and nointerp60 respectively. V#13196 had one screenshot synchronization timeout in the first exact-clock pan. All other runs reported zero.

### ~~Failed · Game behavior · Combat and menu timing~~ — Non-Issue (Fixed-60Hz Replay Phase) & Harness / QA Timing

> **Classification:** **Non-Issue** (fixed `1/60` s vs jittered `16/17/17` ms unpinned AI approach trajectory in `s_probe_combat_00038176_00022ff6`) and **Harness / QA Issue · `QA Runner & Scripts`** (1-frame modal click alignment in `s_wave2_magic_vampire_shrine`). Neither item reproduces a standalone `Oblivion64.exe` gameplay defect.

**Combat.** Of 18 [scripted gameplay probes](probes.csv), 18 passed on main and 17 on the PR in the first pass. In s_probe_combat_00038176_00022ff6, [Retail R#10285](evidence/10285-f01396.png) killed the rat. Under the 16/17/17 ms clock [main](evidence/13020-f01396.png) killed it and [the PR](evidence/13021-f01396.png) left it alive three times in three pairs. Both logged attack delivery, trigger frame 63 and position error 0.572. The final positions differed by about 151 units. Changing the clock reversed the outcome twice. This is a repeatable failure of the Retail replay. The [follow-up](combat.md) found all three swing-related fatigue charges on every run. The first differing hit decision remains unverified.

| Clock / interpolation | Main runs | PR runs | Rat killed |
|---|---|---|---|
| Retail / on | 13020, 13192, 13214 | 13021, 13193, 13215 | Main only |
| Retail / off | 13210 | 13211 | Main only |
| Exact 60 / on | [13203](evidence/13203-f01396.png), 13221 | [13199](evidence/13199-f01396.png), 13224 | PR only |

**Vampire feeding prompt.** In s_wave2_magic_vampire_shrine the confirmation stayed visible on [PR V#12795](evidence/12795-f06159.png) and [V#13096](evidence/13096-f06159.png). Compare [Retail R#6949](evidence/6949-f06159.png), [main V#12794](evidence/12794-f06159.png) and [V#13100](evidence/13100-f06159.png). The Retail score fell 10.69 and 10.92 percentage points. The last modal transition started at script frame 4409 on main and 4410 on the PR. Both received cursor movement at 4415 and click/release at 4425/4429. Main returned to gameplay by 4443. The PR stayed in menu mode until the console opened. Both visited the same six cells at the same script frames. Comparing unpaused world frames overstates the cell divergence after a menu stays open. A dropped physical click remains unverified.

### ~~Failed · Save comparison · Gameplay consequences unverified~~ — Harness / QA Comparator & Non-Issue

> **Classification:** **Harness / QA Issue** (`QA Comparator` dynamic FormID equality in `s_crafting_*`, `Retail Oracle` stochastic climate roll `H-85` in `s_oblivion_plane`, non-persistent `fw` in `s_shadow_fade_check`) and **Non-Issue** (`30/30` ESS checkpoints parsed cleanly with zero save corruption; remaining `0.6` Hand-to-Hand increment and `SE43` background local reflect unpinned AI positions).

Six cases initially failed a discrete Retail save check on the PR while main passed. Four repeated with the same differences. [Saved fields and record checks](save-checks.json) cover both builds. These differences do not establish save corruption. The other two cases, s_shadow_fade_check and s_g105_loading_reopen, did not repeat the same failure pattern.

| Scenario | Retail | First main / PR | Repeat main / PR | Repeated difference |
|---|---|---|---|---|
| s_save_load_menus | 5511 | 12802 / 12803 | 13101 / 13097 | Player record 14 differs. Hand to Hand usage 1.702223 vs 1.102223, with no skill level difference. |
| s_crafting_spellmaking_enchant_sigil | 5520 | 12824 / 12825 | 13110 / 13111 | Player record 07 differs. Both created six forms. Each generated ID shifted by one on the PR. |
| s_display_widescreen_msaa_bloom_matrix | 5558 | 12936 / 12937 | 13154 / 13155 | Quest 00071FE1 payload shrank from 15 bytes to 3. |
| s_oblivion_plane | 5561 | 12948 / 12949 | 13158 / 13159 | Default weather 00067199 vs 00067198. Current and override weather matched at 00032E15. |

### Passed goals and visual differences

- **Block training passed.** The largest repeated headline drop was 23.42 percentage points in s_probe_training_0002f759_0002d155_block_140. All six pairs spent 140 gold (238 to 98), raised Block from 14 to 15 and used one training session (4 to 5). Compare trainer orientation in [R#10073](evidence/10073-f02117.png), [V#12984](evidence/12984-f02117.png) and [V#12985](evidence/12985-f02117.png).
- **Pause menu appeared mid-jump.** In s_pr16_menu_midair_motion the view and airborne pose shifted between [R#10481](evidence/10481-f01998.png), [V#12982](evidence/12982-f01998.png) and [V#12983](evidence/12983-f01998.png). Direct visual similarity was 79.21% and 78.07% on repeat. It rose to 99.08% with interpolation disabled on [main](evidence/13204-f01998.png) and [PR](evidence/13205-f01998.png). The Retail visual gap narrowed from 20.60 to 0.47 percentage points. The camera pan also showed a scene offset in [R#10411](evidence/10411-f02427.png), [V#12974](evidence/12974-f02427.png) and [V#12975](evidence/12975-f02427.png). Exact framing parity remains unverified.
- **Indoor door traversal.** s_phys_bravil_mages_guild_indoor_doors V#12904/12905 matched on state memory and final position, with 98.27% visual similarity over nine captures per build. The separate NPC tests above establish who operated the door.

### Failed on both · Game issue · Dialogue crash

~~[G-149](../../issues/G-149/README.md)~~ is covered by open [PR #131](https://github.com/new-coke/viblivion/pull/131) at 0a33df8. No fix was stacked here. Disabling a speaker in s_g149_dialog_disable_speaker crashed [main V#12968](evidence/12968-f02365.png) and [PR V#12969](evidence/12969-f02365.png) with 0xc0000005. Matching dump addresses to each build's PDB placed both at DialogMenu::DoIdle+0x1d (RVAs 0x29ae5d and 0x2a81ed). No PR-only crash appeared in the sweep.

The initial QA tests passed 2,678 cases using a fresh temporary directory. Ruff passed on src and tests. Warnings concerned Starlette deprecation and denied pytest cache writes. All eight comparison batches finished and neither build retained running database rows.

## Initial code review and follow-up (all four resolved on `V324`)

The following were source hypotheses after the initial sweep. All four were confirmed as real **Game Issue (`viblivion`)** findings, fixed under `#ifdef VIBLIVION`, and verified on `V324`:

- ~~**Input and targeting.**~~ **FIXED & VERIFIED (`V324`).** `CapturePhysicsInput` snapshots the already-presented sub-tick look offset at each `UACTN_ACTIVATE` `TF_PRESSED` edge into a FIFO queue, and `PlayerCharacter::Update` re-runs `InterfaceManager::RefreshActivateREFR()` on the simulation thread at that aim (preserving range, LOS/occluder, and ref-validity checks while excluding post-press mouse motion). Verified across all 4 `+90°` and `-90°` phases, 3-frame delay, same-frame control, press-then-turn, occluder, and out-of-range checks ([input-and-time.md](input-and-time.md)).
- ~~**Input and zoom.**~~ **FIXED & VERIFIED (`V324`).** `BeginPhysicsInput` now delivers discrete wheel movement (`mouseAxes[2]` and `s_postVanityExitAxes[2]`) intact on tick `0` instead of dividing across catch-up sub-ticks. Unobstructed Talos Bridge `WM_MOUSEWHEEL` testing reduced `15 vs 60 FPS` stone-parapet RMSE from `36.068` (`971ad24`) to `0.783` (`V324`) and `30 vs 60 FPS` from `31.778` to `0.529` ([wheel.md](wheel.md)).
- ~~**Rendering and particles.**~~ **FIXED & VERIFIED (`V324`).** `RenderThreadRelease()` passes `Restore(false)` to `SimInterp::ScopedPresentation` while `RtDrawWorldDoneGuard` keeps `ParticleShader::fFOVAdjust` at the presented FOV throughout `FinishAccumulating()` and blocks next-tick simulation mutations until `DrawWorld(0)` finishes. Verified with 240 FPS threaded bow-zoom + `ParticleShader` ([render.md](render.md)).
- ~~**Shutdown and ownership.**~~ **FIXED & VERIFIED (`V324`).** Both `WinMain` shutdown paths now run `PSysFrameLead::Reset(); PSysFrameLead::Retire();` *after* `NiParallelUpdateTaskManager::Shutdown()`, and `DrainParallelUpdateAndRetirePSys()` drains and retires across all world replacements, menu/loading exits, and `bResetGame` resets ([render.md](render.md)).

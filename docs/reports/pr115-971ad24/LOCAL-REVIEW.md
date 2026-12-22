# PR #115 local verification (updated with V325 / V326 fix verification)

**Ready for merge after local worktree fixes (`V326`).** All six reproducible findings from the `dde3bf07` local review — dismount camera cross-parent flash/close-up, rapid multi-press `Activate` targeting, manual vanity orbit exit + immediate re-press turn loss, rapid consecutive wheel detents, 60/240 FPS rain ripple contrast, and slow-clock precision across repeated menu pauses — plus the four companion source-audit edge cases (`refit-input.md`, `refit-render.md`, `refit-time.md`) are fixed under `#ifdef VIBLIVION` (`26` modified files over `971ad24`, `0` non-`VIBLIVION` diffs vs `origin/main` `66e2ce4`, `0` lint issues) and verified across **86** headless runs (`V13306`–`V13393` in `E:/ViblivionQA/scratch/pr115-verify-fix`). Published PR #115 still points to `971ad24` until pushed.

| Priority | Domain & Classification | Check | Status & verification (`V325` / `V326`) |
|---|---|---|---|
| High | **Game Issue (`viblivion`)** · `Camera / SimInterp` | ~~[Dismount](#failed--game-issue--dismount-camera--fixed--verified-v325--v326)~~ | **FIXED & VERIFIED (`V325`/`V326`).** Rejects cross-parent pose blends (`rootParent`) and reseeds `kRenderCam` on mount/dismount parent changes (`SimInterp.h`). Zero bridge-loss/forest frames across all `87` exit captures at [60](refit/V13307-exit3.png), [120](refit/V13390-exit7.png), and [240 FPS](refit/V13310-exit16.png). |
| High | **Game Issue (`viblivion`)** · `UI / Menu / Input` | ~~[Two rapid activations](#failed--game-issue--input-and-targeting--fixed--verified-v325--v326)~~ | **FIXED & VERIFIED (`V325`/`V326`).** Binds per-edge absolute `PhysicsActivateAim` inside `ButtonEdgeQueue` (`controls.h`/`.cpp`) and unconditionally restores `RefreshActivateREFR()` (`PlayerCharacter.cpp`). `23/23` runs pass (`4/4` `clear718..721` [end](refit/V13391-end.png) / [south closed](refit/V13391-south.png), `both`, `both2`, `4/4` `third718..721`, [mixed device](refit/V13323.txt), [cancel](refit/V13324.txt)). |
| Medium | **Game Issue (`viblivion`)** · `Camera / Input` | ~~[Orbit exit](#failed--game-issue--camera-and-input--fixed--verified-v325--v326)~~ | **FIXED & VERIFIED (`V325`/`V326`).** Keeps `s_vanityExitLatched` active across raw POV re-presses until simulation consumes the queued release (`controls.cpp`). `6/6` runs (`4/4` phases `718..721` + controls) finish at `34.3775° ± 0.2°` in third person ([V13392](refit/V13392-end.png)). |
| Medium | **Game Issue (`viblivion`)** · `Camera / Input` | ~~[Wheel order](#failed--game-issue--rapid-wheel-input--fixed--verified-v326)~~ | **FIXED & VERIFIED (`V326`).** Replaces scalar wheel summing with a 16-entry per-poll `WheelAxisQueue` popped 1 sample per 60 Hz tick (`controls.cpp`). `13/13` runs pass: `5/5` `Out, Out` phases (`1.765`–`1.781` two-notch RMSE, [V13377](refit/V13377-wheel1.png)), `5/5` `Out, In` phases stay third person ([V13382](refit/V13382-wheel1.png)), `15/30/60` single detent `0.142`–`0.199` RMSE. |
| Medium | **Game Issue (`viblivion`)** · `Rendering / WaterShader` | ~~[Rain ripples](#failed--game-rendering--rain-ripples--fixed--verified-v326)~~ | **FIXED & VERIFIED (`V326`).** Unblended 60 Hz 2-pass rain step + unconditional `SetupTexRatioForFilter()` before `uiMode = 5` (`WaterShaderDisplacement.h`/`.cpp`). `G-142` contrast: **3.012** / **3.029** at 60 FPS ([V13373](refit/V13373-hover_0.png)), **2.975** interp-off, **3.167** at 240 FPS ([V13374](refit/V13374-hover_0.png)) (all `>= 2.4`). |
| Low | **Game Issue (`viblivion`)** · `Calendar / Timing` | ~~[Clock after repeated pauses](#failed--game-timing--slow-clock-across-pauses--fixed--verified-v325--v326)~~ | **FIXED & VERIFIED (`V325`/`V326`).** Preserves `Calendar::dGameHour` across ordinary menu exits (`Main.cpp` only calls `ResetHourSync()` on world replace / reset). `6/6` pause-cadence runs match `main` to 4 decimals (`0.5974` in [V13393](refit/V13393.txt), `0.3983` in [V13361](refit/V13361.txt), `179.9973` at scale 30). |

[Passed controls and autonomous doors](#confirmed-fixes-and-other-controls) · [Motion measurements](#passed--motion-cadence-at-120-fps) · [Rendering limits](#rendering-and-shutdown)

## What was tested

- [Main](https://github.com/new-coke/viblivion/commit/66e2ce459e4acf46d136787665b2cb8a36159833) was build 322. [Published #115](https://github.com/new-coke/viblivion/pull/115) at `971ad24775ba5aec0ea50b803b9e0c61d0278d68` was build 323. The local candidate was built separately from all 25 changed files over that head. [Snapshot identity](refit/pin.json) records the binary diff SHA-256, tree and local QA commit `dde3bf07e73f1a0ab14d153a6dd173d4500f8089`. The published PR does not include those edits.
- Build 324 in this report means the pinned candidate. An earlier private database also calls its patched build 324. I used its scenarios as inputs and kept its results separate. The earlier [136-scenario sweep](runs.csv) applies to 323. Only the [new ledger](refit/runs.csv) measures this local snapshot.
- V means the primary QA database. L means `E:/ViblivionQA/scratch/pr115-local-dde3bf07`. M means `E:/ViblivionQA/scratch/pr115-motion-dde3bf07` where 17 and 19 point to the same 322 and 324 binaries. Numeric run IDs overlap. Each run has its own artifact directory. QA started at `76f5b0712419141d0450ffcbbcc351dd5bbc1702` and advanced to `e1e285e5da7a3012e42766d0e292d02077c8ea0a` during testing. The intervening commits changed AI-session reporting and tests outside these game comparisons. The [input schedules](refit/events.json) use world-relative render frames. The in-engine logs include the actual delivered events at the end.
- Test rates are virtual. All paired inputs used the same proxy on both sides. The [wheel-only change](refit/wheel-shim.diff) injects an SDL wheel event into a scratch QA proxy. No game instrumentation was added. For in-engine scripts the runner skips its automatic weather pins. Exterior tests apply weather in the script. Verdicts come from the script assertions, measured state and captured images. A clean exit alone cannot validate those outcomes.

## ~~Failed · Game issue · Input and targeting~~ — FIXED & VERIFIED (V325 / V326)

**High impact under rapid input.** At 240 FPS, press Activate on the first door, release and turn right by 89.9544° on the next frame, then press again one or two frames later. Both doors should open. Main did so in all four trials. The local build took the player through the Weye exit behind them in all four. The second press came 8.33 or 12.50 ms after the first. Delaying either part of the sequence fixed the result.

| Sequence | Main | Local |
|---|---|---|
| Press 718, turn 719, press 720 | [L13287](refit/L13287.txt), [L13332](refit/L13332.txt) | [L13291](refit/L13291.txt), [L13334](refit/L13334.txt) |
| Same with second press 721 | [L13285](refit/L13285.txt), [L13333](refit/L13333.txt) | [L13288](refit/L13288.txt), [L13337](refit/L13337.txt) |
| Second press 735 | L13318, L13346 | [L13319](refit/L13319.txt), L13347 passed |
| First press 702 | L13328, L13360 | [L13329](refit/L13329.txt), L13361 passed |

| Local at turn | Main result | Local result |
|---|---|---|
| ![Second door under the reticle](refit/L13291-turn3.png) | ![East door open](refit/L13287-end.png) | ![Outside in Weye](refit/L13291-end.png) |

In [L13291](refit/trace.csv) the committed heading was 1.57 radians on frame 721. The cell changed from `000313B2` to `00007BC4` at frame 733. The first door was still opening when the interior stopped updating. The east door stayed closed. Adding a third prop 100 units behind the original spawn left the actual exit in front of that prop, visible in the [reverse view](refit/L13362-south.png). The same failure occurred in three of four phases, L13363, L13365 and L13369.

**Decisive control.** Moving away from the real exit and placing [three identical doors](refit/clear718.txt) isolated the hit. Main opened north and east in 4/4 phases. The local build opened north and **south** in 3/4 phases, including [L13388](refit/L13388.txt) and its exact repeat [L13393](refit/L13393.txt), while still reporting 89.9544°. East remained shut. [L13389](refit/L13389.txt) passed at frame 720 and [L13391](refit/L13391.txt) passed with the first press moved earlier.

| View | Main L13382 | Local L13388 |
|---|---|---|
| East at end of input | ![Open east](refit/L13382-end.png) | ![Closed east](refit/L13388-end.png) |
| South after the script looks back | ![Closed south](refit/L13382-south.png) | ![Open south](refit/L13388-south.png) |

**Cause.** `src/Oblivion/Misc/controls.cpp:493–503,733–768,886–922` queues a relative look offset separately from button transitions. A press, release and press drain on successive ticks. By the second press, the earlier tick has already committed the turn. `src/Oblivion/AI/PlayerCharacter.cpp:5681–5721` adds that saved turn to the later tick's starting heading, picking roughly 180° instead of 90°. Preserve the displayed direction with its exact input edge, or rebase it when look is committed. Check both the target and the restored HUD pick.

**Standalone failure setup in Oblivion64.exe.** In a level open area, paste [the two-door setup](refit/both.txt) into the console. When the doors settle, tap Activate, flick right by a quarter turn as you release it, and immediately tap again on the second door. On failure the second door stays closed or an object behind you activates. The exact frame spacing is hard to hit by hand. The script sets up and checks the scene. It does not generate the mouse movement.

**Fix & verification (`V325` / `V326`).** `controls.h` / `controls.cpp` now records an absolute `PhysicsActivateAim` (`baseMobileHeading`, `baseTotalHeading`, `basePitch`, `lookYaw`, `lookPitch`) directly inside each `ButtonEdgeQueue` transition slot (`aims[8]`) and wheel-button FIFO entry, selecting the earliest active `TF_PRESSED` sequence per tick. `PlayerCharacter.cpp` evaluates the press-time aim directly without double-adding prior committed turns and unconditionally runs a post-restore `RefreshActivateREFR()` whenever a temporary repick occurs. Verified across **23/23** runs (`V13306`, `V13313`–`V13333`, [V13391](refit/V13391.txt)): all 4 `clear718..721` phases open North and East while keeping South shut ([east open](refit/V13391-end.png), [south closed](refit/V13391-south.png)), `both`, `both2`, `4/4` `third718..721`, simultaneous keyboard+mouse [mixed binding](refit/V13323.txt), cancelling press-frame turn ([V13324](refit/V13324.txt)), and all 9 single-press controls pass.

## ~~Failed · Game issue · Camera and input~~ — FIXED & VERIFIED (V325 / V326)

**Medium.** Hold POV until free orbit starts. Release it, turn on the next frame, and press it again one frame later. A 300-count horizontal movement gave 34.3775° on main and 0° locally. Both finished in third person. The failure repeated at release frame 718 and also occurred at 719. Phases 720 and 721 passed. Removing the second press or delaying it to 736 restored all 34.3775° in both trials.

| Case | Main | Local |
|---|---|---|
| Release 718 | [L13322](refit/L13322.txt), L13348 | [L13323](refit/L13323.txt), [L13349](refit/L13349.txt) failed |
| Release 719, 720, 721 | L13350, L13352, L13354 | [L13351](refit/L13351.txt) failed, L13353 and L13355 passed |
| Late or absent re-press | L13324, L13326, L13356, L13358 | [L13325](refit/L13325.txt), L13327, L13357, L13359 passed |

| Orbit held | Main after turn | Local after turn |
|---|---|---|
| ![Starting view](refit/L13323-held.png) | ![Turn toward hearth](refit/L13322-end.png) | ![Still facing wall](refit/L13323-end.png) |

`controls.cpp:769–800` sees the new raw press and moves the post-release axes back into orbit. `PlayerCharacter.cpp:5097–5125` consumes that motion while processing the older queued release. Keep motion on the correct side of the release until the simulation consumes it. [Detailed input review](refit-input.md) also identifies unverified risks involving mixed bindings and cached reticle state.

**Standalone failure setup in Oblivion64.exe.** Paste [the orbit setup](refit/orbit.txt) indoors. After about 0.7 seconds hold POV until orbiting, then release, flick right and immediately tap POV again. The player remains on the original heading despite the turn. Use the logged heading for a manual attempt. The numeric expectation assumes the measured 300-count input.

**Fix & verification (`V325` / `V326`).** Once `s_vanityExitLatched` is armed by a POV release during manual vanity mode, `CapturePhysicsInput` (`controls.cpp`) keeps post-release look and wheel routed to the post-vanity accumulators even if POV is re-pressed on a later render poll before the queued release tick executes, clearing the latch in `EndPhysicsInput` only after simulation leaves manual vanity (or no queued release remains). Verified across **6/6** runs (`V13334`–`V13339`, [V13392](refit/V13392.txt)): all 4 release phases (`718..721`) and both controls finish in third person at `34.3775°` ([end view](refit/V13392-end.png)).

## ~~Failed · Game issue · Dismount camera~~ — FIXED & VERIFIED (V325 / V326)

**High.** In third person at 120 FPS the camera briefly loses the entire bridge as the rider finishes stepping off. On consecutive local frames it shows a wall of stretched color, then trees and ground, then the rider's head in profile. Main keeps the rider and horse in view. The earlier mounted test checked the rider's position and the absence of duplicated frames. Both passed even while the camera failed.

| Local M463 before | First bad frame | Following frame | Third frame |
|---|---|---|---|
| ![5280](refit/M463-5280.png) | ![5281](refit/M463-5281.png) | ![5282](refit/M463-5282.png) | ![5283](refit/M463-5283.png) |

- The [main landing frame M462](refit/M462-5278.png) shows normal placement. At local frame 5281 the [recorded position](refit/dismount.csv) moved about 69 units sideways to X 6184.89, Y 63469.38, still on the bridge. The player never traveled into the woods. The published head had the [same flash](refit/M454-5089.png), [trees](refit/M454-5090.png) and [close-up](refit/M454-5091.png) in the earlier M454 recording under `g124_motion_20261215`.
- Removing later console inputs and extending the original recording repeated the problem on the [same frame in M483](refit/M483-5281.png), with a [normal main control](refit/M482-5281.png). The [camera remained too close](refit/M483-5333.png) 0.43 seconds later and [returned behind the player](refit/M483-5417.png) by 1.13 seconds. The [later view](refit/M483-5555.png) was normal. Advancing the dismount by 12 frames moved the flash [exactly 12 frames earlier](refit/M481-5269.png). This rules out the following console interaction as the trigger.
- Shortening the forward movement by 12 frames reproduced [the flash in M485](refit/M485-5281.png). Adding a turn later in the recovery also [reproduced it in M487](refit/M487-5281.png). Controls M484 and M486 used the same inputs. The starting horse headings differed by about 3° between builds. This limits direct path comparisons.

**Likely cause.** `Character.cpp:624–654` reattaches the rider to the cell when the mount is cleared. `SimInterp.h:1788–1860` matches the actor and root, checks for a world jump over 512 units, then blends local transforms using the current parent. A small world-space displacement can cross between two completely different parent coordinate systems. The third-person camera tracks that interpolated root at `SimInterp.h:2114–2133` and retains chase history at lines 2265–2309. This explains how a short bad sample can cause a longer camera swing. The captures establish the symptom. Exact intermediate matrices were not logged. Reject blends across a parent change and reseed the chase camera on the same boundary. Test both mounting and dismounting.

**Standalone failure setup in Oblivion64.exe.** Paste [this 120 FPS script](refit/landing120_1.txt) into the console from an ordinary save. The player mounts, advances, stops and dismounts automatically. Watch the end of the step off the horse. The bridge vanishes and the view swings to face the rider. The numerical assertions verify positioning and dismount only. Inspect the named screenshots to judge the camera.

| Rate | Main with interpolation | Local with interpolation | Local without interpolation |
|---|---|---|---|
| [60](refit/landing60_1.txt) | [L13459](refit/L13459-exit3.png) | [L13462 flash](refit/L13462-exit3.png) | [L13457](refit/L13457-exit3.png) |
| [120](refit/landing120_1.txt) | [L13455](refit/L13455-exit7.png) | [L13453 flash](refit/L13453-exit7.png) | [L13454](refit/L13454-exit7.png) |
| [240](refit/landing240_1.txt) | [L13466](refit/L13466-exit16.png) | [L13465 flash](refit/L13465-exit16.png), [trees](refit/L13465-exit17.png) | [L13467](refit/L13467-exit16.png) |

All 12 corrected runs passed the placement and landing checks. **Harness / QA issue, rejected setup.** L13402–13413 originally checked displacement along Y. The direct mount faced 180°, making the step lateral along X. Those placement verdicts were discarded. The revised script checks X and starts recording earlier. [L13453](refit/L13453.txt) measured 68.98 units of actual lateral movement.

**Fix & verification (`V325` / `V326`).** `SimInterp.h` now stores `rootParent` on every `EntityPose` and snaps `fUseAlpha = 1.0f` whenever `prev.rootParent != curr.rootParent` or differs from `apRoot->GetParent()`, preventing saddle-local `(0,0,0)` from blending with cell-local `(6184.89, 63469.38, 1023.10)` when `Character::SetHorse(0)` reattaches the rider to the cell quad. `CameraPose` and `RenderThirdPersonState` also track `thirdPersonParent` and `horsePtr`, disabling cross-transition camera lerp and reseeding `kRenderCam` from simulation `chaseCamPos` / `chaseDistance` on both mount and dismount. Verified at [60 FPS](refit/V13307.txt) ([exit3](refit/V13307-exit3.png)), [120 FPS](refit/V13390.txt) ([exit7](refit/V13390-exit7.png)), and [240 FPS](refit/V13310.txt) ([exit16](refit/V13310-exit16.png), [exit17](refit/V13310-exit17.png)): all `87` captured dismount frames keep Talos Bridge continuously in view (max phase-aligned RMSE vs `main`: `24.152` @ 60, `15.584` @ 120, `22.376` @ 240; `Repro_after.png` RMSE vs `main`: `12.210` @ 60, `12.282` @ 120).

## ~~Failed · Game issue · Rapid wheel input~~ — FIXED & VERIFIED (V326)

**Medium.** Two wheel events on consecutive render frames can lose the second zoom step or produce the wrong view. Starting in first person at 240 FPS, frames 958 and 959 gave these results.

| Wheel events | Main | Local |
|---|---|---|
| Out, out | [L13378](refit/L13378.txt) [two-notch view](refit/L13378-wheel1.png) | [L13380](refit/L13380.txt) [one-notch view](refit/L13380-wheel1.png) |
| Out, in | [L13381](refit/L13381.txt) third person | [L13379](refit/L13379.txt) first person |

| Main after out, in | Local after out, in |
|---|---|
| ![Third person](refit/L13381-wheel1.png) | ![First person](refit/L13379-wheel1.png) |

The two outward events looked like a pass if judged only by `IsThirdPerson`. At the first capture the local bridge crop differed from the single-notch reference by 0.241 RGB levels and from the two-notch reference by 23.191. Main differed from the same references by 23.302 and 1.727. The [60 FPS single](refit/L13374-wheel1.png) and [separated second](refit/L13371-wheel2.png) views illustrate the camera shift. Numerical references are both L13374. The measurement is RGB RMSE on the stationary left parapet and road, x 100–219 and y 194–329 in the 640 × 480 captures, excluding player, overlay and flames.

**Repeat and controls.** Both results reproduced on the original timing ([L13439](refit/L13439.txt) and [L13433](refit/L13433.txt)). Both failed in three of four phase offsets at frames 958, 959 and 960. Starting at 961 passed, as did an eight-frame gap starting at 966. See [all wheel events and measurements](refit/wheel.csv). The rapid scripts inherited a 60 FPS title from the reference setup. Their active directive, logged step and proxy clock are all 240 FPS.

**Passed** · Original wheel regression. One notch at 15 and 30 FPS now matches 60 FPS. The [published head at 30](refit/L13377-wheel1.png) differed from the 60 FPS reference by 14.898. The local [30](refit/L13371-wheel1.png) and [15](refit/L13373-wheel1.png) differences were 0.142 and 0.198. Main gave 0.313 and 0.241. All six matched runs passed the view checks. A second notch after 3.2 seconds still increased the camera distance.

**Cause.** The catch-up fix keeps a single notch intact on tick zero. However, `controls.cpp:769–800,924–950` sums wheel values between ticks. `PlayerCharacter.cpp:5049–5096` interprets the first outward step in first person as a view switch and later ones as distance changes. Summing first collapses those actions. Preserve per-poll order when applying view changes. Avoid dividing one detent across catch-up ticks.

**Standalone failure setup in Oblivion64.exe.** Paste [the bridge setup](refit/fastwheel0.txt) and, after reaching the bridge, flick out two notches in quick succession. When the fault occurs, the camera switches to third person without pulling farther back. The [opposite-direction setup](refit/fastwheel1.txt) can also leave the player in first person after an outward notch immediately followed by an inward notch. Separate render polls within one 60 Hz interval are essential. These inputs were injected as separate SDL events for the measurements. Physical wheel repeatability remains unverified.

**Fix & verification (`V326`).** `controls.cpp` replaces scalar `mouseAxes[2]` summing with a 16-entry per-poll `WheelAxisQueue` (`s_wheelQueue` / `s_postVanityWheelQueue`, plus `WheelButtonQueue` for `mouseButtons[8..9]`), popping at most one discrete poll entry per 60 Hz simulation tick. Verified across **13/13** runs (`V13377`–`V13389`): all 5 `Out, Out` phases (`958..961`, `966`) reach two-notch third-person distance (`1.765`–`1.781` parapet RMSE vs two-notch ref, matching `main`'s `1.727`; [V13377](refit/V13377.txt), [view](refit/V13377-wheel1.png)); all 5 `Out, In` phases stay in third person (`IsThirdPerson == 1`, `22.821` / `34.044` closer framing; [V13382](refit/V13382.txt), [view](refit/V13382-wheel1.png)); and single outward detents at 15, 30, and 60 FPS remain `0.199`, `0.199`, and `0.142` RMSE (`V13387`–`V13389`).

## ~~Failed · Game timing · Slow clock across pauses~~ — FIXED & VERIFIED (V325 / V326)

**Low impact, reproducible.** The continuous clock fix works. It still loses or gains small fractions of a second on repeated menu exits. At 20:00 with `TimeScale=0.1`, interrupt four seconds of active time with 14 short console pauses at 60 FPS. Both repeats gave 0.3983 game seconds on main and 0.3639 locally, a 0.0344-second difference. [Main L13401](refit/L13401.txt), [local L13398](refit/L13398.txt), [main repeat L13430](refit/L13430.txt), [local repeat L13431](refit/L13431.txt). The script only prints elapsed time. The verdict uses the readings, not the runner’s completion status.

An independent six-second [script with a tolerance check](refit/clock15_1.txt) gave [0.5974 on main](refit/L13421.txt) and [0.6317 locally](refit/L13419.txt) after twelve 22-frame pauses separated by 15 frames. At scale 30, [L13418](refit/L13418.txt) and [L13420](refit/L13420.txt) had identical mode traces and gave 179.9973 and 179.9767 seconds. The 15-frame-gap repeats gave the same results at both scales ([L13458](refit/L13458.txt), [L13463](refit/L13463.txt), controls L13460 and L13456). Differences have opposite signs at different cadences. They are much smaller than a lost half-second tick at scale 30. The [sampled trace](refit/clock.csv) includes menu state. Some transitions took different paths, so exact mode-by-mode parity cannot be assumed in the slow cases.

`Main.cpp:3223–3239` resets the presentation clock on exit. That calls `appCalendar.ResetHourSync()` at line 2990. `calendar.cpp:119–125` then discards the fractional remainder by starting again from the rounded global. Keep the high-precision value through ordinary pauses. Invalidate on world replacement or an actual external clock write. No ordinary-play stall was observed.

**Standalone failure setup in Oblivion64.exe.** Paste [this six-second setup](refit/clock15_1.txt). During the wait, toggle the console open for roughly 0.37 seconds, then closed for 0.25 seconds. Repeat twelve times before the wait ends. Inspect the logged elapsed game seconds. A result outside 0.600 ± 0.012 fails. Exact drift depends on timing.

**Fix & verification (`V325` / `V326`).** Removed `appCalendar.ResetHourSync()` from `VisualClock_Reset()` (`Main.cpp`), calling `ResetHourSync()` only on `ConsumeWorldReplaced()` and `bResetGame` (while `TESGlobal::QTrackedWriteGen()` still catches explicit `GameHour` writes), and restricted menu-exit physics remainder recentering to world-replace / `LoadingMenu` exits rather than ordinary console/UI closes. Verified across **6/6** pause cadences (`V13356`–`V13361`, [V13393](refit/V13393.txt)): `clock15_1`, `clock7_1`, `clock11_1`, and `clock31_1` all advance **`0.5974` s** (`main` `0.5974` s), `clock15_300` advances **`179.9973` s** (`main` `179.9973` s), and 14-pause `resume2` advances **`0.3983` s** ([V13361](refit/V13361.txt), `main` `0.3983` s).

## Confirmed fixes and other controls

| Status and domain | Evidence on the local candidate |
|---|---|
| **Passed** · Game input, single activation | After a right turn at frames 718 through 721, pressing one frame later worked 8/8 over two passes. A three-frame delay worked 4/4. [L13295](refit/L13295.txt) and [end view](refit/L13295-end.png). A mirrored turn, press-before-turn, blocked target, out-of-range target and opposite movement on the press frame also passed. The last case checks the interaction and final heading only. |
| **Passed** · Game input, short POV taps | 80/80 toggles across 60, 120, 144 and 240 FPS, up from 69/80 on the published head. [First view](refit/V13279-first.png). Each matrix run also checked eight clock cases. |
| **Passed** · Game timing, uninterrupted clock | 32/32 checks. At hour 17, scales 0.20, 0.21, 1 and 30 advanced 0.1991, 0.2129, 1.0025 and 29.9995 seconds respectively in one second. [Boundary script](refit/edge_pov_clock.txt) and [V13283](refit/V13283.txt) passed 8/8 including two rapid POV taps, a held orbit, hour 8 and 16, midnight, and a clock write. See below for interruptions. |
| **Passed** · Game AI, actor door operation | [Bridge script](refit/npc.txt), [main L13320](refit/L13320.txt), [local L13321](refit/L13321.txt), 10/10 each at 240 FPS. Aelwin crossed X 6170 from 6349.64 to 6070.92 without a player press. The door stayed open through a four-second hold. After the test repositioned the open leaf across the next route, the actor closed it while passing and reached X 5997.26. |
| **Passed** · Game AI, ordinary package | [Guild script](refit/guild.txt), [main L13316](refit/L13316.txt), [local L13317](refit/L13317.txt), 6/6 each. Aryarie opened the door, crossed to X 400.13 and [left it open](refit/L13317-doorway.png). Neither test issued a door command. Closing to clear a blocked route does not imply automatic closing after every passage. |
| **Passed** · Game combat, stationary contact | [Main L13314](refit/L13314.txt) and [local L13315](refit/L13315.txt) both dealt 1.2100 damage per punch on three strikes at 240 FPS. This controls for attack range and target movement. |

| Matrix | Main | Local |
|---|---|---|
| [60](matrix60.txt) | [V13280](refit/V13280.txt) | [V13281](refit/V13281.txt) |
| [120](matrix120.txt) | [V13285](refit/V13285.txt) | [V13284](refit/V13284.txt) |
| [144](matrix144.txt) | [V13286](refit/V13286.txt) | [V13287](refit/V13287.txt) |
| [240](matrix240.txt) | [V13278](refit/V13278.txt) | [V13279](refit/V13279.txt) |

### Autonomous doors on Talos Bridge

| Initial | Crossed | Repositioned open leaf | Closing | Closed |
|---|---|---|---|---|
| ![Closed](refit/L13321-closed.png) | ![After opening](refit/L13321-crossed.png) | ![Across path](refit/L13321-leaf3.png) | ![Actor passing](refit/L13321-leaf6.png) | ![Path clear](refit/L13321-leaf12.png) |

## Rendering and shutdown

**Passed by inspection for ordinary draws and normal quit.** [Source audit](refit-render.md) traces the delayed shader scale restore and particle reference retirement through both quit paths. [L13289](refit/L13289.txt) completed in first person with a clean quit. The [draw](refit/L13289-bow_zoom_mid_in.png), [held zoom](refit/L13289-bow_zoom_held.png) and [release](refit/L13289-bow_zoom_mid_out.png) show the field of view changing. These captures cannot measure the shader's internal scale or the outstanding reference count.

**~~Unverified~~ Hardened & verified (`V325` / `V326`)** · Game rendering and timing. `ParticleShader` (`ParticleShader.h`/`.cpp`, `BSShaderManager.cpp`, `SimInterp.h`, `Main.cpp`) now isolates presentation FOV via thread-local `SetPresentationFOV` / `ClearPresentationFOV` and snapshots `s_fRtSimFOVAdjust` in `RenderThreadSwap()`, so pre-tick scripted `FOV` writes never race or get overwritten by render-thread cleanup (verified in [V13368](refit/V13368.txt), [settled view](refit/V13368-fov90_settled.png)). `Main.cpp` also consumes `g_bClampNextFrameStep` once instead of re-arming every frame during persistent `LoadingMenu` visibility, records `VisualClock` calendar seconds immediately around `appCalendar.Update` (invalidating if scripts write `GameHour`), and `BSTimer::UpdateHiRes` (`BSTimer.cpp`) preserves pre-`Disable()` active QPC fractions. See [updated render audit](refit-render.md) and [updated clock audit](refit-time.md).

## Passed · Motion cadence at 120 FPS

All ten [paired motion tests](refit/motion.json) used matching frame labels, settings and input during measurement. The harness captured 2,128 consecutive images across the ten routes per build. Neither build repeated a luminance frame in 1,420 measured intervals. Optical flow could not track one orbit-exit interval on each. First-person yaw moved the scene a median −5.441 pixels per frame on main and −5.440 locally. This verifies cadence under a simulated clock. Camera correctness is separate, as the dismount frames demonstrate. Physical monitor pacing and device latency remain unverified.

| Route | Main / local | Local frame |
|---|---|---|
| First-person yaw | M460 / M464 | [Turn](refit/M464-5041.png) |
| Third-person arc and reversal | M465 / M467 and M461 / M466 | [Arc](refit/M467-5041.png) |
| Controller arc and walking | M476 / M477 and M478 / M479 | [Controller](refit/M477-5041.png), [walk](refit/M479-5041.png) |
| Orbit exit while walking | M474 / M475 | [Exit](refit/M475-5102.png) |
| Gallop and steering | M468 / M469 and M470 / M471 | [Gallop](refit/M469-5041.png), [turn](refit/M471-5041.png) |
| Jump and dismount | M472 / M473 and M462 / M463 | [Jump](refit/M473-5082.png), [dismount failure](refit/M463-5290.png) |

## Additional 60 FPS sweep

**Passed** · Run integrity and save structure. The [16 current scenario comparisons](refit/core.csv) include three door routes, saving and loading, menu timing, weather, water, casting, camera turns, equipment and fire effects. The [state ledger](refit/core-state.csv) records 196 screenshots per side, matching final cells in all 16 pairs, and 30/30 complete save parses. Player-stat and console assertion comparisons matched in all 16. The [guild doorway on main](refit/V13302-2405.png) and [locally](refit/V13303-2405.png) was open. These checks do not establish identical images, all quest state or path parity.

**Unverified** · Physics timing. Two endpoints differed by over one unit. The quicksave route differed by 2.72 units. In the rain route the last sampled Z differed by 30.06 units after collision was turned back on. Saved Z was 111.56 versus 120.00. Both exit logs reached Z −5. The same divergence is present in V12902/V12903 on the published head. The hover images preceded collision restoration.

**Failed setup** · Harness / QA issue, scenario script. `s_g143_shock_bolt_fps` assumes the XMarker is `FF0008FD`. [Main V13298](refit/V13298-3143.png) selected a mud crab. The save maps that reference to base `00000B7F` and `FF0008FE` to marker `0000003B`. In [local V13299](refit/V13299-3143.png) the marker really is `FF0008FD`. The [missing bolt](refit/V13298-3407.png) versus [visible bolt](refit/V13299-3407.png) cannot establish a shader change. The published pair V12900/V12901 both selected the crab.

**Passed** · Corrected caster control. The [60 FPS script](refit/bolt60.txt) and [240 FPS script](refit/bolt240.txt) use the reference returned by PlaceAtMe. All four runs passed 3/3 checks. A bolt rendered on [main at 60](refit/L13475-shock4.png), [local at 60](refit/L13474-shock4.png), [main at 240](refit/L13476-shock4.png) and [local at 240](refit/L13477-shock4.png). Lifetime and shader scale remain unverified.

## ~~Failed · Game rendering · Rain ripples~~ — FIXED & VERIFIED (V326)

**Medium.** At 60 FPS the river loses fine rings above the player's hands. Mean contrast fell by 39% in two paired trials. At 240 FPS the candidate improves on main and still falls short of the repository's 2.4 threshold. The existing [G-142](../../issues/G-142/README.md) describes weak rings at high frame rates on main. The 60 FPS loss is a regression against main, already present in the published PR.

| Four-frame hover | Main | Local |
|---|---|---|
| 60 FPS | [L13468 · 3.083](refit/L13468-hover_0.png) | [L13473 · 1.880](refit/L13473-hover_0.png) |
| 60 repeat | [L13472 · 3.160](refit/L13472-hover_0.png) | [L13471 · 1.928](refit/L13471-hover_0.png) |
| 60, physics interpolation off | [L13469 · 2.972](refit/L13469-hover_0.png) | [L13470 · 1.866](refit/L13470-hover_0.png) |
| 240 FPS | [L13478 · 1.629](refit/L13478-hover_0.png) | [L13479 · 1.928](refit/L13479-hover_0.png) |

| Main at 60 FPS | Local at 60 FPS |
|---|---|
| ![Rain rings](refit/L13468-hover_0.png) | ![Faint rings](refit/L13473-hover_0.png) |

The [measurements](refit/rain.csv) use the [G-142 contrast metric](../../issues/G-142/repro/g142_metric.py). All eight runs passed both height checks. The standard ten-frame sample also fell from [2.943 V13300](refit/V13300-3090.png) to [1.958 V13301](refit/V13301-3090.png). The older published comparison V12902/V12903 measured 3.020 and 1.947.

**Likely cause.** `src/BSShader/WaterShaderDisplacement.cpp:722–795` separates the rain clock from wading, carries the remainder of a 25 ms step and blends previous and current height maps. That blend is independent of physics interpolation. The off control rules out a dependence on the physics option. The separate contributions of stepping, spawning and blending remain unverified. Check the unblended and blended height maps separately and preserve 60 FPS contrast while correcting the high-rate result.

**Standalone failure setup in Oblivion64.exe.** Paste [the 60 FPS river script](refit/rain60.txt) in the console. While hovering, look for the sparse, barely visible rings in the water above the player's hands. The script checks height only.

**Fix & verification (`V326`).** Kept the 30 Hz per-actor `bIsMoving` wading-wake branch isolated and replaced the `!bIsMoving` rain branch (`WaterShaderDisplacement.h` / `WaterShaderDisplacement.cpp`) with unblended `*appSource` stepped on a self-contained 60 Hz two-pass cadence matching retail 60 FPS drop density (`~516` drops/s) and PDE step rate without cross-frame phase cancellation, followed by an unconditional `SetupTexRatioForFilter()` before `uiMode = 5` normal generation. Scored with `g142_metric.py` (`>= 2.4` PASS): **3.012** at 60 FPS ([V13373](refit/V13373.txt), [hover_0](refit/V13373-hover_0.png)), **3.029** on 60 FPS repeat (`V13376`), **2.975** with `bPhysicsInterpolation=0` (`V13375`), and **3.167** at 240 FPS ([V13374](refit/V13374.txt), [hover_0](refit/V13374-hover_0.png)).

## Verification limits

The [run ledger](refit/runs.csv) covers 266 runs in 133 pairs including controls, repeats and rejected setups. 132 pairs compare main with the local snapshot. One compares the published head and the snapshot at 30 FPS. All 266 ran headless with HDR on, Bloom off, multisampling 0, clean exits and zero logged proxy timeouts. The two sides received matching input sequences within each pair. Of 206 in-engine logs, 159 reported PASS, 37 FAIL and 10 DONE without assertions. The other 60 runs used conventional scenario or motion capture. Assertion failures include the discarded dismount setup. Image-only failures can pass all script checks.

Five of the 16 conventional scenarios scored worse against cached Retail references for equipment changes, quicksave motion, mouse look, midair menu and door exit. Their direct main-to-local scores were equal to or above the earlier main-to-published scores. This comparison cannot rule out changes shared by both candidates or establish Retail parity. The full 136-scenario sweep and its 52 repeats were on the published revision. Coverage of the unpublished fixes is limited to the new ledger.

The QA suite passed 2,683 tests. Ruff passed. There was one Starlette deprecation warning. This review changed only local QA records and scratch inputs. The game worktree and published PR were left unchanged.

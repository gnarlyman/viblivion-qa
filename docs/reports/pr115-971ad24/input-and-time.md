# Input and time on PR #115

Main 66e2ce4 is build 322. PR 971ad24 is build 323. Patched PR #115 worktree is scratch build **V324**. **All three regressions reproduced on `971ad24` are now fixed and verified on `V324`.**

## ~~Game issue · Input and targeting · The previous door opens~~ — FIXED & VERIFIED (`V324`)

**Failed.** At 240 FPS the player looked at a closed door, turned almost 90° toward a second closed door and pressed Activate on the following rendered frame. On the PR, the door that had just gone out of view opened in three of four phases of the simulation tick. Main opened the door in view in all four phases. A second pass with relative placement and explicit checks on both doors reproduced the same split.

| PR before turning | PR at the turn | PR after activation | Main after activation |
|---|---|---|---|
| ![Initial door](evidence/pick-13259-north.png) | ![Other door, fireplace on left](evidence/pick-13259-turn.png) | ![Other door remains closed](evidence/pick-13259-end.png) | ![Other door open](evidence/pick-13254-end.png) |

The fireplace identifies the second view. The door-state values disambiguate the identical door models. The state sequence of the activated door is 3 → 2 → 1, meaning closed, opening, open. The other stays at 3. Both players end at 89.9544°. No door is activated by a script. This case exercises **player** targeting. [NPC door operation](README.md#passed--ai-and-physics--npc-door-use) still passed.

### Standalone reproduction

In Oblivion64.exe stand still in a clear, level space with no nearby people or obstacles and normal camera controls. Paste [this setup](two-doors.txt) into the console. It places two doors 100 units from the player and runs for about five seconds. As soon as the first door is visible and settled, flick a quarter turn right and press Activate immediately as the next door comes into the crosshair. Keep looking at that door. On failure the door stays closed and the previous door opens. The final two checks report that reversal. The script restores the save.

Timing matters. A hand attempt that misses the turn, misses both doors or activates on the very same frame is inconclusive. The script sets up and checks the doors. It cannot generate a mouse turn. The reproducible measurements below used frame-controlled mouse and keyboard events on both builds. Hand reproduction remains unverified.

### Controls and timing

These are isolated scratch run IDs, prefixed S here to distinguish them from the primary QA database. [Exact inputs and state results](scratch.csv) give the timing in script frames. The raw mouse pulse was +785 counts horizontally. Activate was held for ten rendered frames. Input, placement and settings were matched within each pair. Runs S13246–53 used fixed coordinates and four input conditions. S13254–69 used the same coordinates with [extra captures](target-setup.txt). Their four assertions check setup only. Read the final two printed states for the result. S13276–83 used [the relative script](two-doors.txt) with six assertions, including which door opened.

| Mouse frame | First new simulation heading on PR | Activate one frame later, main / PR | Repeat main / PR | Activate three frames later, main / PR |
|---|---|---|---|---|
| 718 | 721 | [13254](evidence/pick-13254.txt) / [13259](evidence/pick-13259.txt) wrong | [13276](evidence/pick-13276.txt) / [13282](evidence/pick-13282.txt) wrong | [13265](evidence/pick-13265.txt) / [13266](evidence/pick-13266.txt) wrong |
| 719 | 721 | [13255](evidence/pick-13255.txt) / [13260](evidence/pick-13260.txt) wrong | [13277](evidence/pick-13277.txt) / [13280](evidence/pick-13280.txt) wrong | [13262](evidence/pick-13262.txt) / [13268](evidence/pick-13268.txt) both correct |
| 720 | 721 | [13261](evidence/pick-13261.txt) / [13258](evidence/pick-13258.txt) wrong | [13281](evidence/pick-13281.txt) / [13283](evidence/pick-13283.txt) wrong | [13263](evidence/pick-13263.txt) / [13269](evidence/pick-13269.txt) both correct |
| 721 | 721 | [13256](evidence/pick-13256.txt) / [13257](evidence/pick-13257.txt) both correct | [13278](evidence/pick-13278.txt) / [13279](evidence/pick-13279.txt) both correct | [13267](evidence/pick-13267.txt) / [13264](evidence/pick-13264.txt) both correct |

“Wrong” means only the PR opened the previous door. At 718 with a three-frame delay, [the displayed turn](evidence/pick-13266-turn.png) preceded the action, yet the [PR door stayed closed](evidence/pick-13266-end.png) while [main opened it](evidence/pick-13265-end.png). The short timing window covers at least 12.5 ms in this test. The four sampled phases are controlled cases, not an estimate of how often players encounter this.

[The PR also opened the intended door on the passing phase](evidence/pick-13257-end.png). The initial controls rule out reversed IDs and failed interaction. Without a turn both opened the first door ([13250](evidence/pick-13250.txt) / [13253](evidence/pick-13253.txt)). With the turn and activation on the same frame both opened the first ([13247](evidence/pick-13247.txt) / [13248](evidence/pick-13248.txt)). One frame later the builds split ([13251](evidence/pick-13251.txt) / [13252](evidence/pick-13252.txt)). Twelve frames later both opened the second ([13249](evidence/pick-13249.txt) / [13246](evidence/pick-13246.txt)).

### Why the input order matters

[Presentation](https://github.com/new-coke/viblivion/blob/971ad24775ba5aec0ea50b803b9e0c61d0278d68/src/Oblivion/Misc/SimInterp.h#L1373-L1415) shows the queued turn between ticks. At the next tick [the player refreshes the target](https://github.com/new-coke/viblivion/blob/971ad24775ba5aec0ea50b803b9e0c61d0278d68/src/Oblivion/AI/PlayerCharacter.cpp#L4915-L4917) using [the previous heading and pitch](https://github.com/new-coke/viblivion/blob/971ad24775ba5aec0ea50b803b9e0c61d0278d68/src/Oblivion/Interface/InterfaceManager.cpp#L2704-L2717). Only then does the player [consume mouse deltas](https://github.com/new-coke/viblivion/blob/971ad24775ba5aec0ea50b803b9e0c61d0278d68/src/Oblivion/AI/PlayerCharacter.cpp#L4968-L4984). [Activate uses the cached selection](https://github.com/new-coke/viblivion/blob/971ad24775ba5aec0ea50b803b9e0c61d0278d68/src/Oblivion/AI/PlayerCharacter.cpp#L5668-L5684). At 718 the base heading changed on 718. The PR still reported zero through 720 and 1.57 radians at 721. Every PR activation through 721 selected the first door.

**Fix and verification (`V324`).** `CapturePhysicsInput` (`controls.cpp`) snapshots the already-presented sub-tick look offset at each `UACTN_ACTIVATE` `TF_PRESSED` edge in a FIFO queue (`GetPendingActivateLook`), and `PlayerCharacter::Update` (`PlayerCharacter.cpp`) re-evaluates `InterfaceManager::RefreshActivateREFR()` on the simulation thread at that press-time aim (rechecking range, line of sight, and reference validity against current tick state while excluding post-press mouse motion). Verified on `V324` at 240 FPS:
- `+90°` 1-frame delay (`4/4` phases passed): [p718 S13290](evidence/fix-pick-p718-d1.txt) ([end shot](evidence/fix-pick-p718-end.png)), [p719 S13291](evidence/fix-pick-p719-d1.txt), [p720 S13292](evidence/fix-pick-p720-d1.txt), [p721 S13293](evidence/fix-pick-p721-d1.txt).
- `+90°` 3-frame delay on `p718`: [S13294](evidence/fix-pick-p718-d3.txt) (`PASS`, East door opened).
- `-90°` reverse left-turn 1-frame delay (`4/4` phases passed): `S13296`–`S13299` ([p718 log](evidence/fix-pick-west-p718.txt), West door opened).
- Controls: [same-frame turn+activate S13295](evidence/fix-pick-same-ctrl.txt) (North door opened, matching `main` `S13247`), [press-then-turn S13300](evidence/fix-pick-press-then-turn.txt) (`PASS`, North door opened — post-press turn excluded), [occluder S13301](evidence/fix-pick-occluder.txt) (`PASS`, foreground blocker opened, occluded East door stayed closed), and [out-of-range S13302](evidence/fix-pick-outrange.txt) (`PASS`, out-of-range East door rejected).

## ~~Game issue · Input · Short POV taps~~ — FIXED & VERIFIED (`V324`)

**Failed.** Each cell counts successful switches out of four attempts. Main accepted all 80 test taps. The PR accepted 69. The phase advances because each test occupies 49 rendered frames, with the same total time in frames for every width. The original [independent two-pass test](README.md#reproduced-regressions) used a different schedule.

| FPS and script | Main / PR logs | PR 1 frame | 2 frames | 3 frames | 4 frames | 8 frames |
|---|---|---:|---:|---:|---:|---:|
| [60](matrix60.txt) | [13234](evidence/13234.txt) / [13235](evidence/13235.txt) | 4 | 4 | 4 | 4 | 4 |
| [120](matrix120.txt) | [13230](evidence/13230.txt) / [13231](evidence/13231.txt) | 2 | 4 | 4 | 4 | 4 |
| [144](matrix144.txt) | [13237](evidence/13237.txt) / [13236](evidence/13236.txt) | 1 | 4 | 4 | 4 | 4 |
| [240](matrix240.txt) | [13233](evidence/13233.txt) / [13232](evidence/13232.txt) | 1 | 2 | 3 | 4 | 4 |

At 120 FPS compare the first tap on [main](evidence/13230-first.png) and [PR](evidence/13231-first.png). The [longer press on the PR](evidence/13232-last.png) switches normally. The final 120 FPS captures on [main](evidence/13230-last.png) and [PR](evidence/13231-last.png) show the same control. At 240 FPS compare the [first main tap](evidence/13233-first.png), [first PR tap](evidence/13232-first.png) and [last main tap](evidence/13233-last.png). At 144 FPS four starts sample only part of the possible timing cycle. The counts do not establish a universal safe hold time.

**Fix and verification (`V324`).** `controls.cpp` replaces the flat edge bitmask with per-button chronological `ButtonEdgeQueue` FIFOs (keyboard, mouse, joystick, and hat), popping one transition per 60 Hz tick and driving `TF_NORMAL` while queued; `PlayerCharacter.cpp` clears stale `g_fVanityModeTimer` when neither press, hold, nor release is active. Verified on `V324`: **80/80** taps passed across [60 (`S13286`)](evidence/fix-matrix60.txt), [120 (`S13284`)](evidence/fix-matrix120.txt), [144 (`S13288`)](evidence/fix-matrix144.txt), and [240 FPS (`S13289`)](evidence/fix-matrix240.txt) ([first tap shot](evidence/fix-matrix240-first.png)), **4/4** taps in [clock-and-pov (`S13285`)](evidence/fix-clock-and-pov-240.txt), plus rapid release+re-press (`0 → 1 → 0`) and `0.8` s held vanity orbit (`0` extra toggle) in [S13303](evidence/fix-edge-pov-clock.txt).

## ~~Game issue · Calendar · The clock can stop or run fast~~ — FIXED & VERIFIED (`V324`)

**Failed.** All four frame rates produced the same values below. The scripts set the hour directly before each trial, wait one second and log the difference in game seconds. At each rate the PR failed four of eight clock assertions. Main passed all 32. The first draft of the test used a frame duration unsupported by the hold directive. V#13228/13229 rejected that draft before executing it. The listed runs use explicit press, wait and release.

| Start hour | Timescale | Expected | Main | PR |
|---:|---:|---:|---:|---:|
| 3 | 0.1 | 0.1 | 0.1004 | 0.1030 |
| 5 | 0.1 | 0.1 | 0.0996 | 0.1030 |
| 9 | 0.1 | 0.1 | 0.0996 | **0** |
| 17 | 0.2 | 0.2 | 0.1991 | **0** |
| 17 | 0.21 | 0.21 | 0.2129 | **0.4120** |
| 17 | 1 | 1 | 1.0025 | **0.8240** |
| 17 | 30 | 30 | 29.9995 | 30.0751 |
| 17 | 0 | 0 | 0 | 0 |

[Main keeps a double accumulator](https://github.com/new-coke/viblivion/blob/66e2ce459e4acf46d136787665b2cb8a36159833/src/Oblivion/Misc/calendar.cpp#L101-L140) and resynchronizes after external writes. [The PR stores each increment directly in a float](https://github.com/new-coke/viblivion/blob/971ad24775ba5aec0ea50b803b9e0c61d0278d68/src/Oblivion/Misc/calendar.cpp#L94-L125). Between 16 and 24 the spacing between representable hours is 2⁻¹⁹. At 60 ticks per second a single spacing every tick advances 0.411987 game seconds per real second. An increment smaller than half a spacing rounds away each tick. The boundary is about 0.205994 at hour 17 and 0.102997 at hour 9. That explains the abrupt change between 0.20 and 0.21 and why 0.1 works early in the day. The default scale passed the 1% tolerance but ran about 0.25% fast in this hour range. This local rate cannot be extrapolated unchanged through a full day.

**Fix and verification (`V324`).** Restored `#ifdef VIBLIVION` `double dGameHour` sub-ULP accumulation in `Calendar::Update` (`calendar.h` / `calendar.cpp`) with static write-generation tracking on `TESGlobal` (`TESGlobal.h` / `TESGlobal.cpp`) and `appCalendar.ResetHourSync()` on world/save resets (`Main.cpp`), plus `Calendar::GetPreciseHour()` for `VisualClock` / `ShaderTimer`. Verified on `V324`: all **32/32** matrix assertions across 60, 120, 144, and 240 FPS match `main` digit-for-digit (`0.1004`, `0.0996`, `0.0996`, `0.1991`, `0.2129`, `1.0025`, `29.9995`, `0.0000` in [S13289](evidence/fix-matrix240.txt)), [60 FPS slow clock (`S13287`)](evidence/fix-clock60.txt) advanced `0.1991`, `1.9981`, and `60.0060` s, and [S13303](evidence/fix-edge-pov-clock.txt) passed hour-8 (`0.9991` s), hour-16 (`0.9991` s), midnight rollover (`GameDaysPassed + 1`), and mid-trial external write resync (`0.1991` s at `TimeScale=0.2`).

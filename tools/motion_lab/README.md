# Motion lab

This experimental harness records consecutive frames around a controlled movement. It is for an isolated QA home with its own database, scenarios, config, installed runtime files, saved game and working SDL shim. It does not change an installed copy of the game.

## Review in Viblivion QA

Choose **Motion Lab** in the sidebar, next to Compare. It discovers generated reviews under the configured artifacts folder in `motion/review.html` and `scratch/<project>/motion/review.html`. Keep each review next to its motion JSON and its original sibling artifacts directory. Choose a project if several exist. Refresh the view after regenerating the report.

Select two recordings or a preset. Both clips start buffering automatically. Press **Play** immediately or wait for **Ready**. Changing comparisons releases the previous pair. A 120 FPS pair with 193 frames per side can use about 450 MiB of decoded pixel memory.

The address bar identifies both runs in screen order. For example, `pair=958,949&frame=122` opens V#958 on the left and V#949 on the right at frame 122. Pause or step to update the frame in the URL, or use **Copy link** to pause and copy it in one click. A link requires access to the same QA server and recordings. If clipboard access is blocked, press Ctrl+C in the selected link field.

 **Every frame** shows consecutive pairs at up to the original speed. On a 60 Hz display a 120 FPS recording plays at about half speed, so an alternating wobble stays visible. **1x**, **1/2x** and **1/4x** follow the left recording's clock and may skip frames to stay on time. Use the same capture rate for both sides. The readout shows the drawing rate, skipped source frames and the longest interval between browser draws. It cannot measure physical display timing. Looping restarts the recorded movement abruptly.

Click the charts to jump, step with Back and Next, or play at 5, 10 or 20 FPS. Both sides load before playback starts. A missing image leaves the last complete pair on screen. Use Enter free-look and Release R on matched orbit recordings to jump to one frame before each handoff. The coverage table shows missing data and unverified movement states.

### Nearby NPCs

On Talos Bridge the `npc_fixed_*` cases place three standing NPCs beside the route. Start here for matched comparisons. The other `npc_*` cases allow Aelwin to wander near the player, so his route and resulting camera obstructions can vary between captures. Strafe and turn, walk and turn, diagonal turn and walk past are available in first and third person.

## Capture a motion sequence

1. Use a scratch `VIBQA_HOME`. Point `$cfg` at its `probe/config.toml` and copy the QA scenario tree under `probe/scenarios`. The scripts use the local Talos Bridge Retail load timeline `s_unified_third_person_npc_strafe_retail`. Set `MOTION_TIMELINE` to its successful Retail run number in that database. The original research database used 321.
2. Run `.\.venv\Scripts\python.exe tools/motion_lab/prepare.py` in the QA checkout. It writes the scratch scenario index, scripts and case metadata. Never run these generated cases through the plain CLI. The motion wrapper replaces two marker events at render cadence.
3. For solver and camera traces, run the QA interpreter with `-I <absolute path to build_trace.py> --link -j 24` from an isolated game checkout containing the experimental physics clock. Register a separate copy of the built game and matching PDB with its shaders and runtime as a QA build. Use the normal game build without overlays to check the release. Never distribute instrumented builds.
4. Check the running batches, active games and local game processes. Run one sweep at a time. In PowerShell, use an available build ID in `$build` and a new report path.

```powershell
$py = '.\.venv\Scripts\python.exe'
& $py tools/motion_lab/capture.py --config $cfg sweep --build-id $build --shim --shim-fps 120 --weather-sync --scenarios s_motion_fp_yaw_5,s_motion_tp_arc_5 --ini HAVOK:bPhysicsInterpolation=1 --report-out "$env:VIBQA_HOME\turn120.json"
```

5. Install OpenCV into the scratch `vision` directory or QA environment. Use `& $py tools/motion_lab/analyze.py <run IDs separated by spaces>`. This checks the capture count, timestamps, mode, POV and trace continuity when available. It tracks scenery by forward and backward optical flow above the player. Review missing measurements, especially underwater. A displacement under 0.2 pixels can be expected for distant objects or small translations.
6. Run `& $py tools/motion_lab/pair.py 423,433` with your own matched before and after IDs. It checks input, POV, FPS and solver results. For release builds without pose tracing, use `pair.py --images-only 769,668` with the desired run IDs. This checks logged input events, capture labels, mode and renderer settings. It reports the largest horizontal change during the input, including its ending frame. It cannot verify the solver or input latency. Run `& $py tools/motion_lab/review.py`, then open `$env:VIBQA_HOME\motion\review.html`. Keep the original PNGs in the neighboring artifacts tree. Play in slow motion or advance one frame at a time. The viewer cannot measure real refresh timing.

The shared Retail timeline supplies load and weather timing only. The custom shots and actions differ. Ignore the sweep comparator's headline on these probes. Use unchanged matched scenarios for Retail parity. Verify the rendered action, input and applicable flags before treating a run as evidence. A completed capture alone proves very little.

## Measure input timing separately

Build with `build_wall.py` in place of `build_trace.py`. Run the single first-person yaw case at 120 FPS with `VIBQA_MOTION_WALL=1` and inline Vulkan. Set `VIBQA_WALL_PACE_120=1` for a real-time 120 Hz wait in the measurement window or 0 for the unrestricted control. The simulated game clock remains fixed. Run one game at a time and leave the GPU idle otherwise. Clear both variables afterwards. Run `wall.py` with the resulting IDs.

This checks the wall-clock interval from SDL event collection through control polling and the Vulkan present call. The 1 kHz stream is a model derived from timestamps. It cannot establish actual device reports, monitor scanout, compositor behavior, VRR, or end-to-end latency. The one screenshot comes after the measured turn. Do not use continuous screenshot capture for wall-clock measurements.

## Interpreting mixed motion

Use `coverage.py` to export recorded cases, movement flags, usable frame pairs and review flags. The optional `motion/presets.json` is a list of triples containing two run numbers and a descriptive title. The VSync presets in this investigation place the PR on the left and the experiment on the right. The automatically generated options come from the saved comparison files.

The renderer-specific names ending in `_sync_5` request VSync, one worker and queue depth 2 through per-game overrides. The analyzer checks the effective Vulkan mode and queue depth. Do not infer a display rate from the shim rate. Keep the same settings on each side. Capture full frames for motion checks and use a separate timing run for wall-clock intervals.

The diagnostic build also writes `traces/vib_run_ID_contacts.csv` for active inputs. The normals belong to the current character proxy manifold. The file omits frames with no contacts. `VIBQA_CONTACT_SUBSTEP=1` at compile time creates an experimental controller variant inside the scratch overlay. This changes collision sampling and should never be used as the camera-only control. `VIBQA_WALL_REFERENCE=1` during the wall build restores the original order of the wait and event pump for a matched comparison. The threaded timing overlay propagates the originating frame through the renderer queue and the analyzer accepts a window only if every measured frame has exactly one successful present call.

The separate compile-time experiment `VIBQA_READ_WALL=1` queries nearby fixed collision geometry before displaying the offset. Use only one contact experiment per build. Keep both switched off for reference builds. Neither experimental overlay is part of the camera-only executable.

## Verify measurements against the same landmarks

Run `& $py tools/motion_lab/landmarks.py 769 668` after analysis. For uneven timing, the tool matches the clock cycle to the screenshot timestamps and scales each displacement to a nominal frame interval before calculating speed changes. It rejects missing or ambiguous phases. Compare the same nominal rate and cycle. The ordinary tracker picks scenery independently for each pair. This second check starts at the middle image of each triple, tracks the same points back and forward, checks that both tracks return to their origin, and sums the two displacements. Constant velocity should give zero. It measures the same central interval as the pair report and refuses a frame with fewer than twelve usable landmarks. The per-frame values, mean absolute step change, 95th percentile and alternating component are in the corresponding landmarks JSON. This checks horizontal scenery motion, which depends on depth and camera rotation. It does not isolate motion of the hands, nearby actors or the display.

## Check manual free-look

In a third-person trace, hold R while already moving the mouse with the orbit fixture. For independent sensitivity checks use orbit_hold, orbit_left, orbit_pitch, orbit_walk and orbit_back. These wait for manual control to activate, then inject the same total mouse displacement at each rate. The stationary horizontal probes use 120 counts, the vertical probe uses 60 and the half-turn uses 360. The walking probe holds W throughout the handoff. Run `& $py tools/motion_lab/orbit.py 771 775` with the desired run numbers. Check for a single handoff, matching input, movement in the walking probe, matching angular displacement, same-frame response and a continuous camera path at entry and release. The script reports the change in degrees over sampled free-look inputs separately from ordinary turning. Its sensitivity reference is the test configuration's 60 FPS mouse response. Review the end angle after half a second separately since a slower return can eliminate a jump at the cost of slower recentering. Large changes can exceed the image tracker's range. Inspect the frames directly in that case.

## Matched Retail controls

Run `& $py tools/motion_lab/controls.py` in the scratch profile after staging the Talos Bridge template described above. This creates seven on-foot controls, fifteen swimming controls and five riding controls. Each has 28 named screenshots. Use a regular shim sweep with weather synchronization for the `s_edge_control_*_retail` and `s_swim_control_*_retail` names. Both engines use the actions in those scripts. Check the Retail case name, placement and actual key durations. A shared load timeline from another case cannot establish movement parity.

## Input changes and stopping

Use `& $py tools/motion_lab/response.py 1221 1225 1226` with your own traced run IDs after analysis. The supported straight-line cases are tap, change, auto, opposed, gait, crouch and always. The script checks recorded key transitions against gameplay samples through the end of the video. Each `motion/response-<run>.json` includes signed displacement per interval, the final stopping distance and a settling time measured in frames. A missing settling time means motion continued to the end of the recording. A one-frame tap includes the time after release up to the next press. Durations vary with frame rate. Avoid comparing distance across different press durations.

Camera direction delay measures when camera velocity changes sign. A chase camera can respond immediately to input by slowing down and still travel forward for a while. Use a matched control to distinguish this from a late input sample.

For a level 99-degree running turn use `flat_turn` on Talos Bridge. The original `run_turn` can hit the curb and parapet. Keep that as the collision case. Compare the active movement flags and Z range before interpreting changes in scenery motion.

For a straight auto-walk reversal on Talos Bridge, use `& $py tools/motion_lab/reversal.py 1271 1273` with the Retail and Viblivion run IDs from `s_edge_control_auto_retail`. This requires the 640 by 480 burst from frames 2449 through 2474. It follows the same stonework on both sides of the road. During forward travel the two sides spread apart. When they move together for two consecutive frames, the tool records the first as the reversal. Check `motion/reversal-<run>.json` for the effect of changing the cutoff from 0.025 to 0.06 pixels. A frame of difference between engines can come from the capture timing.

For the eight-tap control `s_edge_control_blend_retail`, set `$env:VIBQA_ANIM_TRACE='1'` when building the temporary trace overlay. Then run `& $py tools/motion_lab/blend.py 1388` with the capture ID. The report separates travel while holding forward from travel after releasing it. Compare the actual held duration and the lower-body state on the release frame. State 1 means the clip is playing normally. State 2 means it is still fading in. The timestamps are rounded for logging, so use the recorded state to decide close calls.

The animation overlay also logs the actual clip translations and normalized weights as `traces/vib_run_<id>_blend.csv`. The unarmed bridge report includes the sum of weighted forward motion and the difference after the actor moves. Use gameplay frame numbers to correlate these samples. The managed interpolator can report invalid time sentinels. Releasing during a fade can clear the clip before a full walk-to-idle blend even starts. Check state and duration before comparing distances.

The `blend` Motion Lab fixture uses eight 100 ms requests in an armed stance with enough time between them to settle. Compare within that stance. At 144 FPS a press can span either 14 or 15 frames.

## Riding

Set `$env:VIBQA_MOUNT_TRACE='1'` when building the isolated trace overlay. Run `& $py tools/motion_lab/mount.py 1623 1636` with the candidate IDs and regenerate coverage. The separate mount CSV records the selected clip, forward intent and sampled displacement for every animation update, then the horse position and rendered root once per frame. The main trace's hx, hy and hz columns refer to the hand model.

Use the five `s_mount_control_*_retail` scenarios for matched 60 Hz walking, steering, galloping, gait changes and jumping on the Talos Bridge. Inspect the screenshots to confirm that the player actually mounted. For consecutive images use `s_motion_tp_horse_settled_6`, `horse_gallop`, `horse_steer`, `horse_takeoff`, `horse_gait` and `horse_exit` through the Motion Lab runner. The riding report covers only the forward input window. Check completed dismount separately in the capture analysis. A delay counts intervals before horizontal travel first exceeds 0.001 units. A stall is a subsequent interval at or below that threshold. Inspect collision and input context before attributing a stall to animation.

For a gait change, hold forward for 1.2 seconds with Run held only in the middle half. The mounted report checks the actual walking and galloping flags against both requested switches. Compare `s_mount_control_gait_retail`, `s_edge_control_gait_retail` and `s_edge_control_pov_gait_retail` to separate riding from either on-foot view. Confirm first person from the images. Retail ignored the console view command in the older fp_gait control.

Run `& $py tools/motion_lab/gait.py --retail 1751 1754 1761 1766 1777` with IDs for the same scenario. The gait report verifies the input times, the candidate view and the mounted state. Inspect both views in the screenshots, since the Retail state log has no camera flag. Each phase includes all movement during that command. The stop window starts as soon as forward is released.

For a matched 60 FPS walk, use `& $py tools/motion_lab/mount.py --retail 1616 1619 1632 1669 1672 1678`. Supply the Retail ID for the same scenario as the candidate runs. The comparison reports the distance covered during 1.2 seconds of forward input and the next 0.8 seconds separately. Check `settled` before comparing stopping distances. A jumping horse can still be moving at the end of this window. The trace reports the peak speed in the first 150 ms and median speed after 200 ms under `launch_speed`. Use straight runs with a constant gait to check for a brief surge. The paired Retail state log lacks exact frame durations, so only compare its distance. The delay measures when the simulation starts moving. It cannot measure the time it takes the display to show that movement.

## Free look and movement on release

The `orbit_exit_*` tests keep the mouse moving as the player releases R. Run `& $py tools/motion_lab/orbit.py 2005 2014` with the two traced run IDs. Each script delivers three distinct mouse movements on consecutive frames. The last movement while holding R should turn only the camera. The next two movements should each turn the player exactly once. The detector uses the last movement to measure normal sensitivity, then checks the release frame against it.

The walk and side tests also require continuous movement. The limit and up tests point nearly straight down or up. Check the camera's right axis because a 180° flip can leave its forward direction almost unchanged. Inspect the bricks and the character's shadow on the bridge. Fast rotations into the sky can leave too few landmarks for reliable image tracking.

On alternating frame intervals, the three discrete mouse movements retain their original counts. Verify the game and image clocks and use elapsed time for the half-second return. The matched 60 FPS Retail controls for walk, limit and up capture the same R release at script frame 2457. Keep those comparisons separate from the high-rate tests that reuse a Retail timeline only for setup.

## Market overtakes

Run `& $py tools/motion_lab/market.py 1981 1996` with the traced run IDs. Inspect the projected NPC, head and foot only while visible. For frame rates that alternate, the measurements account for the actual time between positions. Check the speeds of both characters when the NPC moves backward relative to the player. A real slowdown can produce the same sign change. Review the surrounding images before drawing a conclusion.

## Swimming

Use `& $py tools/motion_lab/swimming.py 1342 1343 1346` after analysis. Each swimming report covers every held frame and the preceding pose. Compare the vertical speed for level swimming with the same pitch and start height. A sustained ascent can reveal repeated vertical reversals at the waterline. Check `reversal_frames` alongside the camera and the actual images. A sky-only view can repeat during forward travel. The separate `surface_jump` control attempts to jump halfway through the ascent. Confirm the jump state and takeoff in that capture before drawing conclusions.

For paired Lake Rumare jump controls, run `& $py tools/motion_lab/swimming.py --retail 1488 1518 1549` with the matching Retail and candidate IDs. Each height is the maximum rise in the first second after the press. Delay counts full frames before the first upward movement. It is blank (null) for a blocked jump. Compare the idle and level controls with their `early1` and `early2` versions to sample all three phases of Retail's millisecond timer. In an upward stroke, swimming itself can increase height, so the first rise alone cannot prove takeoff.

## Variable frame duration

For the yaw, arc, slide and diagonal_turn fixtures at 120 FPS, add `--shim-jitter 90,180` to alternate 11.111 ms and 5.556 ms frames. The app receives 8 and 4 mouse counts respectively to maintain 720 counts per second. The analyzer checks capture intervals and rejects a phase mismatch against the measured game delta. A second supported pattern is 80,240. Test the same cycle on both builds. The green bars still show raw displacement per frame. Use the change in camera yaw rate per second in the summary to evaluate speed changes, since alternating bar heights are expected.

## Direction changes on Talos Bridge

Use the eight, eight_run, eight_sneak and circle fixtures in both views. The first three change direction abruptly, including forward to backward. Circle walks through the same eight directions in 45 degree increments. For the running route use 80 frames at 60 FPS, with ten frames per direction. The other routes use 120 frames. The duration scales with frame rate.

Run analyze.py first for motion captures, then run `& $py tools/motion_lab/directions.py 1835 1844`. For paired controls from controls.py, use `& $py tools/motion_lab/directions.py --retail 1846 1848` with the matching run IDs. The burst control repeats the eight_run inputs and captures 28 consecutive frames around the first reversal. Check both views separately. The reports in motion/directions-*.json record when each position first moves within 22.5 degrees of the held direction, any stops and any later departures. A chase camera can take time to align while it still turns toward the player immediately. This test measures position and cannot establish display latency.

The third-person running reversal also measures the horizontal motion of each bridge wall in consecutive 640 by 480 frames. The switch label is the frame immediately before the first backward step. A clean switch has inward motion on both sides on the next frame and no outward motion afterward until the next input. Check all three pixel thresholds and inspect the images. An uncertain pair can indicate movement too small to resolve. A clear reading only covers this bridge segment.

At mean 120 FPS the eight-way routes support `--shim-jitter 90,180` and `--shim-jitter 80,240`. The shallow running turn uses 240 mouse counts per second, so use 80,240 for whole counts in both intervals.

## Third-person turns and obstructions

Set `$env:VIBQA_CAMERA_TRACE='1'` for the isolated build_trace.py build. The optional CSV records each camera pass, its original cast limit, actual radius, fade state, zoom and resulting position. Run analyze.py and then `& $py tools/motion_lab/camera.py 1907 1909`. Each displayed pose must match the final camera position from its passes and their durations must sum to the frame duration. The 30 FPS case has two passes per frame. A raw query hit can be filtered, so inspect actual distance reduction. The coverage report flags pull-in faster than normal outward recovery for visual review. Collision can require immediate inward movement.

The WarehouseLock gate_pan, gate_west, gate_north and gate_east fixtures turn from four headings at the same position. Compare gate_reverse with the open bridge reverse and arc_reverse. Horizontal input is checked against both the camera view and scenery movement. A foreground object can obscure the scenery. Image delay is unverified when the first relevant pairs lack visible landmarks. Camera response is measured in simulated frames and does not include monitor delay.

### Corners and changing direction

The gate_pan_long, gate_turn_long and gate_slide_long captures continue the original 1.2 second pan for another 1.2 seconds. The gate_turn_back and gate_slide_back captures reverse mouse direction halfway through while holding the same movement key. The extended path matters because the first post can still be clear when the short test ends. The reversal matters because a camera can ease into a tight spot the player never enters.

Use `& $py tools/motion_lab/camera.py 2108 2105` to check both traces. Compare peak inward speed in world units per second across frame rates. Inspect the largest one-frame change at `peak_label`. Review the time-weighted radius as a fraction of the requested distance, time spent closer because of nearby surfaces or recovering zoom, and `open_path_dip`. This last measure counts the depth of a zoom in and back out during an interval when the original center cast stayed clear, including all substeps.

Use `& $py tools/motion_lab/camera.py 2108 --reverse 2105` to compare a continuation with its reversal from the same build, frame rate and setup. The tool rejects different clock phases, inputs, poses or camera positions on approach. It measures the last shared camera distance and computes how fast a camera starting at full distance would have to retract to meet each later obstruction on the continued path. For comparison it reports the maximum starting distance compatible with retracting at the game's usual outward zoom rate. The calculation uses recorded frames offline. It assumes a camera that stays on the sight line, and excludes alternate camera placement or changes to visible geometry.

For paired Retail use `& $py tools/motion_lab/camera.py --retail 1913 1917` with matching IDs after the controls.py sweep. The reverse, pov_reverse and arc_reverse controls use 36 frames in each direction at 60 FPS. Frame 2436 marks the last image before the change. The 28 consecutive screenshots cover eight earlier and nineteen later intervals. Inspect the first-person or third-person view in both runs before interpreting results.

## Analog movement and stick look

Rebuild the SDL shim with `vibqa build-shim`. Set `$env:VIBQA_PAD_TRACE = '1'` before building with build_trace.py. Run prepare.py in the scratch home. Use the normal motion capture procedure with names like `s_motion_tp_pad_flat_6` or `s_motion_fp_pad_turn_6`. Use a machine with no other controller in slot zero. The script attaches an SDL virtual controller after keyboard setup. It only sets axes on the device it creates. The test requires that device in slot zero.

- Use pad_turn, pad_fine and pad_pitch for left-right reversal, small stick deflection and vertical reversal. Each reversal goes directly to the opposite deflection. Neutral is sent after the second leg.
- Use pad_arc and pad_flat for simultaneous turning and forward movement at walking and running speed. Keep pad_run as an obstacle control. Its path meets a brazier.
- Use pad_strafe and pad_diagonal to change direction with the left stick. Use pad_gait to cross the run threshold twice.
- Run analyze.py, then `& $py tools/motion_lab/pad.py 2195 2199` with your traced run IDs, then coverage.py. Check the motion/pad-*.json files alongside the recordings. The time labels include a pose before input and the first pose after release.

The verifier checks the requested axis values against the SDL event log, raw gamepad state and scaled values consumed by gameplay. It compares actor position and facing against the state at presentation. It checks both frame clocks, movement direction, run state and ground contact. The expected angle integrates the configured linear increase from half speed to full speed over 0.4 seconds. The error budget allows one float32 spacing at a full revolution per update. This is a numerical check. It does not set a perceptual threshold for judder.

For stick look, the camera and distant scenery should respond on the first pair of frames both at onset and at reversal. Flow of 0.04 pixels or less along the expected direction is inconclusive. The report counts every such pair. Moving scenery, a wall or a camera obstruction can invalidate this check. Verify any flagged images. A response in the first captured frame cannot establish physical input-to-display latency. These synthetic inputs use Viblivion's SDL control path. The Retail capture used for staging does not contain the same controller sequence.

For left-stick movement, the release check follows the next half second of recorded poses while confirming all axes and keyboard and mouse input are neutral. It records total horizontal travel, the time of the last step at least 0.001 game units long, restarts, and whether movement settled. The 200 ms coverage marker is for review. A long deceleration can be authored movement. Check the trajectory and a matched reference before calling it input delay. Older recordings end about 250 ms into that half second. New controller captures include the entire release window.

## Stopping after walking, running or turning

Run controls.py in the scratch home. Use a regular 60 FPS shim sweep with weather synchronization for `s_edge_control_stop_run_retail` and `s_edge_control_pov_stop_run_retail`. Replace run with walk, turn or lowered for the other three routes. The pov controls tap R for first person. The lowered cases tap F before the run. For animation measurements set `$env:VIBQA_ANIM_TRACE = '1'` before building with build_trace.py. Verify both views and hand states in the captures.

Use `& $py tools/motion_lab/stop.py 2274 2259 --screen` with the actual Viblivion and Retail IDs. This records the first moving step, all steps after key release and coast after the same 72 moving intervals on each side. The second measurement keeps a one-step onset delay from being counted as extra braking. Check both measurements. One-step latency differences in recorded position may include the sampling phase.

Inspect motion/stop-*.json for the last held pose, animation source, authored blend frames and the difference between requested horizontal movement and actual travel. A 30 FPS frame may contain two animation samples. Summing their distances is appropriate only during the straight coast with no new input. The optional --screen check tracks nearby features on both sides of the bridge between consecutive screenshots. It reports horizontal expansion, landmark counts and exact grayscale repeats. Use it on a matching pad_flat recording after analyze.py with only its Viblivion ID. The expansion is in pixels, depends on scene depth and camera placement, and cannot establish world travel by itself.

## Turn-to-idle timing

For flat_turn, pad_flat and pad_arc, capture with the animation trace and pad trace enabled. Run analyze.py followed by `& $py tools/motion_lab/release.py 2321 2323` with the matching Viblivion run IDs. The controller cases also create pad.py reports. Run coverage.py afterward. Use stop.py for paired Retail controls.

The input release is the start of the first neutral simulation interval after the last held display frame. A low-rate display frame can contain several simulation intervals. The verifier checks current movement flags and the actual sequence selected at each interval. It requires a single uninterrupted turn followed by idle. For the tested default 100 ms minimum, the matched Retail trace shows four intervals between release and the switch, about 66.7 ms. The nearest test checks the closest actual simulation boundary, including when frame durations change. It preserves the measured time and travel so discrepancies remain visible.

The mouse case also checks that the camera and character each apply every count exactly once, and that the scenery moves in the expected direction. Use matched views, fixtures and elapsed input durations to compare travel. At 144 FPS independent rounding of the input boundaries can shorten the command by one fraction of a frame.

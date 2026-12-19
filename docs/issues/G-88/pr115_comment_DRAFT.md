<!-- DRAFT: not posted; awaiting user approval -->

### Re-check of the high-FPS physics bugs on this PR

We re-ran the in-engine `@repro` scripts for 12 high-FPS physics bugs. They were first tracked against #92 and #99, which are now closed. We ran each on this PR (`f896df4`, on `main` `04cedf5`) and on `main` `04cedf5` alone, at 240 FPS and 60 FPS, with at least 2 runs per verdict. This PR fixes 11 of the 12. One remains (G-88).

Builds: 163 is `main` `04cedf5` + #115 `f896df4`. 164 is `main` `04cedf5`. Runs use `--shim` at the script's FPS. Run IDs are `V#`.

### Fixed by this PR (11)

| Issue | What the player saw | Evidence (`main` vs #115) | Run IDs |
| :--- | :--- | :--- | :--- |
| G-35 | A still swimmer sinks about 7 units lower than on Retail. | Rests at Z -102.419 vs -95.267 (Retail -95.267), at 60 and 240 FPS. Dive stop at 240 FPS matches 60 FPS within 0.06 u. | still: main 9681/9683, #115 9682/9687. Dive: main 9607, #115 9608/9709, 60 FPS 9649/9650. Repeats: main 9741/9742, #115 9746 |
| G-54 | After teleporting onto an overlapping actor, the player slides to a different spot than on Retail. | 1522.71, 2473.63 vs 1523.76, 2477.12 (exactly Retail). | main 9601/9605 fail, #115 9606 pass. Repeat: #115 9724 |
| G-68 | After a swim next to a horse, the player hovers at the wrong height. | Z 530.03 vs 566.45 (Retail 567.3). | main 9609 fail, #115 9613 pass. Repeats: #115 9726, main 9727 |
| G-71 | A player standing still on the FortHomestead tower ledge slides off after turning. | 779.47 vs 797.92 (Retail about 797 to 799), before and after the turn. | main 9633/9688 fail, #115 9634/9689 pass |
| G-86 | High-arc arrows at 240 FPS land lower and short of where they land at 60 FPS. | 240 vs 60 FPS arrow frame: about 2,500 px differ on `main`, 26 px on #115. | 240 FPS: main 9620/9690, #115 9622/9691. 60 FPS: main 9662, #115 9666 |
| G-87 | At 240 FPS, surface settle in water is slower, pitched swimming drifts and cliff dives brake too fast. | 240 FPS end point 3496.66, -61.98 vs 3518.40, -77.98 (equals 60 FPS). | main 9623 fail (60 FPS: 9671), #115 9624 pass (60 FPS: 9672). Repeats: #115 9728, main 9729 |
| G-89 | At 240 FPS, a character stops moving almost at once (the freeze threshold is too high). | Moves 0.0005 u vs 4.906 u (equals 60 FPS). | main 9618 fail (60 FPS: 9660), #115 9619 pass (60 FPS: 9661). Repeats: #115 9730, main 9731 |
| G-90 | Knocking an NPC down at 240 FPS flings them into the air. | Flung in 6/6 runs on `main`, 0/6 on #115 (drops in place, as at 60 FPS). Screenshots checked. | 240 FPS: main 9635/9637/9639/9641/9705/9707, #115 9636/9638/9640/9642/9706/9708. 60 FPS: 9643/9644 |
| G-91 | Flying-state creatures would accelerate and land differently at high FPS. | Decided by reading the code: nothing in the vanilla game uses this state, so no run was possible. Each simulation tick now uses 1/60 s, so the flying state always steps at its 60 Hz reference. | none (code reading) |
| G-92 | Grabbing and holding an object at 240 FPS pulls it to the wrong height. | Grab height 66.45 vs 82.04 (equals 60 FPS). The wind part is not scripted. | main 9631 fail (60 FPS: 9651), #115 9632 pass (60 FPS: 9654). Repeats: #115 9732, main 9733 |
| G-93 | At 240 FPS, characters brake in midair and slide down slopes differently. | Landing 1031.70 vs 1023.90. Slope 1942.72, 439.45 vs 1961.90, 425.58. #115 equals 60 FPS in both. | 93a: main 9614 (60 FPS: 9655), #115 9615 (60 FPS: 9656). 93b: main 9616 (60 FPS: 9658), #115 9617 (60 FPS: 9659). Repeats: 93a #115 9734, main 9735. 93b #115 9736, main 9737 |

Except where noted, repeat runs gave identical values and no verdict changed.

### Still frame-rate dependent: G-88

Walking into an NPC to push them still depends on FPS. It is now the other way round: the push goes about 20% further at 144 and 240 FPS than at 60 FPS.

- #115: 30.23 u at 144 and 240 FPS, vs 25.12 u at 60 FPS.
- `main` at 240 FPS: 17.44 u.
- The 240 FPS value was the same on 3 runs.
- Run IDs: #115 9626/9692/9696 (240 FPS), 9700 (144 FPS), 9677 (60 FPS). `main` 9625/9697 (240 FPS), 9701 (144 FPS), 9673 (60 FPS).
- The repro script's pass check is `@expect $start - 00185fe1.GetPos X >= 22`. `main`'s 17.44 fails it, but #115's 30.23 and 25.12 both pass, so the script cannot see the 20% gap. I compared the numbers by hand.

### The old #100 fixes this PR removes are still fine (G-85, G-94, G-95)

All three were re-checked on #115 at 240 and 60 FPS, 2 runs each.

- **G-85 (trap damage):** health lost in 3.2 s in six gas clouds is 6.80 at 240 FPS and 6.76 at 60 FPS on #115 (V#9779, 9781 vs 9780, 9782). `main` with #100 gives the same, 6.80 vs 6.76 (V#9775, 9777 vs 9776, 9778).
- **G-94 (turn-in-place animation):** `s_look_around`, 240 vs 60 FPS shots, mean grey-level difference / pixels over 40. #115: 0.33 to 1.89 / 0 to 33 px (V#9767, 9773 vs 9768, 9774). `main` with #100: 1.19 to 2.52 / 65 to 286 px (V#9755, 9761 vs 9756, 9762).
- **G-95 (chase camera):** `s_phys_chase_cam_lerp`, mean difference 240 vs 60 FPS. #115: 1.09 or less (V#9765, 9771 vs 9766, 9772), and the brazier sits in the same place. `main` with #100: 7.4 to 28.9 (V#9753, 9759 vs 9754, 9760).
- **Side note:** on `main` at 240 FPS the camera still trails the 60 FPS position by about 25 px in the first shot after a console `SetAngle` whip. #115 fixes that.

### G-127 (minor): flames animate at 60 Hz above 60 FPS

Brazier and particle flames change only on frames that run a simulation tick, so at 240 FPS they look like 60 FPS animation. In 16 still-camera screenshots, 4 of 15 successive pairs were unchanged on #115 (V#9749, 9751) vs 0 of 15 on `main` (V#9750, 9748). Both repeats were identical. Nothing is missing or wrong in the content. Tested at 240 FPS only.

### G-124

Combined with #113, this PR makes #113's tree wind race much more frequent. Details are on #113.

### Improved by this PR: doors and activators freezing after long play (G-131)

Long sessions eventually freeze door, container and activator animations. The cause is the cell animation clock `fCellAppTime`, a 32-bit float that stops advancing once each step falls below its precision. On `main` the step is one frame, so at 240 FPS doors freeze after about 36 hours of play time. This PR advances the clock once per fixed 60 Hz tick (`UpdateCellAnimations` runs inside the tick loop), so at any frame rate the freeze point returns to the original game's, about 145 hours.

That explains why the A-Bomb repro (`docs/repro/pr115/10_cell_apptime_abomb_door_freeze.txt`, which pushes the clock to about 150,000 s) freezes doors on `main` at 240 FPS and passes on this PR. The original game's 145-hour freeze remains. Fixing it needs the separate `fCellAppTime` precision fix, not this PR.

### Not checked

- G-85: no pre-#100 build with `@repro` was run as a positive control. An earlier 10-health version killed the player on every build, so it is not used.
- Some old script targets are outdated. G-35's `-64.90` and G-86's "arrow in the top of the beam" picture are not reproduced on either build. Those two were decided against 60 FPS and Retail's earlier numbers.
- Camera, actor animation and UI cadence on #115 were not covered, apart from what the G-94, G-95 and G-127 shots show.
- G-127 was checked at 240 FPS only, not 144.
- These results are for #115 `f896df4`. They should be re-run if the head changes or when it merges.

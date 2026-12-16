# Nine #16-targeted scenarios: main (151) vs #16 (175) vs full stack (207) vs Retail

Scenarios `s_pr16_*` from worktree `E:\ViblivionQA\worktrees\wt_pr16_coverage` (branch `qa/pr16-coverage`, nothing committed there; the burst scenario below is an uncommitted addition).
All runs: `--shim --weather-sync`, new2 shim (`VIBQA_SHIM_DLL=E:\ViblivionQA\scratch\shim_skew\new2\vib_sdl2_shim.dll`), 60 / 240 / 144 Hz, 4 games at a time. Sweep reports `sweep_<build>_<fps>.json`; `table.py` rebuilds the table; `imgtool.py` per-frame diffs/montages; images in `img\`.
Retail goldens: R#10356 dusk, R#10481 menu, R#10381 quicksave, R#10392 fp_equip, R#10377 night, R#10445 wait, R#10429 dialogue, R#10411 mouselook, R#10504 chameleon.
No `status='running'` rows left. 175/207 reruns at 60 FPS reproduce to <=0.1 pp (deterministic); main moves up to ~2 pp between runs on mouselook and menu_midair.

## Headline % vs Retail (main / 175 / 207), run IDs in sweep JSONs

| Scenario | 60 FPS | 240 FPS | 144 FPS |
|---|---|---|---|
| dusk_lights_cell_cross | 99.7 / 94.3 / 94.4 (rerun main 98.6) | 87.3 / 94.7 / 94.8 | 90.6 / 93.1 / 93.1 |
| menu_midair_motion | 98.7 / 94.5 / 94.6 (rerun main 99.5) | 82.7 / 89.2 / 89.3 | 85.2 / **80.2 / 80.1** |
| quicksave_motion | 92.7 / 88.3 / 88.6 | 72.7 / 82.6 / 82.7 | 73.5 / 82.7 / 82.4 |
| fp_equip_view_churn | 93.6 / 89.3 / 91.2 | 72.5 / 89.3 / 88.3 | 74.2 / 89.8 / 87.8 |
| night_torch_terrain | 96.3 / 95.5 / 95.4 | 84.0 / 95.2 / 95.3 | 81.6 / 90.3 / 90.2 |
| wait_timescale_city | 98.0 / 97.8 / 97.8 | 91.1 / 98.5 / 98.5 | 92.2 / 96.5 / 96.5 |
| dialogue_exit_head | 99.2 / 98.9 / 98.3 | 75.2 / 97.8 / 97.9 | 75.8 / 92.2 / 91.9 |
| mouselook_pan | 97.2 (rerun 99.1) / 90.7 / 90.6 | 78.3 / 89.4 / 89.4 | 68.9 / 80.3 / 80.3 |
| chameleon_swim_refraction | 79.9 / 90.9 / 92.0 | 78.3 / 90.8 / 90.8 | 77.9 / 91.8 / 91.8 |

Summary: at 240 FPS the stack and #16 beat main on all 9 (by 3 to 25 pp); at 144 FPS on 8 of 9 (menu_midair_motion is -5 pp). At 60 FPS (where #115's tick does nothing visible except timing/phase) 175/207 are 4 to 6.5 pp worse than main on dusk, menu_midair, quicksave, fp_equip (175 only), mouselook. 207 is no worse than 175 anywhere beyond 2 pp, and better on fp_equip (+1.9 at 60). Nothing crashed or timed out. No "Loading area..." in any dusk shot on any build (main, 175 or 207).

## Findings

1. **mouselook_pan 60 FPS, -6.5 pp: #115 (not the render thread, not the harness).**
   The offset is only in the 3rd-person POV-held zoom shots (f2327, f2427: mean pixel diff vs Retail 15.9 / 14.6 on 175, 207, 147 (V#10734) vs 0.9 on main and #113 alone 165 (V#10732)). Earlier shots (pans) are within ~1-3 on all builds. Image: `img\zoom_f02327_retail_151_147_175_207.png` (camera framing lower/shifted, persists to the end of the script). Not a frame offset: state yaw/pos match main at k=0 (mean pos diff 0.1 vs 35 u at k=+-1 frame); inputs (`IN f=` lines) identical on all builds; 175 with `VIBQA_RT_SHOT_SYNC=0` (V#10707) and on the old shim (V#10710) show the same offset; main is clean on old and new shim. End state pitch 0.252 (175/207/147) vs 0.264 (main/Retail) from frame 1534: #115's sub-tick look applies the look input differently. Candidate: #115 `a3897c6`/`f896df4` controls look path. Class: introduced by #115 (carried by #16), cause of image shift not yet traced.
   Burst check (the lead's question), `s_pr16_mouselook_burst` R#10727 vs V#10731 (151), 10726 (165), 10728 (210, RenderThread=0), 10729 (175), 10730 (207): one shot per frame around the end of the 3P walking pan (burst frames 2189..2220). All builds match Retail's frame-to-frame motion exactly (12.5, 12.7, 12.9, 8.6, ... 2.2) and the best Retail frame match is offset 0 on 30/32 frames: no one-frame latency from the render thread; 165 == 210. All of 165/175/207/210 sit ~1 pp above main (1.8-2.4 vs 0.7-1.1), a constant, not a lag. So the render thread is not the cause here.
2. **dusk_lights_cell_cross, menu_midair_motion, quicksave_motion 60 FPS (-4 to -5 pp):** shots show a small camera pose/framing offset only (dusk f1637..f1745 diff 6.1 vs 0.9; menu f2053-f2212 diff ~6 vs 1.4); no missing arms, lighting or stuck motion; state track positions within ~3 u of main everywhere (no frame shift). Same class as 1 (#115 timing/camera phase), not bisected. Reruns identical on 175/207, so not noise. Quicksave: both F9 loads restore the save point; shot f3009 diff 14.1 vs 4.8 (camera/foliage framing). Images: `img\dusk_lights_cell_cross_60_f01637.png`, `img\menu_midair_motion_60_f02183.png`, `img\quicksave_motion_60_f03009.png`.
3. **fp_equip_view_churn 60 FPS:** 175 -4.3 pp, 207 -2.4 pp. 207 matches Retail on the bow-arm pose at f2159 and f3641 (diff 1.6 / 6.5) where main and 175 do not (7.7 / 44.1); the rest is the same camera offset. Image `img\fp_equip_view_churn_60_f03641.png`. Stack improves on #16 alone (fixes in #17/#18/#21 candidate; not bisected).
4. **menu_midair_motion 144 FPS, -5 pp (175 and 207 equal):** the only FPS where #16 loses to main at a rate above 60; 175 and 207 score identically, shots after the Tab/Esc menus (f1688, f1733, f2053) diff 19-20 vs 6-17 on main. Single run, not repeated; not looked at frame by frame. Unverified; candidate: #115 menu-exit step clamp (row 19 of the coverage report).
5. **chameleon_swim_refraction: improved by #16.** Main (151) is DIVERGED (80/78/78 at 60/240/144): camera is underwater in the Chameleon swim shots (f2056 diff 56, f2101 72) where Retail stays above the surface. 175 and 207 match Retail there (diff 3.6-5.9). Consistent at 3 frame rates. Class: main bug fixed by #16 (likely #115 chase-camera/clip rewrite); the smoke note's "unconfirmed, not tracked" can be upgraded to tracked as a main issue fixed by #16.
6. **night_torch_terrain, wait_timescale_city, dialogue_exit_head:** within 1 pp of main at 60; much better at 240/144. No visible defect found in the sampled shots (not every frame inspected). Point-lit terrain (LandFuseP) matched Retail: no issue.
7. **No crash, no Loading-area flash, no quit crash** in any of the 27 sweep results (the G-137 quit-during-wait case was not re-run here).

## Classification
- Introduced by #115 (via #16), Retail-parity camera offset, player-visible only as a few degrees of camera framing: mouselook zoom (finding 1), dusk/menu/quicksave 60 FPS (2), menu_midair at 144 (4, unverified).
- Fixed by #16: chameleon/swim camera (5); every scenario at 240 FPS and 8/9 at 144; fp_equip bow-arm pose in the stack (3).
- Render thread (#113): ruled out for 1 (165 == main, 210 == 165 in the burst).
- Harness: ruled out for 1 (shot-sync off, old shim, state-track k=0, input logs identical).
- Noise: main moves up to 2 pp between runs on mouselook/menu_midair; quicksave/fp_equip gaps are the sturdiest.

## Not done
- `compare-builds --no-run` per FPS (the numbers come from the sweep reports, same runs).
- Bisect of the 60 FPS camera offset to a #115 commit; images for 240/144 scenarios other than the 60 FPS ones; side-by-sides use Retail/main/175/207 at 60 FPS only.
- Plain-exe (unshimmed) real-clock checks.

## 60 FPS gaps traced (2026-12-16)

All three gaps bisect to #115 alone:

| Scenario | #113 alone (165) | #115 alone (147) | stack, 16667 µs tick (211) |
|---|---|---|---|
| dusk | 99.73 | 94.33 | 94.54 / 95.30 |
| menu | 99.53 | 94.55 | 99.27 / 99.34 |
| quicksave | 92.13 | 88.83 | 91.66 / 91.66 |

Runs: V#10824–10826 (147), V#10827–10829 (165), V#10834–10839 (211). None is a game defect.

- **Dusk walk, #115 tick placement:**
  - On #115 the walk start needs 4 slow frames instead of 3, a 2.83 u lag. Main shows the same 4 frames on the second walk, when its 16/17/17/16 ms phase lines up.
  - The 16667 µs tick does not change it.
- **Menu mid-jump, systematic precision boundary (G-67/H-109 class):**
  - The airborne speed from the take-off frame is 176 u/s on #115 against 180 on main and Retail. The gap is 1.0 u at Esc and 2.0 u after landing.
  - The 16667 µs tick removes it.
- **Quicksave while moving, same class:**
  - The Fire Ball release runs about 2 frames late on #115 (shot f1939: the ball is still in the hand). That moves a one-frame movement stall from frame 1111 (main and Retail) to 1114, and from 1926 to 1929 after F9.
  - A probe with no saves reproduces it (V#10832 vs V#10833).
  - The 16667 µs tick restores 1111/1927.
- **Shifting the input does not help:**
  - Moving the jump, cast or W press by ±1 frame leaves #115 builds below main in every case. Retail goldens R#10843–10856; variants V#10857–10865 (147) and V#10869–10877 (164).
  - The shifted scripts are kept locally in `E:\ViblivionQA\scratch\offsets\`.
- **Likely mechanism (not instrumented):** animation blend lengths are multiples of 1/30 s (`Animation.cpp`). The end test is `fTime < m_fEndTime`, and sums of exact `1/60` steps tie with those ends.
- **16667 µs tick:** not proposed as a fix. It matches the harness's stand-in Retail clock, so its gain may not hold on real displays. A tick slightly longer than a 60 Hz frame also drops one tick about every 14 minutes at 60 FPS. That is a design choice for #115's author.
# Fork #16 full stack: targeted testing, 2026-12-16

> **Upstream status · 2026-12-20** — This report covers the historical build 207 stack. [#113](https://github.com/new-coke/viblivion/pull/113) (`94508f4`) includes the fixes for ~~[G-124](../../issues/G-124/README.md)~~, ~~[G-126](../../issues/G-126/README.md)~~ and ~~[G-136](../../issues/G-136/README.md)~~. The `s_pr81_icmarket_flicker` prototype went from 4/4 loading messages to 0/4 (V#10187 vs V#10237 and repeats). [G-139](../../issues/G-139/README.md) remains open. [#139](https://github.com/new-coke/viblivion/pull/139) (`0e99f53`) covers ~~[G-131](../../issues/G-131/README.md)~~. The ~~[G-135](../../issues/G-135/README.md)~~ reload regression was confined to the earlier fork. ~~[G-134](../../issues/G-134/README.md)~~ is covered by open [#115](https://github.com/new-coke/viblivion/pull/115) (`8d0775e`).

**Stack:** fork test PR [gnarlyman/viblivion#22](https://github.com/gnarlyman/viblivion/pull/22), `test/pr16-full-stack` `8fae465`, build 207 = #16 `10386f2` + upstream `main` `04cedf5` (brings #112) + #17 (G-131/G-135) + #18 (G-134) + #117 + #21 (G-136). The G-137 fix (#23) is not in it.
**Harness:** every viblivion run used the H-280 shim (main-thread frame clock), so #113 builds are scored on the right frames. Comparisons are against Retail goldens; `main` = build 151.

## What was run
1. **All confirmed scenarios at 60 FPS** on 207 and 151, plus 12 physics/high-FPS scenarios at 240 FPS: [`sweep_README.md`](sweep_README.md).
2. **Bisect of the 12 scenarios where 207 scored worse than `main`**, using #16, #113 alone, #115 alone, #16 + each fix, a render-thread-off build and a fixed-step build: [`bisect_README.md`](bisect_README.md).
3. **Nine new `s_pr16_*` scenarios** aimed at what #16 changes (see [`../pr16_change_coverage.md`](../pr16_change_coverage.md)), on 151, 175 and 207 at 60, 144 and 240 FPS: [`new_scenarios_README.md`](new_scenarios_README.md).

## Results
- **No crashes, hangs or timeouts** on 207 in any run. No "Loading area..." on any dusk walk across a cell border.
- **High FPS:** the stack beats `main` against Retail on 11 of 12 physics scenarios at 240 FPS, and on all nine new scenarios at 240 FPS and 8 of 9 at 144 FPS (by 3–25 pp). That is #115 working as intended.
- **60 FPS, 12 regressions vs `main`, three causes:**
  1. **#115's fixed 1/60 s tick (9 scenarios).** Taps, clicks and pushes land one frame differently from Retail's 17/17/16 ms clock (G-67 / H-109 class): a 6-frame W tap stops dead instead of gliding 4.9 u, a dismiss click arrives before the hunger box opens. Not a player defect; a parity cost of #115's design. A 16667 µs step (scratch 211) recovers two of them. Fix the scenarios' timing rather than the game. Pictures: [`g1_death_load_f3460.png`](g1_death_load_f3460.png), [`g1_vampire_f5327.png`](g1_vampire_f5327.png), [`g1_vampire_f5327_step16667.png`](g1_vampire_f5327_step16667.png).
  2. **#113's render thread, frames after a console turn:** filed as [G-139](../../issues/G-139/README.md). Picture: [`g2_pr81_f1827_rt0.png`](g2_pr81_f1827_rt0.png).
  3. **#17 (G-131 fix):** `s_unlocked_fps_240hz_simulation_parity` at 60 FPS drops 96.7 → 89.9 %; noted on the G-131 row. Picture: [`g3_240hz_f4637.png`](g3_240hz_f4637.png).
- **New scenarios at 60 FPS:** #16 and the stack trail `main` by 4–6.5 pp on the dusk walk, menu mid-jump, quicksave and mouse-look (reruns within 0.1 pp). The mouse-look gap is a real #115 camera difference, filed as [G-138](../../issues/G-138/README.md); the others show the same kind of small framing offset and were not bisected.
- **Fixed by the stack:** `s_pr16_chameleon_swim_refraction` (`main` puts the camera under water: G-35, fixed by #115), and the first-person bow-arm pose in `s_pr16_fp_equip_view_churn` matches Retail on 207 only.
- **Found on `main` while writing the scenarios:** [G-137](../../issues/G-137/README.md), a crash on quit during a wait (original game bug, fix in fork PR #23).

## Not done
- Unshimmed real-clock runs (true main/render-thread overlap only happens without the shim).
- `menu_midair_motion` at 144 FPS (-5 pp, one run) not examined.
- Bisect of the dusk / menu / quicksave 60 FPS offsets.
- The other images named in the three sub-reports stay in the local notes folders (`E:\ViblivionQA\notes\pr16_full\`, `E:\ViblivionQA\notes\pr16_new\`).

# G-199: native Blockhead leaves the race menu camera at the vanilla distance

**Status:** OPEN. Affects native Blockhead only ([fork #73](https://github.com/gnarlyman/viblivion/pull/73), build 360). Without mods, viblivion matches Retail.

With the real 32-bit `Blockhead.dll`, the race menu opens with the camera closer to the face. Native Blockhead keeps the vanilla distance until a movement key is pressed.

![Retail: vanilla, Blockhead, Blockhead with the poser off, Blockhead with extra typed W keys](retail_controls.jpg)

| Retail run | Setup | Difference from vanilla Retail `R#13906` (frames 1139 / 1301 / 2405) |
|---|---|---|
| `R#13970` | Blockhead | 13.70 / 11.55 / 19.31 |
| `R#13995` | Blockhead, `[RaceMenuPoser] Enabled=0` | 0.00 / 0.00 / 0.00 |
| `R#13998` | Blockhead, 13 extra `w` typed before the menu | same as `R#13970` |

- viblivion 360 vs vanilla Retail: 0.42 / 0.37 / 0.55 without mods (`V#13978`), 0.37 / 0.33 / 0.49 with Blockhead staged (`V#13980`).
- With OCOv2, in [`s_ocov2_cities_and_racemenu`](../../../scenarios/scripts/s_ocov2_cities_and_racemenu.txt): 26.5 to 34.8% of pixels off by more than 24 (`R#14012`, `V#14010`). With the feature off in Retail: 0.02 to 0.06% (`R#14007`, `V#13962`).
- The camera moves, the FOV does not change: the face is about 1.52x larger and the background is not.
- Retail with Blockhead does not keep the face centred. Over 75 idle frames the face drifts about 25 px left (`R#14015`, frames 4300 to 4375). In viblivion it stays within 1 px (`V#14016`).
- Second gap: hold W or S for 10 frames, then change race. Retail returns to its Blockhead default view by frame 1301 (`R#13996`, `R#13997`). viblivion keeps the moved camera to at least frame 2405 (`V#14003`, `V#14004`).

![Retail and viblivion after holding W or S](hold_keys.jpg)

## Next

- Measure the default offset of the real DLL, then add it to `docs/specs/obse_blockhead_spec.md` section 4 and to `BlockheadRaceMenuPoserTick` (`src/OBSE/Ext_Blockhead.cpp`).
- Find which menu event resets the view in Retail.

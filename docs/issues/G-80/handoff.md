# G-80 hand-off: `SetLight3x` swaps the HDR and point-light branches

> **Outcome:** handed off 2026-12-08; merged upstream as [PR #91](https://github.com/new-coke/viblivion/pull/91) (`0b778b1`). Kept as the record of the diagnosis.


**Status:** root cause found and fix verified locally. No upstream PR yet.
**Domain:** Game Issue. Vanilla byte-match (decompilation mismatch); visible as rendering / shader.
**Visible effect:** in HDR, alpha-blended, normal-mapped meshes lit by the sun get about 23% too little sunlight. That covers hair, thatch eave fringes, and probably banners and leaves (inferred).
**Fix:** [`setlight3x_fix.diff`](setlight3x_fix.diff). One function, two lines. Made against `589d9b0`; applies to current `main` `3ece977` with `git apply --ignore-whitespace` (CRLF source). The bug is still on `main`, checked at `src/BSShader/BSShaderLightingProperty.cpp:551-561`.

## Root cause
**Why only these meshes:** alpha-blended geometry gets shader type 0x1A from `GetGeometryShaderType` and renders through `Lighting30Shader`. Its sun colour is set by `SetLight3x`. Opaque geometry uses `ShadowLightShader`, which is correct.

**The two branches swapped.** The tail of viblivion's `SetLight3x` reads:
```cpp
if (BSShaderManager::bHDR) { if (fTint > 1.0f) colour = BLACK; }
else if (bFlag && !g_bHDRPassSelect) colour *= BSShaderManager::fSunlightDimmer;
```
`bHDR` and `bFlag` (`bPointLight`) are swapped. With HDR on, the sun never gets `fSunlightDimmer` (1.3).

**What Retail does** (`0x007EDCD0`, disassembly):
- It branches on `bPointLight` (`[ebp+0xFC]`, at `0x007EE088` and `0x007EE124`).
- The sun branch (`0x007EE150–0x007EE16D`) checks `bHDR` (`0xB43070`) and `!g_bHDRPassSelect` (`0xB43074`).
- It then multiplies by `fSunlightDimmer` (`0xB42F4C`) through `NiColor::operator*=` (`0x69DD70`).

**The sibling is already right:** `SetLight1x2x` (`0x007ED6C0`, viblivion around line 647) has the same tail in the correct order.

**Traced constants** (instrumented build 79, V#5805, per-draw shader hashes and constants):
- The roof (draw #85) and eave (#568–584) have the same sun direction and ambient.
- But the eave's `LightData[0]` is (1.0, 0.9451, 0.8745), while the roof's `PSLightColor` is (1.3, 1.2286, 1.1369).
- The ratio is 0.769 = 1/1.3. That matches the measured R/G/B loss of .838 / .849 / .870 once ambient is included.

**Ruled out (verified):** `vFace`, the Vulkan winding / cull mapping, and the alpha test.

## Fix
Swap the two conditions, so the tail matches `SetLight1x2x`: point lights take the black-out test and the sun takes the HDR sunlight dimmer. See [`setlight3x_fix.diff`](setlight3x_fix.diff).

## Verification
| Check | Runs | Result |
|---|---|---|
| Thatch eave, one run | V#5830 (fix) and V#5594 (`main`) vs R#5513, f1764 | eave Δ −30.3 → −1.07; R/G/B ratio .991 / .994 / .998; pixels > 25 levels off: 1,723 → 28 |
| Wide, all 69 confirmed scenarios, two passes | build 80 = `589d9b0` + this diff, batches 419 / 424, vs build 63 | mean headline 95.56 → 95.75 (+0.20); raw visual +0.33 |

**Consistent gains** (raw visual, both passes):
- `s_wave4_bound_summon_fog_saveload` +3.7
- `s_script_actor_queries` +1.5 (Weye eave)
- `s_render_debug_cmds` +1.4 (thatch)
- `s_cell_tour` +1.3 (hair)

**Sunlit hair now matches Retail exactly.** `s_cell_tour` f2550, region mean:

| Run | Region mean (R/G/B) |
|---|---|
| Retail R#5548 | 178.8 / 126.2 / 86.3 |
| `main` V#5618 | 143.5 / 100.3 / 71.7 (0.80×) |
| Fix V#5887 | 179.0 / 126.3 / 86.4 |

**No regression attributable to the fix.** The only consistent loss, a skill tooltip in `s_progression_21skills_levelup`, flips between builds regardless of this fix (H-180).

**Evidence:**
- [`G-80_eave_f1764_R5513_V5594_V5830_fixdiff.png`](G-80_eave_f1764_R5513_V5594_V5830_fixdiff.png): Weye eave at f1764, left to right: Retail R#5513, `main` V#5594 (eave visibly darker), fixed V#5830, then |fixed − Retail| × 4 (the eave band is gone; only foliage noise is left on the right).
- [`G-80_hair_cell_tour_f2550_R5548_V5618_V5887.png`](G-80_hair_cell_tour_f2550_R5548_V5618_V5887.png): hair, left to right: Retail, `main`, fixed.

## Standalone repro (`Oblivion64.exe` only, HDR on)
1. `coc WeyeExterior`.
2. Turn about 30° left, toward the thatched farmhouse uphill (`Farmhouse03`, REFR `00031385`).
3. The sunlit front of the thatch eave roll is darker than the thatch of the roof above it. On Retail they match.
4. Any NPC with blonde or light hair in direct sun also shows it: the hair is visibly duller than on Retail.

## Reproduced by (viblivion-qa)
| Scenario | Shows |
|---|---|
| [`s_actor_script_cmds`](https://github.com/gnarlyman/viblivion-qa/blob/9fd43cb9e28138755a536d2ec20d4520951f1cb7/scenarios/scripts/s_actor_script_cmds.txt) | eave at f1764: R#5513 vs V#5594 (`main`) and V#5830 (fix) |
| [`s_script_actor_queries`](https://github.com/gnarlyman/viblivion-qa/blob/9fd43cb9e28138755a536d2ec20d4520951f1cb7/scenarios/scripts/s_script_actor_queries.txt) | eave in 21 of 24 shots: R#5447 vs V#5585 / V#5648 |
| [`s_cell_tour`](https://github.com/gnarlyman/viblivion-qa/blob/9fd43cb9e28138755a536d2ec20d4520951f1cb7/scenarios/scripts/s_cell_tour.txt) | hair at f2550: R#5548 vs V#5618 (`main`) and V#5887 (fix) |

## Related, separate
**G-84:** the point-light black-out in the same tail tests `fShadowLODDimmer > 1.0`, where Retail tests `afScale < 1.0`. It was found by reading the assembly and has not been built or tested. It is not part of this diff.

Full history: the G-80 row in [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md).

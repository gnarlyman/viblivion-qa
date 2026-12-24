# H-516: Retail ran a private build of Blockhead, not a release

**Status:** fixed in [QA #55](https://github.com/gnarlyman/viblivion-qa/pull/55). The two OCOv2 scenarios now use the pinned Nexus release. Earlier results stay valid.

Retail loaded `<artifacts_root>\obse_retail\Plugins\Blockhead.dll`, which somebody had copied there by hand. It matches none of the 11 releases from 8.0 to 11.1 on [Nexus](https://www.nexusmods.com/oblivion/mods/43752?tab=files). Where it was built is not recorded.

| | Hand-copied | Nexus 11.1 |
|---|---|---|
| File version | 11.1.10.1224 | 11.1.5.1221 |
| Compiled (UTC) | 2026-12-24 09:36 | 2021-12-20 23:42 |
| Build in `obse.log` | `0B014C8A` | `0B014C55`, the [published 11.1](../../specs/obse_blockhead_spec.md) |
| Size | 429,568 | 401,920 |
| SHA-256 | `300698470df33100...` | `f85ff22386c5c149...` |

## Effect: none

Retail with the hand-copied DLL against Retail with the release. "Identical" means no pixel differs.

| Scenario | Runs | Result |
|---|---|---|
| [`s_ocov2_races_and_ages`](../../../scenarios/scripts/s_ocov2_races_and_ages.txt) | `R#14032`, `R#14042` | 12 of 12 shots identical |
| [`s_ocov2_cities_and_racemenu`](../../../scenarios/scripts/s_ocov2_cities_and_racemenu.txt) | `R#14031`, `R#14041` | 7 of 7 shots identical |
| [`s_alivewaters_underwater_fish`](../../../scenarios/scripts/s_alivewaters_underwater_fish.txt), hand-made folder against Nexus | `R#14029`, `R#14040` | 24 of 24 shots identical |

The race menu shots are among them, so [G-199](../G-199/README.md) holds for the release too. Its runs without OCOv2, and those with held W and S keys, were not repeated.

## Fix

`blockhead` is pinned in `scenarios/mods.json` with the SHA-256 of its DLL, and both scenarios list it in `mods`. A pinned DLL is used before a hand-copied one, and every run records its hash.

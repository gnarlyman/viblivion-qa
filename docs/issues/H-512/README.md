# H-512: Retail ignored mod files that replace archived files

**Status:** fixed in [QA #49](https://github.com/gnarlyman/viblivion-qa/pull/49). It affected Retail captures of scenarios with `mod_overlays`.

The Retail sandbox links the game's `.bsa` archives with file symlinks. A new link is dated at sandbox creation. Retail reads the date of the link, viblivion the date of the target. The engine's rule is "a loose file wins if it is newer than the archive", so in Retail every mod file that replaces an archived file lost. For OCOv2 that is 4,026 of its 5,483 files.

![Retail before the fix, Retail with later mod dates, viblivion 360](faces.jpg)

## Cause

| File | Date Retail saw | Real date |
|---|---|---|
| `Oblivion - Meshes.bsa` (link, `retail_run_13997`) | 2026-12-24 10:45:57 | 2026-10-11 |
| OCOv2 files | 2026-12-24 02:32 | 2026-12-24 02:32 |

Mean face difference for Dreth / Alves / Uriel (OCOv2 and Blockhead):

| Comparison | Result |
|---|---|
| viblivion `V#13975` vs Retail `R#13968` | 6.26 / 7.16 / 13.15 |
| viblivion `V#13975` vs Retail with the same mod files dated 2027 `R#14006` | 1.65 / 1.82 / 1.75 |
| No mods, `V#13976` vs `R#13966` | 0.80 / 1.61 / 1.71 |
| Retail with those files removed `R#13999` vs `R#13968` | 0.00 / 0.00 / 0.00 |

The link-date reading is inferred from these dates and from the fix working. It was not traced inside `Oblivion.exe`.

## Fix

- `sandbox.py` gives each file link the date of its target. The target is not touched.
- Retail captures now record `overlay_link_dates` for scenarios with mod files or OBSE plugins, so their older captures count as stale. All other captures stay valid.

## Result

Share of pixels off by more than 24, viblivion build 360 against Retail:

| Scenario | Before | After |
|---|---|---|
| [`s_ocov2_races_and_ages`](../../../scenarios/scripts/s_ocov2_races_and_ages.txt), 12 portraits | 0.59 to 2.21% (`R#13900`, `V#13902`) | 0.01 to 0.30% (`R#14009`, `V#14013`) |
| [`s_ocov2_cities_and_racemenu`](../../../scenarios/scripts/s_ocov2_cities_and_racemenu.txt), Jauffre | 1.27% (`R#13961`, `V#13962`) | 0.01% (`R#14012`, `V#14010`) |
| Same, 3 Chorrol shots | 3.26 to 3.98% | 2.54 to 3.22%, mostly tree leaves |
| Same, 3 race menu shots | 26.6 to 34.8% | 26.5 to 34.8%, the camera distance of [G-199](../G-199/README.md) |

With the Blockhead camera feature also off in Retail (`R#14007`), the race menu shots differ by 0.02 to 0.06%.

`s_alivewaters_underwater_fish` did not change: no pixel in its 24 shots is off by more than 24 (`R#13763`, `R#14011`). Its only replacing file, `seaweed01.dds`, is dated 2006, older than the archive. Retail still ignores it, as the game's own rule says.

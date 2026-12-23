# AI-365: No mapped way off the upper platform in the Imperial Subterrane

**Domain:** AI Play / navigation (`src/vibqa/play/navgrid.py`)
**Status:** Fixed in the QA working tree, confirmed live once.

## What happened

- `nat_01_c` (from `nat_01_b_t01967`, `natural_03`) reached the upper platform in cell `00022288` and could not get down to Baurus. It made about 35 model turns at one wall, near `[1746, 4459, -674]`, until it was stopped.
- Every `go_to`, `travel` and `follow` walked west into that wall and ended `stuck`.

## Cause

- The game's own pathgrid has the platform as an island. The nearest lower nodes (67, 68) are about 200 units west, behind the wall.
- The real way down is a staircase to the north. Earlier runs (`NG_v3_02`, `NG_v3_03`, `NG_models_terra_01` and others) hit the same wall and only found the stairs by sidestepping. `NG_nav_full_02` walked them without getting stuck.

## Fix

- `navgrid.KNOWN_LINKS` adds the stairs as walked by `NG_nav_full_02`, joined to the grid at both ends. The cached grid file is unchanged.
- A link is skipped if either end is not within 48 units of a node.

## Evidence

- Offline, the old grid returned no route to the lower floor. The new one goes down the stairs.
- Live, `nat_01_d` (from `nat_01_c_t00130`, `natural_04`) got from the entrance to Baurus in one `go_to` and one `follow`.
- Test: `test_a_known_link_joins_a_platform_to_the_floor_below`.

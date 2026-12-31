# In front of a far door the character looks past it, and a spot off every path leads everywhere

**Domain:** Harness / AI play (`play/vision.py`, `play/floorroute.py`). Not a game issue.
**Found by:** soak incident #395, `vanilla_new_knight_035` (Mograsha), plane of the Chorrol gate (worldspace 0003F551).

## What happened
Mograsha crossed 12,000 units to Door 0001485A (The Fume Vaults), a cave on an isle in the lava, and stood 35 units from it. The walk ended `at_door`, but the crosshair lay on the rock beside it (static 00014857). The door was never used. The next search led "on foot" to Door to Portals of Natural Disaster 00046C9D, 18,000 units away behind the shut great gates. Mograsha walked into the lava, got stuck at a rock, and the session ended "stalled" after 18 decisions.

## Two causes
1. `vision.approach` walks to the approach spot of a door that is not loaded yet, and nothing turned the character to the door on arrival. A door that is loaded from the start is approached with `go_to`, which aims.
2. No path comes within 6,877 units of that isle. `floorroute._on_land` gave None for its place, and None counts as "may hang together with anything". So from the isle, and through it from inside the main tower, every door of the plane was "on foot".

## Fix
1. `approach`: when the walk ends at a door that is loaded by now and not under the crosshair, `go_to` faces it.
2. `_on_land`: a spot with no path within `LAND_XY` belongs to the part of the nearest path. A spot at another height than the paths near it stays unknown (balconies).

Checked on all 1,241 pairs of doors in the 21 planes: 116 change, all in this plane. 89 false ways on foot, out through the shut gates, are gone. From the isle to the Sigil Stone the way now leads through Eruption (0004744F) and its gate switch.

## 2026-12-31: merged, lab
Lab `lab_isle1` from `vanilla_new_knight_035_t05663`: Mograsha walked to the isle and through the door. From the isle the way to the Sigil Stone leads to Earthquake (00047430), no longer to 00046C9D through the lava. The door was already under the crosshair on arrival, so the facing step is covered by a unit test only. Not yet seen in a career.

# The way over a plane leads to a broken bridge: doors on tower bridges stood on no floor, and the lava guard did not know bridges

**Class:** AI play (harness). **Seen:** `vanilla_new_good_052`/`053` (Brienne, "Wastes of Oblivion" `0004A99F` before Leyawiin), incidents #570 and #563.

## What happened
Brienne was sent to the Door to Spindle Shrine `0004B6C4` on foot, and got "stuck" again and again at (68590, 54777) on a wide stone bridge.

## Causes
1. **The plan was wrong.** That door is on a bridge between two towers, 3,000 units above the land. `floorroute._spans` puts points on such bridges, but only where no path runs *higher* than the bridge. Here one does (by 426). So four doors stood on no known floor, and a place without a known floor counted as "walk there from anywhere". Even the plain entrance of the shrine was planned through that door.
2. **The guard did not know the bridge.** A fallen blade lies across the path. Free are 40 units at the rim, 160 from the path line. `lava.mind` calls a step safe only within 130 of a path, so it took the forward key every time.

3. **The tunnel was refused.** Behind the Nether Tunnels door lie the Hate Tunnels `00051893`. Their far exit `0005191C` is below a ledge 300 high. `navgrid.off_ledge` wanted a path point within 400 units of both ends; here the first ones are 530 away. So `travel` said "No connected path down", although the planner counted on that ledge (lab `lab_lava3`).

The bridge she was sent over ends broken over the lava 1,700 units further on (lab `lab_lava2`, seen on the picture and on the floor map).

## Fix
- `floorroute._spans`: a bridge end is a door with paths far below and none at its own height. A higher path no longer hides it. The four doors now stand on their bridges; the floor map finds a way over both (2,726 and 2,733 units).
- `lava`: a floor of the shape map over the lava is dry, and a step on a way found on those floors needs no extra room to stop.
- `navgrid`: a way by a known ledge may begin and end as far from the paths as any other route.

## Checked
- Planner on the real data, from Brienne's spot to `0004B6C4`. Before: "on foot, 16,762 units". After: Nether Tunnels `0004BCB8` - Worm Gut Channels - Mire of Ash - outside - Spindle Shrine `000531FB` - `0004BD13`.
- Lab `lab_lava2` (build 407): passed the strip at x 68515, y 54837-55030, and held back at the broken end.
- Lab `lab_lava3`: the survey says "via Nether Tunnels", and `travel` walked to that door in 676 frames.
- Of 107 doors outdoors in planes, 11 stood on no floor before, 7 after.

## Open
- 356 links of the outdoor paths have no way by the floor map in either direction, 17 of them were walked all the same. Idea: try such a link once and then drop it.
- The other 7 doors without a floor.
- "fruitless return" (#563) was said of the same door that was recommended as untried. With the right plan the door is the first step; the wording is not changed.

## Checked, part 2
Lab `lab_lava4` (build 407, real time) from Brienne's spot on the bridge: survey, `travel` to the Nether Tunnels door, in, survey, `travel`: down the ledge without a scratch (484 of 484 health) to 1,890 units before the far exit, where two spiders met her.

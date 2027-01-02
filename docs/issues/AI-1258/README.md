# A swimmer deep in a lake makes straight for the land and is held by the rock under it

**Domain:** AI play (harness). Not a game issue.

## Seen
`batch1_good_232` (Elara), steps 41-62, the lake under Hale in the Shivering Isles. With Buoyancy (water breathing) they were on its bed, 1,750 below the surface. `travel`/`go_to` to a place on the island ended `stuck` three times at 860-920 below the surface. In the last six sessions of each career 7 walks ended `stuck` under water, in two characters.

## Cause
Off the paths a swimmer looks straight at the goal, here 20 degrees up, and meets the slope of the island far below the surface. What follows when they are held up (jump, step aside) does nothing under water. Because of the spell the game reports no loss of air, so nothing sends them up either.

## Fix
`nav/walker.py` `comes_up`: in open water, with a goal above its surface and no path laid, first all the way up, then along the surface. If a rock is overhead: out from under it by `dive.to_air`, once a walk. Used by `_ToThing.pitch` too.

## Checked
Lab `lab_sw1` from `batch1_good_232_t02961`: from the bed (-21414, 66277, -1711) to Hale in one walk, 1,813 frames (30 s), not stuck.

# On a mountain she climbs to the same impassable rock again and again: the price of a barred way is smaller than the way round

**Class:** AI play (harness). **Seen:** `vanilla_new_evil_124` steps 32-53 (Veyrala on the way to Boethia's Shrine), found while AI-1284 was watched live.

## What happened
Since #591 the paths lead from the Doomed Mine up to the shrine. Veyrala got to (150073, 41471, 12629). The game's own path goes on from (150111, 41584) to (150272, 40960) over a rock that is too steep: the floor map has no way there either. She turned round, went down the whole mountain to (145147, 41353, 7753), and then climbed to the same rock again, at least four times in 20 steps, about 25,000 frames.

## Cause
`navgrid.block` prices a link she was stopped on at 600, and the second time at 4,000. It never gets dearer. The way round by the south is 25,000 units longer. So from the foot of the mountain the rock stayed the shorter way for ever. Measured on the real paths: with 4,000 the route leads over the rock from the top and from the foot, also after the third stop. With 40,000 it leads round from both.

## Fix
`navgrid._full`: over land a link she was stopped on twice costs 40,000 when the paths also lead round it. Where nothing leads round, and under a roof, it stays at 4,000 (a higher price would only send her off the paths, AI-584).

## Open
- She still has to run into the rock once in each session. 356 outdoor links have no way on the floor map (AI-1186); 17 of those were walked all the same, so the map alone is not enough to close them.

## Checked in a lab
`lab_boe1` (build 407) from Veyrala's save at the rock: stopped twice, turned away, went down past the foot without climbing back, and up the south side (16,000 frames watched, to (148235, 37250, 10819)). The south side is the way on which Veyrala reached the shrine live.

The five steep legs on it are gone round with the floor map.

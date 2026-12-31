**AI Play Issue.** Mograsha (`vanilla_new_knight_021`, `022`, `023`) drowned three times in a row in the Test of Courage (`000704CF`), 2026-12-31 07:27 to 07:33 MST.

## What happened
The hatch `000706AF` is at the foot of a flooded shaft, 4,300 below. The walk to it ended `stuck` at about `4900, 1820, 6600`. The potion of water breathing ran out while the next move was thought over, and what followed (down to the second potion, up to a ceiling, up again) used the air that was left.

## Cause
Nothing was in the way. From 6,954 to 6,591 she sank at every step, by 9 to 17 units. From one point of the path to the next the shaft leads about 340 down and 40 along, and the walk went by the 40:

- **Steps:** with the next point near over the ground, a swimmer took the careful steps for stairs: 4 to 8 frames, no running.
- **View:** `motor.swim_pitch` ended at 60 degrees. She went past the point and had to turn round. In 60 sessions swimmers under water made 1.4 units a frame at 60 degrees and 3.7 to 3.9 at 75 to 90. `dive.along` has used 85 all the time.
- **Progress:** only the way over the ground counted, so short steps down were "no nearer", and three rounds of that "stuck".

## Fix
Under water the distance to a point and the progress are taken in space (`motor.nearer`), the view goes to `STEEPEST` (85, now one constant for both), and right over a point she does not turn round.

## Checked
Same save (`vanilla_new_knight_022_t00041`), same actions, build 407: old code `stuck` after 965 frames, 972 left (`lab_shaftold`); new code `arrived` at the hatch after 1,232 frames, no `unstuck` (`lab_shaft2`).

## Still open
- `way_out` in the hint of `surface` gives the distance over the ground: "874" for a door 4,300 further down.
- After `ceiling`, `surface` was chosen again up to six times in a row.

## Seen live
`vanilla_new_knight_026` (first session with #370), 2026-12-31 07:42 to 07:43 MST: one dive from the entrance down to the hatch `000706AF`, 29 s, no `stuck`, no `surface`; through the door and on to the Element of Courage. The old code had drowned there again in 025.

Small leftover: that `travel` ended `wrong_floor` with the door 2 m away; the `go_to` right after it arrived.

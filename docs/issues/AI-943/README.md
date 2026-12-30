# Jump onto a sill ends before the sill: forward is let go too early

**Class:** AI Play Issue (harness), not a game issue.

**Seen:** `batch1_good_136` (Elara), The Shrine of the Crusader `01001E1A`, turns 667-683 and 1016-1041. The only way
back up from the middle hall to door `01001E28` is through a wall opening at (-58, 412). Two jumps each time, all
failed; `same_blocked_route` and minutes lost with a Dread Zombie behind. Once Elara got up by luck, from a side
ledge (turn 688).

**Cause (`play/climb.py`, `onto`):**
1. The way names the lip in front of the sill (216, 7 units deep). The sill right behind it is at 243, 115 above the
   floor (128). The time forward is held is worked out for 216.
2. With steps back for a run-up, forward goes down 6 frames before the jump, but those are not added.

Turn 1029: jump pressed at frame 16, forward released at 29. Elara is high enough for the sill only from about frame 31.

**Fix:** the height comes from the floors (`footing._surfaces`): the highest one that a step leads to right behind the
landing spot; the time counts from when the jump leaves the ground.

## Resolved by PR #242 (`7e60c9ae`)

**Corrected cause:** the sill is 115 above the floor, and a jump rises only about 90. Whoever touches the wall while still
rising hangs on its first lip and can neither climb nor jump from there. Forward being let go too early was only a part.

**Fix:** a run-up of 100, so that she meets the wall at the top of the jump. A jump counts as done only when she stands on
the sill.

**Checked:** lab at the same spot with enemy AI off: old code 0 real successes, new code 7 of 9 jumps. The two misses
started too far off or to one side.

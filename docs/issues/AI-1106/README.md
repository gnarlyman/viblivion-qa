# Wedged in a rock crevice after a wait in a steep place, 30 decisions without one step

**Domain:** AI play. **Seen:** `vanilla_new_knight_031` (Mograsha), model turns 626-658, incident #364, Wastes of Oblivion at about [61182, 57940, 672], ended as `stalled`.

- After the kill at turn 626 the character waited one hour to heal (`heal_wait_menu`) on a slope at [61219, 57932, 731]. When the wait was over they stood 60 units lower, at [61182, 57941, 672], between rocks. The pictures show rock on all sides.
- From then on nothing moved them: `travel`, `go_to`, `rejoin_path`, single steps back, left and right all ended at the same spot within 3 units. The three `unstuck` attempts of `travel` did not help either.
- The next session (032) began at an older save, 1.2 km of game units away, and walked on at once. So the recovery worked, but only after about 3 minutes.

**Open**
1. Whoever cannot move a step in any direction should be taken for wedged after the first or second failed walk, and the last save from before it loaded, instead of 30 more decisions.
2. Saves made while wedged must not be the ones to go on from (here an older one was taken; not checked whether by design).
3. A place on a steep slope is a bad one for a wait: step onto the path first.

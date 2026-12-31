**Class:** AI play issue (paths to levers). Raw incident #284.

### What happened
`batch1_good_195` to `197` (Elara) hunted the fugitives in Bloodmayne Cave. A Rock Wall is shut across the way, and Pull Rope `000863E3` opens it. Three walks to the rope pressed into a dent in the rock at (5508, 1686), straight at the rope, which hangs in the room behind. After that the rope counted as given up for the session.

A rope's position is on the ceiling, here 356 above the floor. The path search takes a floor for its goal up to 270 below a thing (AI-1059). So it knew no way, and walked straight. Of the 12 pull ropes in the game 7 hang higher than that, up to 423.

### Fix
`levers` already knows where somebody stands to pull a rope. `levers.below` names that spot, and `skills.interaction_approach` takes it as the goal of the walk.

### Checked in the game
`lab_rope1`, from `batch1_good_195_t00156`: `travel` to Hlofgar pulls the rope on its way. "Pull Rope 000863E3 opened Rock Wall".

### Still to see
Elara in the career.

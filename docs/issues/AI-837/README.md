**Class:** AI Play Issue. **Status:** fixed, verified in the game by a scripted replay. Not yet seen in a career.

## Seen
`batch1_knight_056` (Urzara, build 397), Castle Bruma Dungeon, turns 157-160. This time she stayed after the jailor had agreed (see AI-835). He followed her and opened the gate (`000517D2`). Jorundr (`00052229`) stood 98 units from her, behind the door of his cell (`000937E8`, locked). One bar was before the crosshair, `ask` ended as `locked_door`, and she left for the smith.

All recorded sessions: four got near him. Two talked to him, from (-1202, 285) and (-1194, 266). Two did not (`batch1_knight_041`, `batch1_knight_056`, the latter from (-1198, 265)).

The jailor does not go ahead. "I gotta stay with you" means that he follows: to wait where the talk was brings nothing, to walk to the gate does.

## Fix
`play/skills.py`: somebody alive and within reach is looked for at every aim point before a locked door ends the walk. Two exits came too early: in `_aim`, and in the walk itself when the door is under the crosshair already.

## Evidence
From save `batch1_knight_056_t03132`, scripted driver, build 397:
- `lab_ai837_old` (before): `ask` -> `locked_door` after 3 steps.
- `lab_ai837_new2` (after): Jorundr answers at the first look, "Two Sides of the Coin" moves on.

Test: `test_a_prisoner_is_spoken_to_between_the_bars`.

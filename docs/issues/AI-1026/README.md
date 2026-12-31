**Class:** AI play issue (harness), walking. Incident 227, `batch1_good_183`, Vilverin Canosel (cell `000463F5`), build 408.

## What happened
Twice (model turns 209 and 235, about 15 s each) Elara swam from the last point of the paths straight at an Ayleid Cask (`00066E79`) 700 units away, into the wall piece `00049CC2`, and both walks ended `stuck` at the same spot (-1805, -10584, -2998). Frames `t3284`-`t3296` and `t3500`-`t3511`: under water, face to the wall, an arch beside it.

## Cause
The paths of the game end before the flooded part, so the walk goes straight on from there. `nav/dive.way` finds the open water between walls, floors and roofs, but was asked only near the thing, never when a wall held her up on the way.

## Fix
- `Walker.swims_round`: off the paths, indoors, under water and held up: swim the way `dive.way` gives, once a walk.
- `dive.Water.way` starts from the nearest open column when she is pressed against a wall. Her own column counts as closed there.

## Checked
On the game data the search finds a way from the recorded spot to the cask in about 0.3 s. `test_a_wall_under_water_is_swum_round` fails without either half. No lab and no live career yet.

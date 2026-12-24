# AI-408: Behind the wall that holds the logs

**Status: FIXED on 2026-12-24, seen live (`onward_try_024`).**

## Seen

In Undertow Cavern (cell `000149B9`) a tripwire drops logs from behind a plank wall. `onward_try_023` got caught at the post of
the tripwire. Her new route led to the path point behind that wall, at (-754, -85), a dead end.

Three links of that point lead through the planks. At each one she was stopped, and the walk left the point on the other side out
of its next plan. With those points the open way past the end of the wall was gone too: 30 of 52 decisions in that corner, until the
session was stopped.

## Fix

- What is barred is the link, not the point behind it. A link she is stopped on gets a price, 600 units at first and 4,000 the
  second time (`navgrid.block`). The next plan goes round it where a way round is no longer than that.
- The prices last for the session, so the next trip does not run into the same wall.
- With somebody standing in the way nothing is priced: they move on.
- Points are still left out where she is stopped off the path network.

## Checked

| Check | Result |
|---|---|
| The path network of that cave, by hand | After three stops the plan leads back past the end of the wall |
| `tests/test_play_walk_world.py`, a wall across three links | Arrives in both walks. Without the prices it ends `stuck` |
| `onward_try_024`, from the save behind the wall | Out of the cave in one `travel`, 25 seconds |

# AI-424: No way out of a pit: the walking graph stops at an open doorway

**Status: FIXED on 2026-12-24, seen live.** `shara_after_045` walked through the joined gap in Scales of the Serpent at decision 5.

## Seen

`shara_after_044`, decisions 20 to 46, Lifting the Vale. In Fangs of the Serpent (`0003887E`) she fell from the upper floor into a pit. The
way out leads through a door at the bottom into Scales of the Serpent (`0003887C`), through a hall there, and back in on the upper floor.
Seven walks ended at a wall, three of them under the door she wanted, and she went through the lower door and back.

## Cause

Two things.

- **A gap in the graph.** The hall in Scales of the Serpent is one passage, but its graph stops at `[6779, -613, 48]` and goes on at
  `[6999, -613, 48]`, with an open doorway in between. The two parts are not joined, so the planner found no way out of the pit at all.
- **An old answer.** She had looked for the commander from the upper floor, and that look named the door up there. After the fall `travel`
  still walked straight to it.

## Fix

- Where a way inside a building ends, and another part of the graph goes on straight ahead within 320 units and at the same height, the
  two are joined. The game has 33 such places in 30 cells. Such a link is a guess, so it costs 400 units more than its length, and when
  she is stopped on it, it is taken out again and the planner goes back to doors.
- `travel` checks that the door named by the last look is on the floor she stands on. If not, it answers with the first door of the chain
  that leads there, and no step is wasted.

From the bottom of the pit the planner now names the three doors in order: `000796CA`, `0003A92A`, `0003A925`.

`navgrid._join_gaps`, `NavGrid.block`, `floorroute._parts`, `vision.approach`. Tests: `tests/test_play_navgrid_interior.py`,
`tests/test_play_floorroute.py`.

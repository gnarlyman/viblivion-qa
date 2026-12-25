# AI-427: Stuck on a ledge whose only way on is a short drop

**Status: FIXED on 2026-12-24, seen live.**

## Seen

`shara_after_046`, decisions 41 to 58, Lifting the Vale. She stood on a balcony in Scales of the Serpent (`0003887C`). The way out goes over
its edge, 220 units down to the floor of the hall. She tried doors, levers and the map for 18 decisions and did not find it.

## Cause

The game's walking graph ends at the edge, and goes on below in another part. The planner had no link between the two. A walk that lost
that much height also ended as a fall.

## Fix

- Where a way ends at an edge inside a building, and another part lies 100 to 320 units out and at most 500 units below, straight ahead,
  the planner may step off. The game has 32 such ledges. It goes one way only, and costs more than any way through doors.
- A planned step off a ledge does not end the walk as a fall.
- When she is stopped there, the ledge is taken out again.

Live: `shara_after_047`, decision 1. She walked off that balcony without losing health and went on to the door that leads out.

`navgrid._add_drops`, `NavGrid.off_ledge`, `floorroute._spread`, `skills._off_ledge`. Tests: `tests/test_play_navgrid_interior.py`,
`tests/test_play_floorroute.py`, `tests/test_play_danger.py`.

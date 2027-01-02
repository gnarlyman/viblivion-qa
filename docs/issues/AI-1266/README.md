# {ID}: Between two blocked ends a walk never stops: 18 minutes in a flooded pit

**Class:** AI play (walker). Seen live in `batch1_neutral_231` from step 613 on (Nenyond Twyll, `00090538`), 23:38 MST, 2027-01-01.

## What happened
Veyra fell into the flooded pit under the great hall during a fight. The way on is a stair at (1500, -1050), one of whose side walls she ran against at (1626, -1050). She got stuck, the next path began at the other end of the pit (3164, -1276), she got stuck there, and back again. More than 40 times, 18 minutes, one single `travel`.

## Causes
1. `Walker._on_the_floor` asks the map of the floors, which knows the way round to the foot of the stair, only when she does not swim. Chest-deep water counts as swimming for the game, though her feet are on the bottom (height -1126, floor -1126).
2. The blind tries (aside, aside, back and jump, then "stuck") start anew once she is 150 units from where she got loose. Between two such places each run gives all the tries back, so the walk never says "stuck". On a trip the walk's own timer rests for 600 s of game time.

## Fix
- `footing.stands`: her feet are on a floor, whatever the game calls it. Then the floor is asked as on dry land.
- `Walker._tried`: the tries belong to the place. At a place where she has had them all the walk ends.

## Evidence
- Lab `lab_pool1` from `batch1_neutral_231_t18500`: stuck at the same spot (1626, -1045), `footings.jsonl` seq 313-324, up the stair and across the hall in 55 steps.
- `tests/test_play_solid.py::test_chest_deep_on_the_bottom_of_a_pit...`, `tests/test_play_nav_walker.py::test_two_places_where_nothing_helps...`: both fail with the old code.

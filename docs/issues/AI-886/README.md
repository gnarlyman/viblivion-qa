# {ID}: A closed Oblivion Gate is still offered as the way to a Sigil Stone

**Domain:** AI Play / Travel. Not a game bug. Found in the review of the planner's reports on 2026-12-28.

- `batch1_knight_068`, decisions 109 to 116: map to Kvatch, 256 steps to gate `0001E8A3`, activated, nothing. On to Anvil.
- `batch1_neutral_098`, decisions 140 to 151: map to Bruma, out of the town to gate `00026EBA`, activated twice, nothing. On to Chorrol.

`vision.py:1548` leaves out what `quest_spots.closed_gates` knows. These two were not in it, or the way through them is built elsewhere: to be checked.

Next: a gate whose activation changes nothing, or that the save shows as closed, is no way in, for the survey and for the route.

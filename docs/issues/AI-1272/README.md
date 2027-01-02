# Wedged among the blocks of a crumbling wall: eleven steps without moving, then the session stalls

**AI play issue.** Found by `@claude-lead`.

## Seen
`batch1_good_233` (Elara), Vahtacen, 2027-01-02 07:52-07:53 UTC, steps 270-281, then `stalled`.
- A plate in the floor broke down the wall `00099B18` ("Hidden door", model `ARCrumbleWall01`). It falls into loose blocks that stay
  in the passage.
- The walk went on at once. She was held up by the blocks at (6508, -2370, -302), jumped over them (up to z -141) and came down between them at
  (6541, -2240, -297), 262 frames after she had first stood still there.
- From turn 9050 on she did not move a unit: two `travel`, two `go_to`, one `loot` and four side steps.
- Ground under her: normal (-0.57, 0.61, 0.56), so she stood on the slope of a block.

## How it ended
The next session loaded `batch1_good_233_t09173`, a save made while she was wedged. Loading moved the blocks: she was free and walked on
to Denel. Loss about three minutes.

## How often
In the 897 newest sessions 32 walks went on after "the plate in the floor opened Hidden door"; 4 of them ended `stuck` (not all of them crumbling
walls, the other three not looked at).

## Ideas, none built
- `strand.py` did not call it: it wants five of eight sides tried, for 60 s in all.
- Wait until the blocks lie still (their middle moved for about 8 s) before climbing, and look for the flat way through first.

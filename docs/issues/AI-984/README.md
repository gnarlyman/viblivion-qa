**Class:** AI Play Issue (navigation, gates). Raw incident #130, `batch1_good_172`, build 408.

## What happened
In Xedilian (`0001033A`) Elara asked for the way to the Teleportation Pad `0004059F` and was promised a walk (9328 units). Several walks to it ended in `timeout` (turns 13536, 14001, 14280): round and round in the pit at x 1924-2500, y 4323-5841, about 250 steps each. The pad is in a chamber behind the shut Metal Gate `000405A0`, on a floor that is only reached by other doors.

## Cause
`levers._split` puts each point of a shut gate on the side of its nearest neighbour, even when the bars are between the two. The hall-side point is 167.0 from the point behind the bars and 167.6 from the hall. It was counted as chamber, so the whole chamber counted as beyond its own gate. The pad then had no known floor, and "not known" is planned as a straight walk (twice the straight line: 9328).

## Fix
A point is never put on the side of a point behind the bars (`_Floor.parted`, also used by `_bars_at`). Compared over all 290 gates with bars and two or more points: the floor of two doors changes, `0004059F` (none -> its chamber) and `000CA830` in `000CA701`.

## Evidence
- Offline with the game's data: both pads now give "no way" with the gates shut.
- `tests/test_play_levers.py::test_a_chamber_whose_points_all_belong_to_its_gate_is_a_floor_of_its_own` (recorded numbers, fails without the fix).

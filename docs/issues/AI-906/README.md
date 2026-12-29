# {ID}: Out of The Fringe, back in, and then on foot to the Imperial City

**Class:** AI Play Issue (harness). Not a game issue. Seen by the user.

## What happened (`batch1_neutral_117`, Veyra, build 406)
- t72: she goes out through the Door to The Heartlands to pick herbs.
- t74 to t76: the new plan, asked for at t69 while she was still inside, begins with "travel Door to The Heartlands". She goes back in through the gate.
- t77: `fast_travel` inside The Fringe finds only "Door to Cyrodiil".
- t79: out again. t81 to t83, t89: `travel` to Jensine's shop on foot, 120,896 units, with a fall and two mud crabs.

## Cause
1. `world_map.spares` judges a walk by the stops of the last look at the map (`session.map_stops`). That look was in The Fringe, which uses the map of the Shivering Isles, and the list was still used in Cyrodiil.
2. `RtPilot._catch_up` took no notice of a door she had come through while the plan was being written, when the step for it was not one of the old plan.

## Fix
- The list remembers its land. Which map a land uses is read from its record (`WNAM`): every walled city uses that of Tamriel, The Fringe that of the Shivering Isles. A list of another land counts as "not looked yet". The same for the grounds where she gathers plants.
- A first step that is a door between where the plan was asked for and where she is now counts as done.

## Checks
- On the real world data from her place: with the old list no stop is nearer. With the stops of Cyrodiil the Imperial City Market District leaves 2,418 of 120,896 units.
- New tests in `tests/test_play_market.py` and `tests/test_rt_play_life.py`.

# AI-682: Could not run past enemies

**AI Play / Navigation** · fixed in code and tests · found on 2026-12-26 in `rt_life_29` to `rt_life_31`

The Great Gate stood open, 1,600 units away, and the journal said to enter it at once. Each walk to it ended after one to three steps, because an enemy was near or had hit Mazgra. A walk like that costs a decision each time, and Mazgra stood among the Daedra in between.

**Fix**, for every character and both drivers: `travel` and `go_to` take `past_enemies`. With it

- no enemy and no hit ends the walk,
- a healing potion is drunk on the way when the character is nearly dead (the game stands still in the inventory),
- the walk goes on through the doors on the way, without a question at each one,
- it ends only below 15 percent health with nothing left to drink, or for the usual reasons (stuck, arrived).

Both planners are told when to use it: when time presses, or when a fight cannot be won. AI-683 uses it by itself.

Not yet seen in the game.

Tests: `tests/test_play_trip.py`, `tests/test_play_onward.py`.

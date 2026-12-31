**AI Play Issue** (`play/onward`, `play/progress`). `vanilla_new_good_021` and `_022` ended as "stalled" at Agarmir's house (`0001CE2F`), as `batch1_good_194` to `_196` had at the same door.

At a door that nobody may see her open she crouches until nobody looks on. That was a chain of half-second waits. The third one counted as "No movement ... Try a different approach", so she stood up, and with the tenth the session was over: 12 seconds of patience on paper, 1.5 in fact.

**Data.** At that door the sneak eye was not on "seen" in 11 of 48 looks for Elara and 3 of 5 for Veyrala, but in 0 of 57 for Brienne, by day with a neighbour and three guards in the street. Agarmir is out on weekdays from 16 to 20 only.

**Fix.** The wait is one action of up to a minute (`play/onlookers.py`, used by looting too), which ends as soon as nobody looks, or with an enemy, a wound or a menu. If somebody looked on all the while, the door says so and advises another hour, and she does not crouch there again within that hour.

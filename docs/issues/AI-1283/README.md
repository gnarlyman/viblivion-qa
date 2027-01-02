## AI Play Issue — the locked exit beside a fight counts as a shut gate between the two

**Seen:** Brienne (`vanilla_new_good_069`, steps 336-345, Arena, raw incident #765). Six attacks in a row ended "unreachable: a shut gate is between you: no blow gets through", while the Pit Dog and the Champion struck from 70 to 160 units away. Health went from 556 to 233. Brienne won the match all the same.

**Cause:** `reach._live_door_between` takes any locked door that lies near the line between two fighters for a gate between them. In the Arena that was the exit `00091B75`, which is locked during a match. It sits in the wall, and the two fought along that wall, one on either side of it. A door that leads to another place never stands between two people in the same room.

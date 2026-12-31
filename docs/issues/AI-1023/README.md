**AI Play Issue.** In a fight, a tall shut door between her and the enemy is not seen once she stands against it, so it is never opened.

## Seen
`batch1_knight_180`, turns 229-243, Milchar, Tieras (raw incident #218). Five attacks on an Elytra Matron ended `stuck`, nose to the shut Metal Door `00078A61`, with that door under the crosshair (frames `t2209`, `t2255`). About two minutes were lost. Then a walk opened the door, and Urzara killed the Matron at turn 254.

## Cause
A fight ends with `door_shut` after half a second behind a shut door, and `chores.around` opens it. The question "does a shut door stand between?" is answered by `skills.shut_door_between` from the drawn middle of the door. This door is some 560 units tall in a deep frame, and its drawn middle lies 26 units behind her once she stands at it, so it counted as behind her.

## Fix
The shut door under the crosshair counts as well, when she faces the goal and the goal lies beyond the door. Replayed on the whole session, the answer changes for this door and this enemy only (329 readings).

A related weakness, not fixed: with the drawn middle behind her, a goal at her back counts as beyond that door. In a fight this needs an enemy out of sight behind her for half a second; the replay of the session shows no such case.

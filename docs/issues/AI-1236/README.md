# A curse that drains Strength pins a loaded character, and nothing says that it passes

**Class:** AI play (harness), load and fights. 2027-01-01, 17:00 MST. Raw incident 687.

## Seen
`vanilla_new_knight_057` (Mograsha, steps 525-534, Wendir Nagasel) opened the gate to a Faded Wraith. The Faded Wraith's Curse drained Strength by 18 for 30 seconds: the limit fell from 445 to 355, with 443.55 carried. They stood at (1170,2053) for about 100 game steps and held "run" the whole time (`duel_close_in`, `duel_chase`). The fight ended as "stuck". Then came `drop` "not_enough" twice, `protect` "unconfirmed_spell" twice and four waits of 500 ms. The curse wore off, they killed the wraith, went on and fetched the statue.

## Why
`care.encumbrance` tells that an overload wears off only for a Burden (`BRDN`). A drained Strength (`DRAT`, five units of load for each point) pins in the same way. The text says "you cannot walk until you carry less. Use drop", which is wrong advice for a curse with 12 seconds left. `conditions` says "Drain Attribute 18" and not which attribute.

## How often
627 sessions of the last four days: 245 overloads, 385 decisions, 9 minutes of game time.

| cause | enemy near | cases | decisions | seconds |
|---|---|---|---|---|
| own load | no | 157 | 302 | 562 |
| own load | yes | 22 | 27 | 32 |
| drained or damaged attribute | yes | 20 | 48 | 101 |
| drained or damaged attribute | no | 18 | 48 | 135 |
| Burden | yes | 4 | 17 | 199 |

(The attribute is not named in the records, so a few of the "drained" cases may have another cause.)

## To do
1. Name the attribute in `conditions`.
2. Say in the alert how much of the overload wears off, and when. If all of it does, `drop` leaves nothing for good.
3. In the fight: while she cannot walk, no "close in" and no "chase" that holds "run". She turns to the enemy, blocks, and strikes what comes into reach.

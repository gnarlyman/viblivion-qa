# The plan named the day jailor, and she asked the night jailor of the same name

**Class:** AI Play Issue. **Seen:** `batch1_knight_057`, turns 11 to 41 (build 398).

1. The way to Jorundr ended at the locked gate of the Bruma dungeon. The plan: `ask 000549B2` (the day jailor, on duty 25 m away), then `ask 00052229` (Jorundr).
2. By the time the step was carried out she was at the smith's. For a person who is not near, the pilot looked up the *name* of the reference: "Bruma Jailor". Two people have it.
3. The nearer one was `000549B3`, the night jailor, asleep in the barracks. She woke and asked that one, and the step counted as done.
4. The game offers "Visit a prisoner" only while the jailor stands in the dungeon (`INFO 0018D201`: `GetInCell 000517AE == 1`). So nobody opened the gate, `ask 00052229` ended with `locked_door`, and the quest was put off.

**Rule:** a step that names one certain person is carried out with that person. When the name is shared, the search and the walk go by the reference, and a talk with somebody else does not close the step.

**Evidence:** real game data, asked from the barracks: "Bruma Jailor" gives the night jailor first; `000549B2` gives only the day jailor, in the dungeon. Replay `lab_ai839_new` (build 398, from save `batch1_knight_057_t00297`): the lookup by reference led to the day jailor, who offered "Visit a prisoner" and agreed.

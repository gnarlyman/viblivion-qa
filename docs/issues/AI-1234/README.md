# A quest thing that somebody has picked up is looked for where it lay

**Domain:** AI play (Harness). Seen with Mograsha (`vanilla_new_knight_052` to `057`), quest "Goblin Trouble" (`MS46`, `00007B2E`), raw incident #632.

## What happened
- The quest wants the staff `0002FEC4` (Goblin Totem Staff of the Cracked Wood tribe). It stands in Timberscar Hollow at (11132, 2114, 5648).
- As Mograsha came in (052 turn 10230 to 10271) the goblin war chief `0002FEF1` beside it picked it up. The saves show it: from `052_t11032` on, the record of `0002FEF1` holds the base `000AA01F` with a pointer to `0002FEC4`, and the staff itself has the flag 0x20.
- Mograsha killed `0002FEF1` and never searched the body. In `052_t26706` nobody has the staff any more: the body is gone, and the staff with it.
- In 052, 054, 055 and 057 surveys and journeys led to the empty spot again and again, and "arrived" there.
- In 055 Mograsha took the other staff in that cave, `0002FEC3`, and put it into the chest `00024B4F` in Chorrol. The quest does not count it.

## What is missing
1. The save knows who carries a quest thing. Surveys, quest spots and loot should name that person or body, not the old place.
2. A body that holds what a quest wants is searched before she leaves.
3. When nobody has it any more, its old place is no goal. The journal names the other end of this quest: kill the shaman of the Cracked Wood Cave tribe (`shamanDead`, stage 30).

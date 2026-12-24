# AI-396: Sparring with a creature of her own

**Status: BUILT on 2026-12-24, seen live in test sessions.** In the careers it has not yet run to its end.

## Seen

Endurance needs Block, Heavy Armor or Armorer, and Strength needs Blade. All of them grow only in fights. `life_01` and
`onward_try` got eleven such ranks each in nine hours, because every rank needs an enemy that lives long enough. They walked
from lair to lair for that.

All three characters know a spell that summons a skeleton. A summoned creature that is struck a few times turns on its
summoner.

## Built

`spar` without a target (`partner.py`), offered as `spar_partner` in `do_now`:

1. She draws her weakest sword and casts the summon.
2. She strikes until the creature fights back, then stands behind her shield.
3. When the creature is gone she summons the next one. It ends when the level needs no more of it, when someone comes near, or
   when her health gets low.

- **Which creatures:** those with an attack of their own and no spells, from the master file. A strong one is left out.
- **When:** only for skills the level still needs. While a level must not end yet, no cast is made that would raise Conjuration,
  a major skill.
- **Where:** with nobody near. A guard would join in.

## Measured

| Session | Time | Result |
|---|---:|---|
| `spar_test_005` | 115 s | 3 summons, 16 blows, 44 blocked. Blade, Block and Heavy Armor +1. It gave up beside the skeleton, which stood 136 units off while she struck from 110 |
| `spar_test_006` | 147 s | Struck from 140. Block +2, Blade, Heavy Armor and Conjuration +1 |

## In the careers

| Session | What happened | Now |
|---|---|---|
| `life_01_024` | Ended as "people near" after three blows and 17 blocked: a bandit who had not noticed her was near | The reason says to go where nobody is |
| `onward_try_023` | The user: "doesn't actually fight the summon skeleton". She stood among planks, and the skeleton 270 to 350 units off. She walked on the spot for two minutes and summoned five of them | After eight steps that bring her no nearer she goes round to it once. When that fails too, it ends as "no room", and is not offered near that spot again. `onward_try_024` ended it so after 20 seconds, and left for open ground |
| `life_01_025` | Ended at the notice of a new rank in Block: "made you a Journeyman at Blocking". Two more decisions to go on | It closes that notice itself |

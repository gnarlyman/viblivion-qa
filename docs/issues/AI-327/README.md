# AI-327: a vampire ran to town at dawn because shelter meant "a building"

- **Domain:** AI Play Issue (`AI-*`), vampire rules (`src/vibqa/play/care.py` `vampirism`, `session.py` `_nearest_shelter`).
- **Session:** DeepSeek `20261219_172117_f3d7`, build 323, model turns 322-339. Reported by the user ("running back to town to avoid sunlight even though it was about to go inside and fight").

## What happened

- At 3:53 DeepSeek was outside Fort Strand looting. With dawn at 6:00 it tried to fast travel to Anvil (refused, as it would land in daylight), then travelled about 9,500 units to Anvil and went into the Chapel of Dibella.
- The vampire `rule` said "Wait or rest inside a building", and the burning note said "Go inside a building now". Nothing said a cave, fort or mine is shelter too, or where the nearest interior door was.
- Replayed against the master file at t322, the nearest interior doors were Fort Strand (1,221 units, where Marauders had beaten it) and two Anvil doors at about 11,600 units. DeepSeek had travelled there to clear the fort, so the right call was to go in: it shelters from the sun and is the job it came for, at about a tenth of the walk.

## Fix (harness)

- The rule names any interior: house, inn, shop, cave, mine, fort or ruin, and says a dungeon it meant to clear is shelter too.
- From 3:30 to 6:00 outdoors, `vampirism.dawn` gives the hours left. In daylight or near dawn, `vampirism.nearest_shelter` lists the three nearest doors into interiors (`world.exits`, interior destinations only) with distance. A place that beat it stays on the list with a `caution`: it is shelter all the same, and if it came to clear it, go in and fight by day (full health, guarded, one foe at a time, potions ready, fall back to the door).
- Test: `test_a_vampire_outdoors_before_dawn_is_shown_the_nearest_interior_doors`.

## Status

Harness fix in place; live check pending.

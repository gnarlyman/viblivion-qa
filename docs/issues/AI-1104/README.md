# `follow` went after a swimmer until the character drowned

- **Domain:** Harness / AI play (`skills.follow`, `breath`), all characters
- **Seen:** `batch1_knight_200` (Urzara, level 24, 465 health), quest "Alteration Training", turn 740, steps 11601-11675. The session ended by this death.

## What happened
Tooth-in-the-Sea swims to the bed of the bay. `follow` has a loop of its own and never looked at the air: from 37 seconds to none, then 465 health in 9 seconds, still going deeper. Walks and fights do watch it. The plan had wanted to cast "Buoyancy" (30 seconds of Water Breathing, one of Urzara's own spells) first, but `cast` takes only what a quest gave.

## Fix
- `follow` uses the same rule as a walk (`breath.ends`): what lets her breathe is used, else she comes up (`low_breath`).
- That rule now uses a potion or a spell while there is still time to get up without it (5 to 10 seconds to spare). By the share of air alone its turn came too late on a deep bed, so a short spell was never renewed there.

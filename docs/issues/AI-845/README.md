**Classification:** AI Play Issue (`AI-*`), wording. Low. Reported by the planner (incident #8), `batch1_neutral_047`, turn 37.

The planner reported that `brew` found no batch although the alchemy lookup named four pairs for Restore Health. Both are right:
- `brew` starts a batch of healing potions at 10 of each ingredient (5 below Alchemy 25). That is intended.
- `belongings.carried_pairs` lists every pair of which one of each is carried, and does not say how many there are or how many a batch takes. She had 5 to 7 Fly Amanita Caps, 5 Lady's Mantle Leaves and 4 Painted Troll Fat.

## Fix to make
Give each pair its counts, and say whether it is enough for a batch.

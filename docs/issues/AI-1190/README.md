# On arrival by map the harness computes for up to six seconds while enemies strike

**Class:** AI play (harness). Not a game issue.

`vanilla_new_evil_073` took the map to Gnoll Mountain with 319 of 319 health. The first step after that came 365 frames later, and by then Havilstein Hoar-Blood and Redmaw had taken 197 health. Nothing was blocked, no key was held. In `vanilla_new_knight_047` (turn 4886) 471 frames cost 121 health.

Repeated in a lab with the same save (`lab_prof1`): 319 to 86 health on arrival. A side thread recorded what the harness did, 50 times a second: **4.5 s in `session._model_obs`**, the building of what the character sees. None of it was the decision model (0.18 s).

| part | share |
|---|---|
| `vision.survey` (the list that goes with the observation) | 55 % |
| `quest_spots.rows` â†’ `world.spots` â†’ ways over the planner | 32 % |
| `levers.doors_off` â†’ planner | 36 % |
| `preparation.view` â†’ nearest plants for brewing | 33 % |

(The shares overlap.) Ordinary decisions show the same in small: 0.8 to 1.0 s, 70 to 84 % of it in `quest_spots.rows`.

Over 12 sessions: 1,172 pauses of 1.5 s or more in the live world, 146 of them with an enemy near, 1,075 health lost in those.

## Lab and merge (2027-01-01)

Merged as #492. Same save, same journey, one run each: before, 319 -> 86 health before the first step; after, still 319. Still dear on arrival, no longer paid in health: the search for the nearest plant to brew with (48 %), for a shop with hammers (18 %) and for the doors of levers (7 %). Arrivals through a door are not held.

**Domain:** AI play (harness). Not a game bug.

**Seen** in `vanilla_new_evil_099` (Veyrala, "Whom Gods Annoy", 2027-01-01). Veyrala killed the Spider Daedra at Darkfathom Cave (step 268, `FF006A4B`, 76 of 332 health lost). The quest's offer went on saying: "Spider Daedras beat you here before (one took 89 HP from you while losing only 46% of its health). Pick another job or place until you are much stronger." They left for another quest. So they still carry the Staff of the Everscamp, and its four Everscamps block corridors (Nornal, `vanilla_new_evil_100` t3164-3215, `stuck`, "Someone stands in the way").

**Cause:** `session._watch_fight` forgets an old loss after a win over the same kind. In the step in which an actor dies the game tells neither `hp` nor `hp_base` of it (replayed: turn 7234 `hp None, hp_base None, dead 1`). The function took that for "no measurement" and returned early. So no plain win was ever put down as beaten, and no old loss was taken back before three levels had passed. `_also_beaten` had the same gap.

**Effect:** all six characters kept away from places with foes that they have long beaten.

**Fix:** a dead actor has no health left, and its full health is the one from before the fight.

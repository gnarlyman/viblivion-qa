# The game stops for 1 to 6 s at every arrival by map

**Domain:** AI play (harness). Not a game issue.

**User's order (#ops, 2027-01-02 03:44 and 04:17 UTC):** no pausing, continuous play, without loss of intelligence, functionality, performance or smoothness.

## What was seen
`world_map.travel` stopped the game for the first look at the new place (AI-1190/#492, after `vanilla_new_evil_073` lost 197 of 319 health during that look). Measured over the last three sessions of each of the six careers (380 arrivals, clock time minus game time): middle 1.0 s, 90 % under 2.1 s, longest 6.0 s. In four sessions looked at, 11 of 17 stops of the game came right after a map journey.

## Cause of the long look
- The survey made before the journey was looked up again from the new place at once. After 206 of the 380 arrivals the next step looked up the same thing once more, so it was double work; 3 used the rows.
- Who sells filled soul gems was worked out anew in every cell, 0.15 to 0.45 s each in a profiled lab (`lab_ar2`, Veyra). Out of doors a new cell comes every few seconds.
- Goals and readiness are already left out while an enemy is near.

## Fix
- No stop on arrival. The old survey is forgotten there (`vision.forget_survey`).
- Who sells souls is kept for the hour, whatever the cell.
- The stop for an awaited plan was removed by the pilot's half (#565).

**AI Play Issue.** `vanilla_new_evil` died twice to Gable the Traitor in the wreck of the Emma May (`_015` t15160, `_016` t351), always running and never striking a blow, and in `_017` it nearly happened again.

Gable has 192 health, heals 4 a second, and has the Small Key that "The Forlorn Watchman" waits for. Against ghosts her Silver Shortsword did 5.5 to 7 health a second (72 health in 10 to 13 s), against him 31 in all while he healed 27. So "attack" was rightly not offered.

**What went wrong**

1. The planner learned that he cannot be beaten only once he was in sight, and by then he was after her. After the load the first plan of `_016` said "Fight Gable tactically on the lower deck" and "Go straight to Gable".
2. `_017` got away to Bravil with full health. The plan's step `survey Gable the Traitor` ("Determine whether Gable followed") was carried on as a journey back to him (t28, t29).
3. The move "Break contact along surveyed pathgrid route to Gable the Traitor" (t32, t34): the escape took the first row of the last survey, and that was the enemy himself.

**Noted, not fixed here:** the damage she is said to deal ("about 3") is an average over all weapons, with axe practice on rats in it. For the Silver Shortsword it was about twice that.

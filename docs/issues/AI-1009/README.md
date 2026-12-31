**Domain:** Harness / QA Issue, AI play (navigation, survival).

**Seen:** `vanilla_new_evil_009` (17:21) and `vanilla_new_evil_010` (17:27) drowned at the same place in the Niben, on the walk to Fort Cedrian (`76819,-3207,-420` and `76852,-3192,-419`). Full health each time, no enemy.

**Causes**
1. `Walker.pitch`: once under water the view follows the path, and the path leads along the river bed. The character crossed 420 units deep and not at the surface.
2. `breath.ends` ended the walk at 30% of the air (5.7 s). The way up takes 5.3 s from there.
3. `breath.fetch` then cast Buoyancy twice, and twice again at the start of `surface`. The game answered "Your Skill level is too low" each time. That cost about ten seconds.

**Fix:** outdoors the character swims at the surface; the walk ends in time for the way up; potion or spell are only tried when there is air to spare; a spell the game refuses is not tried again on that dive.

Merged in #310. Trial `lab_carry50` from `vanilla_new_evil_010_t00845`: the same crossing at the surface, full air and health on the far shore. Not yet seen in a career.

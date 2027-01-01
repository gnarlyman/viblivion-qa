**Classification:** AI Play Issue (harness). Not a game bug.

**Seen:** `vanilla_new_evil_052` (Veyrala, "Permanent Retirement"), raw incident #423. Adamus Phillida dies of one hit with the arrow Rose of Sithis while he wears no armor (script `Dark09AdamusScript`). Veyrala waited until 15:00, he swam without armor about 400 units away, and the Rose of Sithis was on the bow. `attack` was refused again and again: "took 194 HP from you ... too strong for you now". Later Veyrala spoke to him, he and four guards attacked, and Veyrala died in the water (turn 5128).

**Causes**
1. The refusal "too strong" looked only at the last fight, not at what kills him with one hit.
2. Nothing could shoot a bow at all: `attack` fights with the blade, and `ranged.py` knows only staffs.

**Fix (rule, not case):** `quests/fated.py` reads from the scripts who dies of one hit with which thing (`OnHitWith <thing>` with a kill), and from the daily packages when they wear no armor (Phillida: 02-06 and 15-21). `archery.py` shoots one arrow: to a place out of deep water, bow and arrow in hand, drawn all the way, aimed with lead and drop, and her own weapon back in hand. In the game data this concerns two people: Phillida, and Francois Motierre (Languorwine Blade), where the blade is now what she strikes with.

**Open:** ordinary fights with a bow (AI-996). `loot` on a living person opened a talk and was counted as done.

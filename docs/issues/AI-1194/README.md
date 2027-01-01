**Class:** AI Play Issue (harness).

## Seen
`vanilla_new_evil_081` and `_082` (Veyrala, level 20, both started from the same save): dead at nearly the same place, cells `00007D59` and `00007D38`, about (-100900, 13000), beside "A Gate to Oblivion". Killers: a Storm Atronach, then a Daedroth.

Both were on a long walk across the land that led past the open gate. In 082 the goal was an Aloe Vera plant 72,000 units away, picked after nearer walks had ended with `companion_attacked`.

## Causes
1. A walk knows nothing of the places where this character died before. The career has them (`losses` in `career.jsonl`: cell, foes, level), and `rt_play/commitment.py:deaths_at` weighs them for a *goal*, not for the *way* to it.
2. The offers of `survey` do not say that an open Oblivion Gate lies on the way; its daedra come back every few days.
3. `companion_attacked` ends each short walk while Everscamps follow: every enemy attacks them, they cannot die for long, and Veyrala cannot send them away yet. So the planner goes for things farther and farther off.
4. Nothing weighs 72,000 units on foot against one plant.

## Direction
One question, one owner: "what does this way cost her?" The way to an offer passes places where she died at this level, or an open gate â†’ say so in the offer, and lead the path round when it is cheap. `companion_attacked` should not end a walk for a companion that she neither needs nor can protect.

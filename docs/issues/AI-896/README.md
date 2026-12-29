# {ID} — Several sigil stones go into spare copies of one piece

**Domain:** AI Play Issue (harness, `src/vibqa/play/sigil.py`), not a game issue.

## What was seen
`batch1_good_103` (Elara), decision at turn 266, build 404. Elara carried four pairs of Daedric Boots (`00036359`, count 4, one pair on). Six stones were used, and three of them went into boots: `Daedric Boots of Stamina`, `of Health`, `of Blade`. Only one pair can be worn, so two stones were lost.

## Cause
Of several alike the game enchants one from the pack. The plain pair stays on until all stones are done, so the next look at what is worn found plain boots again.

## Fix
One stone for each kind of piece in one go (`work`: `given`, `uses(…, but)`). What is left over is kept for the next new piece. Test: `test_one_of_several_alike_gets_a_stone`, which fails without the fix.

Stones already spent are not given back: Elara keeps the two spare pairs.

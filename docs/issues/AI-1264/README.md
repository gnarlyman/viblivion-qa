# The search calls somebody dead who only comes later

**Classification:** AI Play Issue (`vision.nobody_there`).

A search for a person whom the last save has switched off says "X is dead or not in the world ... Neither searching nor waiting finds them. Drop what needs them". In three days it was said of 12 people, and 5 of them were met alive in the same session soon after, each brought on by a quest: the Worm Anchorite (`batch1_neutral_231` step 482, met at 499), Shaleez (`vanilla_new_evil_072`), Melisi Daren (`vanilla_new_good_061`), Dahlia Rackham (`vanilla_new_knight_050`), Enrion (`vanilla_new_knight_051`).

**Fix:** "is dead" only when the save or her own eyes say so. Otherwise: not come yet or gone for good, and where to look when a step of a quest names them.

**AI Play Issue** (fight layer, `situation_v1/options.py`). Death of `vanilla_new_knight_047` at 02:04, beside Mehrunes Dagon, one door away from the end of the main quest.

**What happened (t513-t518):** Dagon stood 500-650 units off and hit for 68-91 health every 2-3 s. Five times in a row the choice was "Safely cast self-heal while separated": +23 health each, 437 -> 4. Six Strong Potions of Healing (and many brewed ones) stayed in the pack. The plan ("lead Martin straight to the temple, run past Dagon") and the quest step were offered each time and lost.

**Causes**
1. The option was offered again however the last try had ended, and its text claimed safety. In 28 recorded tries the median result is -2 health; about a quarter gained any.
2. It named one enemy, used the distance of another, and backed away from a third, so they ran to and fro within Dagon's reach.
3. With an emergency potion due, the option read "Open inventory to drink" (`press inventory`), although `heal` drinks as many as it takes while the game stands still.

**Fix:** no second try after one that lost health; not offered at all when an emergency potion is due; the nearest enemy is the one to back away from and the one named; the potion option uses `heal` and says what it does.

**Note:** the next try (048) went straight to the temple and got Martin inside without losing health.

**2027-01-01, #472 merged.** `situation_v1/options.py`: healing on the run is not offered right after a try that cost more health than it gave, nor when nearly dead with a potion at hand (the potion option then drinks at once); it names the nearest enemy. Not yet seen in a live career.

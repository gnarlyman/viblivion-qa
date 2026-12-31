**AI Play Issue.** The quest says "at once", and the old plan keeps the character in the fight.

`batch1_knight_181`, `183`, `184` and `185` lost the battle for Bruma the same way. Martin was alive when "The Great Gate has opened! I must enter it at once" came, and dead 20, 9, 4 and 45 seconds later. Entering the gate makes Martin safe.

- `pilot._sent_on` puts the step first that goes where the journal sends her, but only if the plan has such a step. These four plans had only foes and "stay with Martin".
- The next plan takes 8 to 13 seconds.
- 13 recorded battles were compared: all have 5 to 8 kills in 148 to 211 s. Winners (`rt_life_33`, `batch1_neutral_105`, `batch1_good_122`, `labward_1`) ran into the gate. Losers fought on or fled.
- In `batch1_knight_186` the decision model chose the gate by itself (11 s after it opened) and then turned back twice for Martin, because the old plan still said to follow him.

**Fix:** the first place that a new journal entry names, by a name only one place has, becomes the next step of the plan when there are foes, with the words of the entry. The decision model weighs it against the fight. Once she is there, the rest of the old plan is over.

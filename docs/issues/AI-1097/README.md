**AI Play Issue.** `drink "Hist Sap"` said "no potion of that name" though Elara carried it (`batch1_good_203`, raw incident #342, quest "Infiltration", stage 40). Five plans in a row began with that step and none could do it.

### Cause
The effect of this potion (`0003356A`) is a script. The catalog describes no potion with a script effect, and `potions.carried` keeps only potions whose effects it can read.

### Fix
`potions.find` now also takes a potion with unreadable effects, but only by its exact name. It is never offered or drunk by itself. The guide of "Infiltration" now says that the "goblins" are the villagers, and that the quest goes on too if she strikes nobody and runs 6,000 units away (`FGD08Script`, `ranawaylikeapunk`).

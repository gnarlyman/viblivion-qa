# The fight outlook takes every foe to hit equally hard

**Classification:** AI Play Issue. Not a game bug.

## What happens
`prospects.py` foresees what a fight will cost from one running average: the health that a foe takes off her in a second, 2.3 to begin with, whatever the foe is. A goblin and an ogre chief get the same number.

In `batch1_neutral_083` the average, over the real length of the fight, made 140 health for a Pale Pass Ogre Caveboss. It took 457, and Veyra died.

## What the records say
1,423 fights with one foe, 242 sessions of the three `batch1` careers. Health lost in a second, by the damage that the game's data gives a blow:

| Kind | Blow | Lost a second |
| :-- | --: | --: |
| Savage Goblin | 3 | 0.5 |
| Scamp | 12 | 2.2 |
| Black Bear | 22 | 3.1 |
| Ogre | 22 | 6.5 |
| Brown Bear | 44 | 4.2 |
| Pale Pass Ogre Caveboss | 40 | 8.1 |

Best fit over 812 fights with creatures that have a blow: 1.73 + 0.097 for each point.

## Fix
Each foe counts by its blow, relative to the usual one. The running average is kept in the same measure, so a hard fight with an ogre no longer says that the next goblin hits hard too. People and creatures that only do magic count as before.

Walked forward over 1,261 fights, with the length of the fight foreseen too. A bad fight cost at least 60 % of her health:

| | Warned before a bad fight (of 243) | Warned before a fine one (of 1,018) |
| :-- | --: | --: |
| Before | 75 | 40 |
| After | 99 | 49 |

So most bad fights still come without a warning. The larger error is in how long a fight lasts.

## Broken armour
Fights with a piece at 0 % cost 1.9 times what was foreseen (31 fights). Counting that directly was tried too: 101 warnings instead of 99, so it was left out. The running average picks it up after a fight or two.

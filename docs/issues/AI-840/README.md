# Died with 24 healing potions: the game's limit of four at once counted as a failed drink

**Class:** AI Play Issue. **Seen:** `batch1_good_057`, turn 30 (Sancre Tor, two wraiths, build 398).

1. At 155 of 401 health she drank three healing potions.
2. The game answered the next one with "You cannot drink any more potions right now." (four work at once, `iMagicMaxPotions*`).
3. The duel took that for a failed drink and tried again at once, twice, with the same answer. After three failures (`DRINK_FAILS`, meant for potions that cannot be found in the bag, AI-504) it gave up potions for the rest of the fight.
4. The fight went on for 35 seconds, from 152 health to 0. She still carried about 24 healing potions. One wraith had 14 of 400 health left.

**How often:** in the last 120 career sessions the game refused a potion in 9 fights. Four of those ended in death (`batch1_good_057`, `batch1_knight_042`, `_035`, `_029`).

**Rule:** that answer means "wait": try again after four seconds, and do not count it as a failure. The same for fights at range, and `heal` says that four potions are at work instead of "unsafe".

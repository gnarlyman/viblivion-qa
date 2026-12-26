# AI-716: Two minutes against a Minotaur with the second-best weapon

**AI Play / Fights** · fixed in code and tests · found on 2026-12-26 in `rt_life_47`

A Minotaur with 300 health came at Mazgra. They fought it with a Steel War Axe, at 5 to 15 damage a blow, with the sword Dawnfang in the pack. It took 31 blows and 125 seconds. Their health fell from 317 to 147, and the worst piece of armor was at 16% afterwards.

**Cause:** near the end of a level she takes the lesser weapon, so that no Blade rank ends the level too early. The rule asked for one enemy only, good health and a rank within reach. It did not ask how strong the enemy is.

**Fix**, for every character: an enemy with more than three quarters of her own full health is fought with the best weapon.

Test: `tests/test_play_enemies_near.py`.

Open: not yet seen in a new game run.

# AI-717: Mazoga died beside Shara, who never saw who was killing her

**Type:** AI Play / Fights. **Status:** fixed, seen in the game.

**Seen:** `rt_shara_53`, turns 16957 to 17271, Fisherman's Rock. Mazoga (133 health) challenged Mogens. Two of the gang went for Shara, Mogens and one more for Mazoga. Shara had 337 health and fought her two from behind the shield for 33 seconds. Mazoga killed one and died with Mogens at 36 health. Shara still had 275.

**Cause:** the game calls somebody an enemy only if they are after the player. Mogens was after Mazoga, so he was marked as no enemy, and the fight never considered him. AI-511 covered only those the game already counts as enemies.

**Fix, for every character and both drivers:**

- Whoever is after somebody who goes with her counts as her enemy, if to fight them is no crime: a creature, or a person whose factions are all outside the law. Mogens' gang is. Everybody else stays as the game says (`companions.an_enemy`, `reach.observe`).
- In a fight she goes for such a one first, up to 900 units away, until it is dead. A real one comes before a summoned one.
- She does so only while she has at least half of her health and her friend is worse off than she is. An enemy in reach with less than 30 percent health is finished first.
- One she cannot get at for ten seconds is given up (`duel._at_friend`).

**Tests:** `tests/test_play_companions.py`, `tests/test_duel_kinds.py`.

**Check on recorded play:** in the last 40 sessions the rule marks 15 enemies in three sessions, all of them bandits, Mythic Dawn, Daedra or a troublesome animal. No townsperson.

**Seen in the game:** `rt_shara_54` started again just before the same fight. Shara went for Mogens first, then for each one who was after Mazoga. All four and their Zombie were dead after 63 seconds of play. Mazoga lived with 61 health, and the quest went on in the County Hall.

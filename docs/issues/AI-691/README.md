# AI-691: Hid from an enemy who summons

**AI Play / Fighting** · fixed in code and tests · found on 2026-12-26 in `rt_shara_46`

Shara (327 health) waited behind corners for a Necromancer (70 health), who stayed 700 to 1,100 units away and sent seven creatures, one after the other.

**Fix**, for every character:

- Nobody hides from an enemy that can summon.
- While a summoned creature is about, she goes for its summoner also when they are out of sight or on another level, if the game has a way between the two. Before, only one in sight on her floor counted ([AI-639](../AI-639/README.md)).
- Hiding "worked" for an enemy whenever the two met, even when she had gone to it. Now it counts only when she was waiting.

Not yet seen in the game.

Test: `tests/test_duel_kinds.py`.

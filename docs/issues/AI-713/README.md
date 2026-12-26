# AI-713: She turned her back on a Clannfear to chase a caster far below

**AI Play / Fights** · fixed in code and tests · found on 2026-12-26 in `rt_shara_53`

In the tower of the Oblivion gate at Leyawiin a Clannfear stood 195 units from Shara. She ran down the ramp instead, after a Dremora Caitiff 1,338 units away. The Clannfear struck at her back. The fight took 97 seconds and she lost the height she had gained.

**Cause:** she goes for the caster while a summoned creature is on her (AI-639, AI-691). The rule only checked that a summoned creature was somewhere in the fight. This one, a Scamp, was 1,437 units away.

**Measured:** the same thing happened in five fights of `rt_shara_45`, `rt_shara_46` and `rt_life_41`.

**Fix**, for every character: with an enemy within 400 units that nobody summoned, she only goes for a summoner who is as near as that.

Test: `tests/test_duel_kinds.py`.

Open: not yet seen in a new game run.

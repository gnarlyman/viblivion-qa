# AI-669: Spells far down the list could not be chosen

**AI Play / Magic** · fixed in code and tests · found on 2026-12-26 in `rt_life_29`

Mazgra wanted to train on a skeleton she summons herself. She opened the spell list, tried every tab, did not find Summon Skeleton, and gave up. The plan took that for a failed step, twice.

**Cause:** the game tells the harness only about the first nine rows of a list. She knows 19 spells and powers, and Summon Skeleton stands below them. For the pack, chests and shops there are the choices "Scroll up" and "Scroll down". The spell list had none.

**Fix:** the spell list has them now. A spell that is looked for by name (summons, shields, Water Breathing, Flare, training) is searched to the end of the list, and so are her healing spells.

Tests: `tests/test_play_combat_magic.py` (`test_a_spell_far_down_the_list_is_found`).

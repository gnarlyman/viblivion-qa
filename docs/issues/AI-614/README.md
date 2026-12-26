# AI-614: She killed Farwil, whom she had come to save

**AI Play** · fixed · seen in `rt_shara_16`, 3,354 to 3,389 s

Farwil Indarys stood behind a Dremora that had 6 health left. Shara began a power attack. The Dremora died first, and the blow landed on Farwil. The game forgives a friend's blow only while the friend fights somebody else (`Actor::AttackedBy`), and that fight was just over. Farwil attacked her, and she killed them like any other enemy.

**Fix**

- She holds a blow when a friend stands beside or before the foe, or behind a foe that is about to fall. She steps round to a clear line, shield up. In 13,000 recorded fight steps this would have happened 19 times, all of them in this fight.
- When a friend attacks her after a blow of hers, the fight ends and she yields: shield up, and use them (`TESNPC::Activate`). The harness remembers who was hit by mistake (`play/companions.py`, `play/truce.py`).
- Until they accept, attacks on them are not offered. An evil character may still fight back.

**Changed with AI-639:** in `rt_life_15` friends beside the line kept Mazgra from 932 blows. A blow hits only the body nearest to where the attacker looks. She holds back only for a friend in that line, and not for long.

**Open:** arrows, staffs and spells do not look for friends in the line yet.

Tests: `tests/test_play_companions.py`, `tests/test_rt_play_life.py` (`test_a_friend_whom_her_blow_hit_is_no_target`).

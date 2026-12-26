# AI-718: A bandit busy with somebody else was offered four times and refused four times

**Type:** AI Play / Fights. **Status:** fixed in code and tests, not yet seen in the game.

**Seen:** `rt_life_47`, decisions 277 to 284. A bandit first came for Mazgra, then fought an Orc. The attack was offered again and again and answered with "It is after someone else, not you". Four refusals in 15 seconds, each a call to the decision model.

**Cause:** the situation keeps a "grudge" (AI-352): whoever was hostile near her stays a target until it dies. The attack itself follows another rule and refuses an enemy that fights somebody else, has no way to her or is behind a gate.

**Fix, for every character and both drivers:** the grudge holds only while the attack would not be refused. Both ask the same question now (`reach.refusal`, `situation_v1/tracking.py`). An enemy after a friend may still be attacked.

**Tests:** `tests/test_situation_v1.py`.

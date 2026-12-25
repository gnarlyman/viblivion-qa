# AI-485: "Liked well enough", and he still refuses

**Status: FIXED on 2026-12-24 in code and tests. Live evidence is still to come.**

## Seen

Soris Arenim has the staff that the Bravil recommendation needs. He sells it to whoever he likes at 70, and has other refusals for 50 and
for 30. `life_01_038` was told that 30 is enough, then 50, and asked him five times in vain (decisions 318, 323, 339, 343 and 368). It went
to his wife, came back, bribed him twice on its own idea and bought the staff at 74 (376): 58 decisions.

## Fix

Among the answers a person can still give, the one that sets a later stage of a quest she has begun counts. The persuasion that follows aims
at that.

`dialogue_gates.py` (`Gates.gated`). Tests: `tests/test_play_dialogue_gates.py`.

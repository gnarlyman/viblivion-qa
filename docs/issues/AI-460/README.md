# AI-460: Healing at 233 of 236 while a friend is under attack

**Status: FIXED on 2026-12-24 in code and tests. Live evidence is still to come.**

## Seen

`onward_try_039`, decisions 60 to 71, The Killing Field. After the first goblin of the second wave the character healed from 233 to 236 of
236. After the second it healed from 228. That took 636 frames, about ten seconds. The goblins were on Rallus and Antus all that time, and
both brothers died. The quest ended without its reward.

## Cause

After a kill comes healing, unless an enemy is near. An enemy that is after somebody else and more than 300 units away does not count as
one, so that it does not stop a walk.

## Fix

While somebody near who is no enemy is attacked, there is no healing after a kill and no hour of waiting, as long as at least half the
health is left.

`care.friend_needs_her`, `care._after_kill`, `care.attack`. Test: `tests/test_play_care.py`.

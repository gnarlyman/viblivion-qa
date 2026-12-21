# AI-314: Auto Attempt on locks far above the character's Security broke every lockpick

- **Domain:** AI Play Issue (`AI-*`), play harness (`src/vibqa/play/session.py`).
- **Sessions:** DeepSeek v15dl `20261219_123331_ce4d` (t35, t131, t146) and v15do `20261219_133106_c321` (t29, t77), build 323.

## What happened

| Lock | Auto Attempts today | Opened | Picks broken |
|---|---|---|---|
| Very Easy / Easy (Security 6) | 4 | 3 | 1 |
| Hard (Security 7-8) | 5 | 0 | 4 |

DeepSeek (a vampire looking for sleepers to feed on) tried Hard doors at Security 7-8 until it ran out of picks.

## Fix (harness)

- `PlaySession.LOCK_SKILL`: Security needed for Auto Attempt by lock level, from the game's skill tiers: Very Easy and Easy 0, Average 25, Hard 50, Very Hard 75.
- `_lock_beyond_skill`: Auto Attempt is refused when the lock's level (read from the game's lockpick menu) needs more Security than the menu shows, or when it would spend the last pick on anything but a Very Easy lock. The hint says to close it and find the key, open other containers, or raise Security on easy locks or with a trainer once there is gold to spare.
- `_lock_level_note`: a targeted door or container whose lock level is beyond Security (last save) carries `lock_note` before it is opened.

## Verification

- `tests/test_play_care.py::test_auto_attempt_is_refused_above_the_characters_security`, `::test_a_lock_beyond_security_is_noted_on_the_target`. Live check pending.

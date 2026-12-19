# AI-307: a locked "no one seems to be home" door was retried until the run stalled

- **Domain:** AI Play / interaction (`src/vibqa/play/session.py::_note_locked_home`, `_locked_home`)
- **Status:** Harness fix in place; live check pending.
- **Seen in:** Haiku v17cf `20261219_101221_7905`, build 135, The Siren's Deception. It ended `stalled` at t1282.

## What happened

- At Gweden Farm at 01:38, Haiku activated `Wooden Door to Gweden Farm` (`00092637`). The game showed "The door is locked and no one seems to be home." Haiku chose Done and activated the door again, six times.
- The AI-284 inert-activation guard did not fire, because each try opened a message menu, which looks like a result.

## Fix

- When a message menu with "no one seems to be home" follows an `activate`, the harness records the target door and the game hour.
- Activating that door again within `LOCKED_HOME_RETRY_HOURS = 2` game hours is refused with a hint: the same message will repeat; check the journal for where and when to go; wait a few hours or do something else; picking a home's lock is trespassing.

## Verification

- `tests/test_play_care.py::test_a_locked_home_is_not_retried_until_hours_have_passed`. Full suite: 2658 passed; ruff clean.

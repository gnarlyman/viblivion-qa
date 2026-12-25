# AI-411: A finished part ended without a save, so the next one began before its end

**Status: FIXED on 2026-12-24, seen live.**

## Seen

`onward_try_027` took the Sigil Stone of Kvatch by herself, and the gate closed: "Goal met", 124 decisions, 21 kills, no death. The next
part, `find_heir` (`onward_try_028`), began inside the Sigil Keep again, with the gate still open and the Stone in its place, because it
started from `onward_try_027_t05497`. That save was made about two and a half minutes before she took the Stone.

## Cause

A part ends as soon as its goal is met, and the next one starts from the last save. A save at the end was asked for
(`goal_completed`), but a save needs a quiet moment. The gate's collapse moves her to Kvatch through a loading screen, and the last look
fell into it (`mode 5`, faded). The save was put off to a later turn, and there was no later turn.

## Fix

- A part whose goal is met waits up to 20 seconds of game time for the loading screen, the fade or a message to pass, closes a lone
  message box, and saves.
- When something else is in the way, such as an enemy near her, water or the journal's notice, she plays on for up to ten more
  decisions until the save is made.

`PlaySession._save_on_goal` in `src/vibqa/play/session.py`.

## Checked

- `tests/test_play_checkpoints.py`: a loading screen that passes, one that never ends, an enemy at the other side, and her death.
- `onward_try_029` played the end of Kvatch once more from `onward_try_027_t05497`: 16 decisions, "Goal met". The save
  `onward_try_029_t00621` was made in front of the closed gate, and `find_heir` (`onward_try_030`) started from it. The wait spent its 20
  seconds on the journal's notice before she closed it. Now it leaves that to her at once.

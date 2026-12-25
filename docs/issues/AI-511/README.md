# AI-511: she walked away from somebody who followed her, and they died

**AI Play / People** · fixed in `src/vibqa/play/companions.py` (new), `reach.py`, `trip.py`, `onward.py`, `care.py`, the shim

## What happened

`shara_after_068` let Dar-Ma out of her cell in Hackdirt. Dar-Ma followed her into the inn, with two of the Brethren behind them.
Shara had 277 health, they had 95 and 88. She went on to the street door and out. Dar-Ma stayed behind in the fight, 900 units
away at 44 percent, and died.

## Cause

- An enemy that is after somebody else did not count as hers, so nothing ended the walk or the automatic step through the door.
- A door takes only those along who are just following. Somebody in a fight stays behind.
- Nothing told her that Dar-Ma followed her at all.

## Fix

- The shim reads the game's own list of followers (`follows`).
- Whoever attacks one of them counts as her enemy. A walk ends once to say who is attacked and by whom, and again when they are
  below half their health.
- No door is taken automatically while a follower fights.

## Checked in the game

| Session | From | What happened |
|---|---|---|
| `darma_lab_1` | the inn, scripted | The walk ended with `companion_attacked` and named the attackers |
| `darma_real_1` | the caverns, played by the model | It killed five or six of the Brethren. Dar-Ma was dead at decision 21. Nobody had talked to her, so she was not a follower yet |
| `darma_real_2` | the inn, played by the model | The walk ended after 25 frames and the model attacked at once. Six Brethren killed Dar-Ma within 16 seconds |

So the harness no longer leads her away, and she stands by her follower. It does not save Dar-Ma from six attackers at once.
The quest goes on without her: Seed-Neeus is told and it ends.

Tests: `tests/test_play_companions.py`.

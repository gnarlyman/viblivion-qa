# AI-421: The heal after a kill often did nothing, and she went on wounded

**Status: FIXED on 2026-12-24 and seen live.**

## Seen

`shara_after_043`, decision 101, before the ruins of Pale Pass: two ogres dead, 100 of 255 health left, and all 110 magicka, which is worth
about 170 health. The heal after the fight cast once, gained nothing and stopped. The game refused to wait, because a third ogre was after
her that had no way to her. So she went through the door into the ruins at 100 health, met undead there, went out to the ogre, and in
again. It took eleven decisions to get back to full health.

`onward_try_031`, decision 7: the same lost cast, and then a potion (AI-419).

## Cause

- The key for the spell came while the sword was still swinging, and the game ignored it. No magicka went. The heal took "no gain" for an
  answer.
- There is a pause of one second for this, but only when the action before was a fight. The heal after a kill belongs to the fight's own
  action, so it looked at the one before that and waited a tenth of a second.
- The hint on what the game refuses near enemies (AI-409) said "walk on, or through a door", and not that healing by magic still works.

In all sessions of the three careers:

| Heal | Casts begun | First cast lost, and gave up |
|---|---|---|
| after a kill, 0.1 s pause | 121 | 30 |
| asked for by the player, 1 s pause after a fight | 50 | 1 |

(In another 27 an enemy was close by then, which is a good reason to stop.)

## Fix

- The heal after a kill waits the full second.
- A cast that took no magicka is repeated, twice at most (`_Recovery.not_cast`).
- The hint says "Use heal now, which works. Then walk on" while she is hurt and those after her have no way to her.

Tests: `tests/test_play_care.py`, `tests/test_play_enemies_near.py`.

## Seen live

All seven heals after a kill in `shara_after_044`, `onward_try_035` and `life_01_031` were cast. Six ended at full health, and a message
box cut one short.

**Class:** AI play / harness issue. Not a game issue.

## What happened

Urzara (`batch1_knight_043`, build 393) met a Spriggan, a Black Bear and a Pale Pass Ogre Stonewrecker around the door between Serpent's Trail and Pale Pass.

**1. The door did not part them.** She went through it five times in 76 seconds (turns 14 to 27) to "pull and isolate" one or to get away. The Spriggan and the bear were beside her again a few seconds later each time. Health 211 to 143. On both sides she was offered the door again.

**2. Then she ran for Bruma with all three on her.** At turn 29 they stood 69, 70 and 79 units away. The plan said to leave "through the trail's Cyrodiil exit instead of returning to Pale Pass".

| Turn 30, `travel` past enemies | |
| --- | --- |
| Health | 174.1 to 12.3 |
| Time | 671 frames |
| Moved in all | 64 units |
| Potions drunk | 3 |
| Result | `arrived` |

She was boxed in, pushed to and fro in front of the door, and died at turn 31.

## Causes

- **The way led to the wrong door.** Option 0 of the survey for "Bruma" was a City Gate by way of `0001C1C1`, back to Pale Pass (3 doors, 35,731 units, `back_to_previous`). Bruma North Gate by way of `0001C17E`, the Cyrodiil exit, was in the same list (2 doors, 35,827 units). Travel takes option 0. A difference of 96 units decided it. The plan's own words and the enemies at that door did not count.
- **A run is offered with enemies at arm's length.** `heels.py` (AI-801) ends a run only when one enemy keeps biting and can be beaten. Here the fight could not be won, so the run went on although she was not getting anywhere.
- **Followers are not remembered.** Enemies that came through a door after her are no reason against using the same door again.

## Possible fix (not tried)

- With ways of about the same length, take the one that does not go back through the door the enemies came by.
- End a run that has not gained ground after a few seconds with enemies beside her, and say so.
- After somebody has followed her through a door, stop offering that door as a way to part them.

## Not known

Whether she could have lived at turn 29. She had 174 of 318 health and three enemies on her. The choice that lost most was probably earlier, at turn 16, when she turned back to the door at 234 health.

## Evidence

`E:\ViblivionQA\ai_sessions\batch1_knight_043`: `events.jsonl` turns 9 to 31, `turns.jsonl.xz` rows 1177 to 1215 (survey rows in row 1214).

Related: AI-682, AI-801, AI-816.

**Correction:** the five passes through the door took 70 seconds (17:58 to 19:08), not 76.

## Seen again in part (build 398, 2026-12-28)

`batch1_knight_070`, turns 188 to 214: Urzara went through the doors between The Flesh Spire and Rending Halls six times in all, with enemies in both rooms. Dremora Kynreeve `FF003F3B` came through after her. The same door was offered again as a way to "pull and isolate" or to "funnel or disengage". Health 188 to 139. The third cause above, "Followers are not remembered", was not part of PR #91 and is still open.

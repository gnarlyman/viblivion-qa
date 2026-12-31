# A quest at a standstill is known, but still told first and followed

**Domain:** Harness / AI play (`play/tracker.py`, `play/quest_spots.py`). The dead scene itself is a flaw of the original game script, not of our build.
**Found by:** soak incident #391, `vanilla_new_good_042` (Brienne), Cheydinhal Bridge Inn.

## What happened
"Corruption and Conscience" (MS10, 00017838) stands at stage 97. Garrus Darellium (0003C2BF) should come to the inn, but is switched off in every save since `vanilla_new_good_007`. About 460 decisions and 61 of 84 plans of session 042 went to this quest.

## Why Garrus is gone (original `MS10Script`)
In session 007 Brienne gave Garrus the letter (stage 95) and waited two hours **beside** Garrus. The "two hours later" block set stage 97 and `GarrusBridge = 1` while Garrus still stood there. When Brienne left, the `GarrusMoved == 0` block disabled and moved Garrus. Nothing enables Garrus again.

## The harness fault
The harness had counted 42 visits without news (`quest_calls`), and `quest_spots.silent()` gave a reason to leave the quest alone. But:
- the goals page still told the quest in full, at the front
- the rest between two looks was capped at one day (since #340), so it never grew
- the pilot refuses only `travel`/`go_to` with the quest's own title, not a plan for that quest or a walk to the inn by name

## Fix
- goals page: a quest at a standstill comes last, with its reason, and never in full
- the rest doubles again with each look in vain: 1, 2, 4, then 7 days
- open, `rt_play/pilot.py` (agy): refuse a plan whose `quest` is silent
- idea: do not wait hours beside somebody whom a quest is about to send elsewhere

## 2026-12-31: merged (#417)
Goals page, "under way" and the growing rest are in. Open: the pilot refuses a plan whose `quest` is silent (Team 1). Not yet seen in a career.

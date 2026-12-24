# AI-377: the quest comes first; no enemy is a duty

**Status: FIXED. In `shara_kv_rt7` and `rt8` she took the key and went straight on, with no trip back for an enemy.**

- **Seen:** `shara_kv_rt2`, a Kvatch run in real time. She had the Sigil Keep Key and could go on. For an hour and 460
  decisions she went out of the tower and in again, 46 times through the same two doors, for a Scamp far below that had
  hit her once and had long forgotten her. The run was stopped by hand.
- **Cause:** a rule from early testing: every enemy that attacked her must be seen dead before the goal is finished.
- **The user:** "that rule was for early testing, get rid of it. She should primarily seek to complete the quest, always,
  any quest. Killing enemies helps to assure this but should not hold up the quest."

## Removed

- The refusal to take the Sigil Stone while an attacker lives, and the reminder of missing attackers at every decision.
- The search that led her back to a missing enemy, over the guide and the route she had (`attacker_route.py`).
- The exception that kept a chase going, however far, when the enemy had attacked before.
- "Every enemy that attacks you must die" in the goal text, and the same test in `tools/kvatch_audit.py`.

## Now

- The model is told for every goal: the quest comes first. Fight what bars the way or keeps after you, when that helps.
  Never go back for an enemy.
- `attackers.py` still notes who is attacking her, for as long as it is after her. That tells a fight from a quiet place.
- A run can end with enemies alive. `tools/duel_audit.py` still counts them, as information.

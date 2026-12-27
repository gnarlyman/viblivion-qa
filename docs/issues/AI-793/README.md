# AI-793: Stood before every clue of the quest and examined none

**Type:** AI Play / Quests. **Status:** fixed by [#74](https://github.com/gnarlyman/viblivion-qa/pull/74), played. Found on 2026-12-27 in `canvas_1`, quest Canvas the Castle.

**Seen:** she walked up to the Unusual Painting once and to the Paint Stained Carpet three times, "arrived", and went on to the next place. Each clue counts only once it has been examined.

**Cause:** a `travel` of the plan is done when she arrives. `go_to` used such things on arrival, `travel` did not. And nothing told the planner that these things are where the quest goes on.

**Rule now, for every character and quest:**
1. What a thing does when it is used, and at which stage of which quest, is read from the scripts of the game (`quest_uses.py`). Counted are things that set a stage, or a mark that the quest's own script looks at.
2. The journal says what is left to use or examine, and `travel` with the quest's title goes to the nearest one.
3. She uses it when she gets there. A chest is opened, looked into and closed. Nothing is taken.
4. Any other thing with a script that the plan went to by name is used once, too. Not used by itself: gates and their switches (they have rules of their own), and what asks for an offering.

A choice between several levers, or a thing that needs something from her pack, stays a decision.

**In the game data:** five quests wait for such a thing (Canvas the Castle, The Roots of Madness, Sheogorath, Rebuilding the Gatekeeper, The Battle for Castle Kvatch). 441 kinds of things do something when they are used.

**Played:** `canvas_3` and `canvas_4` had all three clues in about 3 minutes.

**Code:** `quest_uses.py` (new), `onward.py`, `vision.py`, `tracker.py`, `session.py`, `levers.py`, `rt_play/pilot.py`. **Tests:** `tests/test_play_quest_uses.py`.

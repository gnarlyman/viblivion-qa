# Who talks only to a friend, and says so in the greeting

**Class:** AI Play issue (harness).

**Seen:** `vanilla_new_knight_053/054` (Mograsha), "Information Gathering". Ajum-Kajin (`000356DE`) sat in Modryn Oreyn's house and answered each of nine `ask` with "I won't talk to you! Never! Do your worst." The list held only Persuasion and Goodbye. Mograsha asked for "Blackwood Company", "How many are there?", "Who is your leader?", cast Captivate four times, practiced in between, and nothing told what was missing.

**Cause:** the game holds his answers back in the *greeting*: GetDisposition >= 70 at stage 45 and >= 90 at stage 55 open the three questions. `dialogue_gates` reads such conditions for every topic but greetings, so the free rounds, the Charm and the gold that `talk` uses elsewhere never started. In the whole game eleven quest steps greet like that (Jauffre, Eridor, Barthel Gernand, Vicente Valtieri, Teinaava, the guests of "Whodunit?").

**Fix:** greetings that open something for a friend count like a topic that is held back. Somebody with an empty list is won over first (free rounds, Charm, gold), and is then spoken to anew, since a greeting comes only as a talk begins. When nothing gets there, the answer says which disposition it takes.

**Second fault, seen at the end of 054:** four bribes had brought him to 96, which was enough. Then "Close this menu" pressed Tab five times in the persuasion menu, where Tab does nothing, and the session ended `stalled`. `rt_play/moves.py` knows "Exit" and "Close" as the button to leave by, but the wheel's is "Done". Owner: agy.

## `rt_play/moves.py` Fix (`gnarlyman/viblivion-qa#518`)

- Merged [gnarlyman/viblivion-qa#518](https://github.com/gnarlyman/viblivion-qa/pull/518) (`15d04482`):
  - `src/vibqa/rt_play/moves.py` (`_menu`): Recognize `"Done"` as the leave button when `kind == "persuasion"`, so `"close"` clicks `"Done"` instead of pressing `Tab`. Non-persuasion menus remain unchanged.
  - `tests/test_rt_play_life.py`: Added `test_ai1214_persuasion_menu_leaves_via_done_button`.
- Verified: `pytest -q tests/test_rt_play_life.py tests/test_rt_play_moves_results.py` (`296 passed in 6.52s`), `ruff check src/vibqa/rt_play/moves.py tests/test_rt_play_life.py` (`All checks passed!`).

## Correction and fix

The greeting is only half of it. His own script (`FGD07AjumScript`, GameMode) sets stage 45 from a disposition of 70 at stage 40, and stage 55 from 90 at stage 50. It is the only script of the game that waits like that. Both are read from the game data now.

Lab `lab_ajk2`, from Mograsha's own save `vanilla_new_knight_054_t13975`: 56 to 73 in two free rounds and the first questions opened; then 73 to 91 with two free rounds and one bribe of 114 gold, and the last ones opened.

The persuasion menu ("Done" as the way out) was fixed by agy in #518.

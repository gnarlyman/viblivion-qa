# AI-801: Ran on with a mountain lion at her heels until she was dead

**Type:** AI Play / Fleeing. **Status:** fixed (`9b6336da`, #74), played in a staged chase. Found on 2026-12-27 in `batch1_neutral_034` (Veyra), where it was a death.

**Seen:** on a run past enemies to the next town, one Mountain Lion kept up with her and bit her about once a second for 21 health: from 223 to nothing in 14 seconds. She never struck back. The lion had 160 health.

**Cause:** a run past enemies went on as long as she had something to drink or more than 15% of her health. Nothing asked whether she would get there alive.

**Fix, for every character and driver:** after three bites by the same enemy within ten seconds, the loss per second is set against the way that is left, at most 20 seconds ahead. When that is more than the health she has, and the enemy can be brought down before she is, the run ends with the word to turn round and fight. For a minute no long run is offered or planned while that enemy is about. A short run, to a door for example, still is.

**Checked on recordings:** 129 runs past enemies in 170 sessions. The rule ends six of them, the fatal one at 160 health. In two of the six she got to where she was going. That is why the rule also asks whether the fight can be won, which the replay could not check.

**Played,** the same save with a Mountain Lion placed beside her and 36,000 units to go:

| Session | Code | Result |
|---|---|---|
| `lion_lab_old2` | before | dead on the run |
| `lion_lab_new3` | after | turned round at 165 of 270 health, killed it, healed to 270, ran on 24,000 units. A second lion then came, and she turned round again at 198 |

**Code:** `heels.py` (new), `trip.py` (`run_down`), `onward.py`, `session.py`, `rt_play/moves.py`, `rt_play/pilot.py`. **Tests:** `test_play_trip.py`, `test_play_prospects.py`.

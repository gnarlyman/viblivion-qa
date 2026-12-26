# AI-636: She asked the one person who could not answer yet

**AI Play** · fixed, checked against the game data, not yet seen in the game · seen in `rt_life_14`, decisions 285 to 415

Only a Benirus can open the secret room in the haunted manor. Mazgra knew where Velwyn was and went there four times. Each time Velwyn said "You got quite a deal on that house."

The game wants the trail first. Somebody in The Count's Arms has to say that Velwyn has left, and somebody in the Elven Gardens where they are staying. Only then does Velwyn talk about the manor.

**Fix, for every quest with such a step (42 of them, 104 answers):** `hearsay.py` reads from the game data who may say it, where, about what and at which stage. The log line of the quest now says so: whom to ask, where, about what. `travel` with the title of the quest goes to one of them. Who has been asked in vain at a stage is not named again, and after three the hint is dropped.

**Also:** what the planner had read in the guide or the journal stayed with it after the quest had moved on. At stage 45 it still read what to do at stage 35. Such notes are now dropped when the journal moves (`pilot._still_true`).

Test: `tests/test_play_hearsay.py`, `tests/test_rt_play_life.py` (`test_a_guide_that_was_read_at_an_older_stage_is_not_told_again`).

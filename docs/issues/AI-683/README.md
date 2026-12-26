# AI-683: Did not do at once what the journal had just asked for

**AI Play / Planning** · fixed in code and tests · found on 2026-12-26 in `rt_life_30`

"The Great Gate has opened! I must enter it at once." The plan already had that as its fourth step. But the fast model gets only the next one or two steps, and a new plan takes ten seconds. In that time it chose to flee to Chorrol, and then to fight again. Martin was slain 15 seconds after the gate had opened.

**Fix**, for every character: when a new journal entry names the place of a later step, and only steps of the fight lie before it, that step is next. With enemies about it runs past them (AI-682). The steps that are left out are reported to the planner.

If something else lies before it, such as searching a body, the order stays as it is, and the new plan decides.

Not yet seen in the game.

Test: `tests/test_rt_play_life.py`.

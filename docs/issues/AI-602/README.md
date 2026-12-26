# AI-602: She went back for what she had been told already

**AI Play** · fixed · seen in `rt_shara_16`, 402 to 565 s

For "Allies for Bruma" Shara asked the Count of Cheydinhal, asked him again a minute later, and then crossed the map to ask the Countess of Chorrol, who had promised her soldiers in the session before. About 100 seconds for nothing.

**Causes**

- The next plan was written while she talked to the Count, so it still had "travel to the Count: ask about Aid for Bruma". Only steps that say "ask" were checked against talks she has just had.
- The journal shows the newest entry of a quest. This quest has a part for each city, and the entry about the gate outside Chorrol hid the promise.

**Fix**

- A journey whose only purpose is such a talk is dropped too. One to a smith or a merchant is not.
- Twelve quests in the guide have a step with several parts (`"parts": true`: allies, souls to gather, prisoners, crystals, witnesses). For them the plan is told first what the journal says is done.

Checked on Shara's save: "Done of it: I spoke to the Countess of Chorrol. She promised to send some of her best soldiers …"

Tests: `tests/test_play_quest_guide.py` (`test_what_is_done_of_a_step_with_several_parts_is_said_first`), `tests/test_rt_play_life.py` (`test_a_new_plan_does_not_send_her_to_the_one_she_has_just_asked`).

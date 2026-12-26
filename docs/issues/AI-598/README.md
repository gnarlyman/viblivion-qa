# AI-598: She talked to the man who was painting her way out

**AI Play** · fixed · seen in `rt_shara_15`, 1665 to 2050 s

In "A Brush with Death" Shara gave Rythe the Brush of Truepaint. He said that he would paint an exit, and went to his spot. One second after he got there she spoke to him again. The exit never came, and she spent the last six minutes of the session looking for it.

**Causes**

- Rythe paints for three seconds. His script sets that time only once (`MS14RytheScript`: `setpackduration 3`, then `Duration` is 1). A talk breaks the painting off, it starts again without an end, and the quest stays at stage 72. This is how the quest is written, so it is no bug of our build. Not compared with Retail.
- She may not ask somebody again who has told her everything, unless there is news. The text of the news that the talk itself had brought was read a moment later, and counted as new.
- The search for "Return Portal" said "scenery may be part of a larger surface". That door is switched off until the quest brings it, and such doors were left out of the index.

**Fix**

- News is a new quest or one that moved on, not the text about it. Until then, or for three hours, whoever has told all is left alone: no talk, and no "activate" either.
- The search knows doors that a script opens later (24 of them, also the portal in Cloud Ruler Temple) and says that they come "only once its quest has got that far". They are no way for a route until then.
- When the plan leads to such a thing and it belongs within 2,500 units of her, she waits there and listens instead of searching.

**Checked in the game:** `rt_shara_16`, from the save before the talk. She gave him the brush at 98 s, listened, took the exit at 122 s, and the quest went on to stage 80.

Tests: `tests/test_play_world.py` (`test_a_door_that_a_script_opens_later_is_known_and_no_way_yet`), `tests/test_rt_play_life.py` (`test_the_news_of_a_talk_is_no_reason_for_a_second_one`, `test_what_the_quest_will_bring_here_is_waited_for`).

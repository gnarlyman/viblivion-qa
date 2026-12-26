# AI-542: She saw the person she was looking for down the street and walked across town to somebody else

**AI Play / `rt-play`** · fixed in code and tests

`rt_shara_06`, turns 2747 to 3310: Aldos was dead and the journal sent Shara to Llevana. She came out of Llevana's house, looked for
her and found her 5,611 units down the street. She then went to Garrus in the castle and all the way back: about 100 seconds.

Three causes, all fixed:

- Out of doors each cell is one square of the map. Llevana had been noted in one square and stood in another, so `onward` took her for
  somebody else and gave the question back. People now count as the same in the whole town (`onward._goes_on`). `situation-v1` had this too: it
  cost it a question to Sonnet each time.
- "Travel to Llevana" passed for done after the look at the map. Now a walk that did not begin counts as a try, and the row "Travel to
  Llevana, found when she looked for her" carries out the step (`RtPilot._judge`, `_moves`).
- "Listen" ended with "quiet", because nobody spoke any more. That passed for a failed step and brought a new plan that sent her back.

Also: in a talk with a "Goodbye" the list no longer offers a second way to leave. She closed the talk with Llevana halfway and had to hear it
again.

Tests: `test_out_of_doors_a_person_seen_down_the_street_is_the_one_she_looks_for`, `test_a_way_that_was_only_looked_up_is_not_walked`,
`test_nobody_spoke_is_the_end_of_listening_and_no_failure`, `test_a_talk_is_left_with_goodbye_where_there_is_one`.

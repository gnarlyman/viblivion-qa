# AI-607: Sent back to somebody with a question, she said nothing

**AI Play** · fixed · seen in `rt_shara_16`, 1,305 to 1,615 s

For the Leyawiin recommendation Agata sent Shara to ask Dagail about their father. Shara walked to Dagail, stood there, and went to Fort Blueblood without a word. In the fort the plan noticed, and she went all the way back: about 5 minutes.

**Cause:** on arrival she speaks to a person, unless she did so within the last three hours of the game. She had, half a minute earlier. That Agata had moved the quest on since then did not count.

**Fix:** once a quest has moved on after a talk, she speaks to that person again, and asks about their quest topics again.

Tests: `tests/test_play_onward.py` (`test_looking_for_somebody_by_name_is_going_there_and_asking`).

# AI-697: Killed at a door that could not open

**AI Play / Navigation** · fixed in code and tests · found on 2026-12-26 in `rt_life_41`

To get away from Kathutet, Mazgra set out for the Forbidden Grotto. The way led through the Flooded Grotto, past two Daedra, to a door that opens only while one wears the Bands of the Chosen. She did not have them, tried the door three times, and died there.

**Cause:** what a door asks for was known only after it had been tried.

**Fix**, for every character:

- The script of a door is read for the things without which it never opens. In the whole game that holds for seven placed doors: four in the grottoes of Paradise, the well and the ladder of the Dark Brotherhood sanctuary, and one in Hunter's Run.
- Such a door counts as shut until she has the thing (or wears it, where it has to be worn). A place behind it is "shut off", with the reason and, if one person has it, who. The plan hears that at once and no walk begins.
- Paradise and the towns are now treated like the planes of Oblivion: a place on another level without a known way is said to have none. Before, the upper door of the Forbidden Grotto, 3,800 units above her, looked like another way in. Checked against the 272 completed walks in such places from the last 300 sessions: none speaks against it.

Tests: `tests/test_play_told.py`.

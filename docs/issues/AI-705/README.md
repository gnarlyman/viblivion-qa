# AI-705: A quest's target without a name could not be found

**AI Play / Quests** · fixed in code and tests · found on 2026-12-26 in `rt_shara_52`

In "Ulterior Motives" Mercator sends the player to a meeting north of the Cursed Mine, after 2 AM. Shara waited at the door of the mine, 7,500 units from the spot. Nobody came into view, and she left.

**Cause:** the quest points at a mark on the ground. It has no name, so no plan could ask for it, and nothing said that it exists.

**Measured:** of about 1,150 targets that quests have in the game data, about 125 have no name.

**Fix**, for every character and quest: such a place is found by the title of the quest. The journal and the quest list say so: "It points at a spot now (place). travel with query <title> goes to that spot." It counts only while the quest stands at the stage that points there. Targets without any condition are left out, because it is not known which of several is meant.

**Seen in the game:** `rt_shara_53` went straight to the meeting at the Cursed Mine and won the ambush there within three minutes. `rt_life_47` went to the Dragonfires by the quest's title.

Tests: `tests/test_play_quest_spots.py`.

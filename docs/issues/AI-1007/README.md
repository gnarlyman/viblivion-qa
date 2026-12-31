**Domain:** Harness / QA Issue, AI play (guide and storage).

**Seen:** `batch1_neutral_183` (Veyra) in Fort Bulwark, quest "Wisdom of the Ages": opened both drawbridges, pulled each handle at the four Stone Guardians once, then wandered. Nothing told Veyra that each handle needs a different number of pulls.

**Causes**
1. The quest guide has an entry for each quest of the base game and Shivering Isles, and none for the 11 of Knights of the Nine (`python -m vibqa.play.quest_guide`: "Other 0 of 11").
2. The next room of the fort asks to put eight things into the eight chests they belong in. `stash.check_action` refuses every deposit into a container that is not her own storage, so that room could not be solved. The same rule blocks Adamus Phillida's desk and Roderick's medicine cabinet (Dark Brotherhood).

**Fix**
1. Guide entries for the 11 quests, checked against `Knights.esp` like the others.
2. A container whose own script counts a thing in it and then moves something on (a quest stage, or a variable of another thing) takes that thing. Owner: `quest_uses`. `stash` allows exactly that deposit.

Merged in #309. The guide tests check the 11 entries against `Knights.esp`. The rule finds ten waiting chests in the whole game, each with the right thing. Not yet seen live: the Stone Guardians with the number of pulls from the guide, and the chest room.

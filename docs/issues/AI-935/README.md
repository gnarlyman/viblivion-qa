# {ID}: A quest's thing is looked for by name, and another copy far away is offered

**Class:** AI Play / quests (harness), owner `play/vision.py` / `play/quest_things.py`. Raw incident #52.

**Seen:** `batch1_good_106`, "Revenge Served Cold". She stood in Exhausted Mine and searched for "Jade Amulet". The answer was an ordinary Jade Amulet lying at the south coast (cell `00006270`). She left the mine, travelled to Greyland, walked into the water at the edge of the world and nearly drowned (turns 1735 to 2887).

**Cause:** `quest_things` knows that the quest wants its own amulet (`00189CFE`), but the only place it has for it is the test hall. The goblin boss gets it another way. With no place, the search falls through to things of the same name, which the quest does not accept. A search for the quest's name led to the right place at once.

**Wanted:** when a quest in her log waits for a thing of that name (`quest_things.named`), the search offers where that thing is, or else where the quest points (`quest_spots.rows` for the quest). Never a namesake of another form.

# No way is known across the Shrine of the Crusader (and other places where the way opens as she walks)

**Class:** Harness / AI Play. Owner: `play/nav/plan.py::Reach`.

**Seen:** 2026-12-29, offline, while the tables of all active game files were checked (follow-up of AI-925). Not yet seen in a career. It will matter to the quest line of the Knights of the Nine.

**Facts:**
- The path data of the Shrine (`01001E1A`, `Knights.esp`) lie in ten pieces. She comes in on piece 0. The Helm is on piece 159, and nothing in the data joins the two.
- The gaps between the pieces are 108 to 392 units. The nearest piece from the entry is 245 units away and 110 higher. The floor map finds a few drops, all of them down towards the entry.
- The lower door `01001E29` and the upper doors `01001E27`/`01001E28` are on pieces she cannot come to either, so The Lost Catacombs (`010024BE`) have no way in.

**Not proven:** why the pieces are apart. The likely reason is that a script makes the floor there appear as she walks. Look at the scripts of the cell first.

**Before:** no paths of add-ons were known, so the whole Shrine counted as one place and she would have walked straight at the Helm. With the new tables the answer is "no way".

**Wanted:** a general answer for floors that a script brings, taken from the game data (what the trigger enables), not a rule for this one place. The main game has more places at whose border the way ends in the data.

**Check:** a way from the entry of the Shrine to the Helm, and a lab run that walks it.

## Also: the two inner floors of Fort Bulwark (2026-12-29)

The gate of the fort (`010026A0`) is opened by a script of `Knights.esp` and is known as a door since the tables of all active files were built. Two floors behind it (`01001CF2`, `01001432`) still have no way: their doors `01000FE0` and `01000FDE` stand on pieces of the paths (189, 215) that nothing leads to. Same question as in the Shrine.

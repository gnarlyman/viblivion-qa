# The search for an item does not know which containers hold it

**Class:** Harness / AI Play. Owner of the question "where is this item to be had": `play/shelves.py` (`where_to_get_it`) on the index of `play/world.py`.

**Seen:** `batch1_knight_117`, build 406, 2026-12-29, quest "A Venerable Vintage" (six bottles of Shadowbanish Wine). 18 searches for the wine answered "No merchant has it." and no place. Urzara went to Fort Grief, Fort Irony and Fort Carmala by guess, searched one wrong chest in Fort Irony, left it, and rode to Nerussa without the bottles.

**What the game data says:** container `SQ08WineChestFort` ("Wooden Chest") holds 2 bottles. It is placed once each in Fort Irony (`0018D930`), Fort Scinia Hall of Legends (`0018D931`), Fort Carmala (`0018D92F`), Fort Magia Garrison Blocks (`00187BB3`), Fort Vlastarus (`0018D932`), Fort Dirich (`00187BB2`) and Fort Aurus (`00187BB1`). The world index has loose items only (`_loose`), not what `CONT` records hold (`CNTO`).

**Proposal:** index the fixed contents of placed containers (`CNTO` without random lists). A search for an item then lists its containers with fort and ref, and leaves out those the save says she has emptied. That answers every quest that hides its thing in a chest, not only this one.

**Second finding, same session:** the plan step "travel Nerussa. Once six bottles are secured" was done with no bottle in her bag, as the planner had not filled in `needs`.

## Done (PR #223, 2026-12-29)
**Correction:** the text above says the index had loose items only. The search did read chests (`shelves.kept_in`), but from the master file only. It took anything in more than 8 chests for a common thing (the wine is in 9), and it was not asked while one loose bottle lay anywhere in reach.

Now `World.holding` has the certain contents of every placed container, from all active game files. A search names the 3 nearest she has not emptied and lists up to 8 places in walking order. From Urzara's position: Fort Magia, Fort Vlastarus, Fort Carmala, in 0.14 s. Leveled lists, merchants' stock and what is only there later are left out.

**Still open, moved to the planner's list:** a step "once six bottles are secured" ran without `needs`.

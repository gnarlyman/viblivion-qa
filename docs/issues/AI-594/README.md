# AI-594: She asked for a new plan four times, one floor above the drawers she needed

**AI Play** · fixed · seen in `rt_shara_15`, 498 to 561 s

The Black Soul Gem for the Cheydinhal recommendation is in Falcar's drawers in the basement of the Mages Guild. She stood upstairs, and four planned walks ended with a search and nothing else. Each time she waited 7 to 9 seconds for a new plan ($0.04 each).

**Two causes**

- **The search did not know what is in a chest.** For "Black Soul Gem" it listed Necromancers who may carry one, 174,000 units away.
- **"Mages Guild Basement" was two places.** Another town has a room with the same name. She stood beside the right door, and the walk did not start because the name was not unique.

**Fix**

- A thing that the game data puts into a few chests is found in the chest she can reach. For the gem that is "Drawers, Mages Guild Basement", one door and 1,876 units away. If the chest belongs to somebody, the row says that taking it is theft. Things found in more than eight chests are left out. The developers' own chests drop out because no door leads to them.
- Of several places with the same name, the one she can walk to within this town is meant.
- When only one chest or one person in town has the thing she asked for, she goes there.

Tests: `tests/test_play_shelves.py` (`test_a_rare_thing_is_looked_for_in_the_chest_it_was_put_in`), `tests/test_play_onward.py` (the last two).

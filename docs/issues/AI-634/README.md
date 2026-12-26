# AI-634: The middle square of 27 worlds was missing from the map

**AI Play** · fixed, checked against the game data · seen in `rt_shara_23`, decisions 22 to 77

In the Test of Courage the way on is a hatch at the bottom of a flooded shaft. Shara asked twice where the Element of Courage is and got a copy in a test cell, "no route". The planner decided that a key was missing and had her look for it for three minutes. The potion of water breathing ran out, and she drowned on the way down.

**Cause:** an outdoor cell says which square of its land it is. The game leaves that out for the square 0, 0 of 27 worlds. The index took those cells for the one that holds what is always loaded, which has no square either, and dropped everything in them. Affected: the grotto behind the hatch, and parts of the Market District, the Elven Gardens, the Arena, the Temple District, the Arcane University, Frostfire Glade and several planes of Oblivion.

**Fix:** a cell without coordinates is the square 0, 0, unless it is marked as the lasting one (`esm_names.grid_of`). It is used for the search and routes (`world`), the names of doors (`esm_names`) and the height of the land (`ground`). Where a world has a second cell for that square, as the Prison District has, the one with coordinates counts.

Checked: a search for the Element of Courage from the shaft now gives the one in the grotto, one door away through `000706AF`.

Test: `tests/test_play_world.py` (`test_the_middle_square_of_a_land_is_stored_without_its_coordinates`).

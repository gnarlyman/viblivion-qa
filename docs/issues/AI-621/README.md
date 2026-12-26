# AI-621: On the way to the Sigil Stone she went out of the tower again

**AI Play** · fixed · seen in `rt_climb_01`, turns 212 to 1036

In the Chaos Stronghold Shara went in and out of the tower eight times. From inside, the search sent her out; from outside, in.

**Cause:** the way up starts at two doors on the ground floor. Both are about 450 units from the nearest path point, so they belonged to no floor and no way led through them. AI-586 had solved this for rooms with one path only, and the tower has one on each of three floors.

**Fix:** a door belongs to the only path *of its floor*, up to 1,200 units away. In the whole game this places 12 of 3,600 doors anew. The way from the ground floor now leads through the Rending Halls and the Corridors of Dark Salvation to the Sigillum Sanguis.

Test: `tests/test_play_climb.py` (`test_a_door_far_from_the_only_path_of_its_floor_is_on_that_floor`).

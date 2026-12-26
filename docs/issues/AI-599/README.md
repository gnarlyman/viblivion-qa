# AI-599: She went back through the shrine with the exit across the room

**AI Play** · fixed · seen in `rt_life_10`, 503 to 557 s

Mazgra had the Mysterium Xarxes and stood in the living quarters of the Dagon Shrine. A door there leads to Lake Arrius Caverns. She went back into the shrine instead, to the gate that had shut behind her, and did that twice more.

**Cause:** the search listed the door in the room ("Wood Door to Lake Arrius Caverns", 6,495 units) and the caverns themselves (9,633 units, through the shrine). The place with exactly the right name won, whatever the way to it was.

**Fix:** a door in the same room that leads into the place she asks for comes first, when it is no farther than the other way and not locked.

Test: `tests/test_play_onward.py` (`test_the_door_across_the_room_comes_before_the_way_round`).

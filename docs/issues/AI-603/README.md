# AI-603: Shut in behind a rock wall, with its handle where she had come from

**AI Play** · fixed · seen in `rt_life_10`, 1,128 s to the end

Mazgra left the Shrine of Dagon through its back door, walked down a passage and stood before the "Rock Wall" of Lake Arrius Caverns. It opens with a "Turn Handle" at the start of that passage. She ran against the wall until I stopped the run.

**Causes**

- The path grid has no points in this passage. Its nearest one is behind the wall, so every route led there, also the one to the handle.
- The harness knew only gates that stand on a path. This wall does not, so nothing told her what opens it.

**Fix**

- In a stretch that the path grid leaves out, she walks back along her own trail to anything she came by there: a handle, a chest, the door.
- Things that open a path and have a switch count as gates also when they stand off every path. There are 29 more: rock walls, portcullises, drawbridges, roots.
- When a walk ends against such a gate, she goes to its switch, uses it, and walks back to the gate.

Tests: `tests/test_play_levers.py` (`test_a_wall_off_every_path_is_opened_by_the_handle_she_passed` and the three after it).

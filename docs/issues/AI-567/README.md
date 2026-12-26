# AI-567: Of eight gates of the same name she took the wrong one

**AI Play** · fixed in code and tests

The quest "Allies for Bruma" asks for the Oblivion Gate at Chorrol. A search for "Oblivion Gate" listed eight, and in `rt_shara_09` she went into the nearest. It had
nothing to do with the quest, and closing it would not have helped.

What changed:

- **The gate a quest is about comes first** in the search, and the result says for which quest. This uses the quest's list of targets in the game data. The arrow on
  the player's compass uses the same list.
- **"Oblivion Gate near Chorrol"** now looks for a gate near Chorrol. Before, it found nothing.
- A target that its quest has not switched on yet is marked as such.

Tests: `tests/test_play_planes.py`, `tests/test_play_quest_spots.py`.

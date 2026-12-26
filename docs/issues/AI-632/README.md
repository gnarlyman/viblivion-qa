# AI-632: The Countess was in her rooms, and she looked for her on the throne

**AI Play** · fixed, checked against the game data · seen in `rt_life_14`, decisions 201 to 211

The last save had the Countess of Anvil on her throne at nine in the morning. Mazgra came at half past six in the evening, found the hall empty and left. The castle courtyard was also called "TestEndGame" in what she read.

**Causes**

- The index knew only routines with fixed hours. What a person does the rest of the day was left out: 1,216 people have such an entry.
- News from the save counted as good however old it was.
- The game's own data has a working title for that courtyard.

**Fix, for everybody**

- The entry for all other hours counts too (`world._daily_package`).
- When a person kept to their routine at the time of the news, and it has them somewhere else by now, that is where to look (`whereabouts._by_now`).
- A world named "Test…" goes by its editor name: "Anvil Castle Courtyard".

Tests: `tests/test_play_schedules.py`, `tests/test_play_whereabouts.py`.

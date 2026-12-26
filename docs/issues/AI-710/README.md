# AI-710: The door in the game data was not there, another one was

**AI Play / Navigation** · fixed in code and tests · found on 2026-12-26 in `rt_life_45`

In "Light the Dragonfires" the Imperial City is attacked, and Martin has to get to the Temple of the One. Mazgra walked up to the front door of the palace eight times and did not open it. It took a minute until the model used the door by hand.

**Cause:** the city exists twice in the game data. During the attack the usual front door (`00037233`) is switched off, and another one (`0004A937`) stands seven units away. The map only knows the first one, so the walk ended before a door that was not there.

**Fix**, for every character: if the door she came for is not loaded, and another one stands within 60 units of its place, the harness walks up to that one and uses it.

**Open:** not yet seen in the game.

Test: `tests/test_play_onward.py`.

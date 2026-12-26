# AI-565: She left the sleeping, and went to somebody else's bed

**AI Play** · fixed in code and tests

Seen in `rt_shara_09`:

- She came to Jauffre at 7:18 in the morning with the news of the closed gate. He was asleep, so she did not speak to him, the step counted as done and she
  flew away. "Ask" wakes people (AI-443), so she now speaks to those who sleep, too.
- She stood in the hall of the Chorrol Fighters Guild, whose bedrolls are free for members. Only one hit was called exactly "Bed". It belonged to somebody
  else, and she went there. For a bed, she now takes the nearest one she may lie in: in the same place before one behind a door, and free before rented.
- At the bed she was asked what to do. When a level is waiting, she now lies down.
- The tower of the guild is one place with trap doors between its floors. She climbed to the next floor on the way to Modryn Oreyn, and the walk ended there,
  because the place was still the same. Now it goes on.

Tests: `tests/test_play_onward.py`.

# AI-560: The same person asked four times, and a bed nobody mentioned

**AI Play / `rt-play`** · fixed in code and tests

Both from the night at the Brina Cross Inn in `rt_shara_08`, which took five minutes.

- **Arielle.** She says all she has to say with her greeting. That did not count as "has told all she had", so the plan sent her back three times. It counts now,
  until the journal moves on.
- **The bed.** The quest wants her to rent a bed. The innkeeper's topic "Bed" was missing in what she heard about his services, and the search for a bed said "Don't
  rent a room for this", because no new level was waiting. The topic is listed now, and that advice is left out when a quest speaks of sleeping. The
  planner is told how to rent one.

Tests: `tests/test_rt_play_life.py`.

# AI-562: In a tower of Oblivion, the way up led down and out

**AI Play** · fixed, checked against the game data

`rt_shara_08` climbed the Fury Spike behind the Bruma gate. The floors of the tower do not touch: the way from one to the next goes through the Rending Halls and
the Corridors of Dark Salvation. She went to and fro between the tower and the halls for about 150 seconds.

- The search for a way knows the floors, but it aimed at one place in the goal room. For a room as the goal, that place is one of its doors, often the wrong one.
  For the Sigil Stone it found no floor at all, because the stone hangs in the air. In both cases it gave up and planned a way *out of the tower*.
  Now any floor of the goal room will do. For the stone, the halls and the chamber, every floor of the Fury Spike now has the right doors.
- Every door to the room before was called "back to where she came from", also the one that leads up. Now only the door she came through is.

Tests: `tests/test_play_floorroute.py`, `tests/test_play_vision.py`.

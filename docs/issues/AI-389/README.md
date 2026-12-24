# AI-389: practice took 42 percent of the time

**Status: FIXED on 2026-12-24, measured in a test session.**

## Seen

The last seven sessions of the two characters who prepare for Kvatch ran for 191 minutes. Casting the same healing spell over and
over took 67 minutes, and the Wait menu in between another 8 to 14. The model took 13 percent, walking 13, fights 7.

At Restoration 45 one gain takes about 100 casts and ten hours of waiting. That is 4 minutes 30 seconds on the real clock, with
nothing to decide.

## Fix

- The proxy reads a new line in a turn file, `pace N`. Until the next turn the game's clock runs N times as fast as the real one.
  The game still sees 60 frames in each of its seconds. The clock goes on from where it stands, without a jump, and the game's own
  frame limiter sleeps N times shorter.
- `protocol.hurried(session)` sets it to 4 for the steps inside it. Used for practice casts and for the hours of the Wait menu.
- Not used for walking, fighting or talking. The code between two steps takes its time too, and there it would count.

**For whoever watches:** practice and waiting look four times as fast as the rest of the game. That is on purpose.

## Measured

`pace_test_001` and `cast_test_002` started from the same save and practiced twice each.

| | Casts to a gain | Hours waited | Real time for 100 seconds of the game |
|---|---|---|---|
| `cast_test_002`, before | 38, then 42 | 6, then 7 | 100 s in real-time play |
| `pace_test_001` | 38, then 42 | 6, then 6 | 30 s |

The pictures show the spell in her hand as before.

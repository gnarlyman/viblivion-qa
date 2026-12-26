# AI-550: She fumbled for things on tables and floors

**AI Play / Aim** · fixed, checked in the game

The user: "its ability to grab objects off the floor and tables is a bit wonky". In the Mages Guild in Anvil, `rt_shara_07` reached for 12 things on the
tables and got 4. Each try took about 4.5 seconds of searching with the view.

**Cause.** The game looks for the thing under the crosshair along a line from the eyes. All aim assumed eyes at 110 units for everybody. The camera sits at
114.6 times the height of the race: 121.5 for Shara, a female Orc, and 103 for a male Wood Elf. An arm's length away the error is 6 degrees, more than a
strawberry is wide. Of 1,512 recorded hits, 44 lay on the line she thought she looked along, and 372 on the real one.

**Fix.** The eye height comes from the race and sex in the save and the race's height in the game data (`bodies.eyes`). And in passing she now gives up on a
thing after the first few looks, when something lies in front of it.

Checked with scripted runs without a model, from the same save, at the same tables:

| | Tried | Taken | Time for one, median |
|---|---|---|---|
| Before, `rt_shara_07`, in passing | 12 | 4 | 4.5 s |
| After, `grab_lab_4`, in passing | 28 | 26 | 0.6 s |
| After, `grab_lab_3`, each asked for by name | 15 | 15 | 0.5 s |

The time is for the aim alone. With the steps and the grab it is about 1.5 seconds for each thing.

Known limit: once in 45 times she took the plate under a strawberry. The strawberry was under the crosshair when she reached.

Tests: `tests/test_play_bodies.py`, `tests/test_play_trip.py`.

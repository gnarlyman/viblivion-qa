# AI-568: On a plane of Oblivion she walked straight at doors on another terrace

**AI Play** · fixed in code and tests, routes checked against the game data

The land of a plane of Oblivion falls apart into terraces, about a thousand units apart in height. Only caves and towers join them. `rt_shara_09` walked at a cave door on
the terrace above and got stuck below it.

Many of those doors are also drawn by lot: the game picks the cave behind them when she goes in. Each of these caves leads back to the land she came from.

What changed:

- **The route finder treats terraces like the floors of a building** and goes through caves and towers from one to the next.
- **Behind a door drawn by lot** it stops and looks again from there.
- She never goes back through the door she has just come out of.

In the plane at Chorrol the routes from the gate to the tower and to the Sigil Stone are now right. A few towers have unjoined paths in the game data. There she goes on
as before.

Tests: `tests/test_play_planes.py`.

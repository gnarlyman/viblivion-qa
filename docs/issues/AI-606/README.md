# AI-606: She stopped to save at every door

**AI Play** · fixed · seen in `rt_shara_16`

Shara saved 55 times in 19 minutes, 36 of them for a door: five in one guild house she only walked through. She stands still for a second each time, 80 seconds in all. One save, in the painter's studio, was refused by the game, and she waited 18 seconds for it.

**Fix**, for the game that runs on while she thinks:

- A door is no reason to save when the last save is less than a minute old. The save is put off, not dropped. A deal, a quest or a potion still saves at once.
- When no file appears within 4 seconds, the game has refused, and she goes on.

Tests: `tests/test_play_checkpoints.py` (the last two).

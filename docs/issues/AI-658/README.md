# AI-658: Four minutes of practice on one Dremora

**AI Play / Combat** · fixed in code and tests, not yet seen in the game · found on 2026-12-26 in `rt_life_23`

Mazgra practiced Blunt with a rusty mace, 1.2 damage a blow, on a Dremora of 120 health, thirty steps from the Sigil Stone. That went on for four minutes.

**Fix:** a practice fight turns into a real one after 45 seconds. There is no practice while companions are with her.

Tests: `tests/test_play_chores.py`.

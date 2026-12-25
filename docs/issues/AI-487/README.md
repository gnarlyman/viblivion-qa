# AI-487: A door that her picks would open

**Status: FIXED on 2026-12-24 in code and tests. Live evidence is still to come.**

## Seen

Shara stood at the door to the last cursed Blade of Sancre Tor with Security 27 and 88 lockpicks. The lock was Hard, the rule asked for
Security 50, and the harness refused the try.

## Fix

The game's own formula (`LockPickMenu::AutoAttempt`) gives one try in 25 there. With 88 picks she gets through almost for sure. A door may
take all her picks if the chance to get through is half or better. A chest may take ten on average, and leaves her the last one. `Auto
Attempt` goes on by itself until the lock opens or is no longer worth it, as one decision. The crosshair tells the odds beforehand.

`locks.py`, `loot.py`, `session.py`, `preparation.py`. Tests: `tests/test_play_locks.py`.

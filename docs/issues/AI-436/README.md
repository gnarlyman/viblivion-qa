# AI-436: The jailor got up to open the door, and she left after six seconds

**Status: FIXED on 2026-12-24 in code and tests. Live evidence is still to come.**

## Seen

`shara_after_048`, decisions 40 to 43, Jorundr. The jailor of Bruma said yes to "Visit a prisoner" and set off for the cell door
(`000517D2`). She stood there, found it locked, and gave up. The second visit worked, because she followed him (decisions 91 to 96).

`ask` was no help either: with nothing new to ask it did not even mention "Visit a prisoner".

## Fix

- A walk that ends at a locked door looks for somebody within 1,500 units who is on the way to it. While that person gets nearer she waits,
  and walks on when the door opens.
- When `ask` finds nothing new, it names what this person was asked before (`told_before`), with a word on how to ask for it again.

`trip.let_in`, `talk.ask`. Tests: `tests/test_play_trip.py`, `tests/test_play_talk.py`.

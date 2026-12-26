# AI-627: What a character learned about its enemies was lost, and some of it was not its own

**AI Play** · fixed, not yet seen in the game · asked for by the user on 2026-12-25

In a fight the code measures, for each kind of creature: which blows are worth it, how far it reaches, whether a sidestep saves from its spells, and whether it comes round a corner (AI-625). Two things were wrong with that:
- It was lost at the end of each session.
- Everybody started from a table for 12 kinds, made by hand from old fights.

**Decided by the user:** first, that each character learns on its own and starts with nothing. Later the same day, that knowledge of enemies is general (AI-639). Since then everybody reads what everybody has learned, and the measured strikes are the common start again.

**Now (`play/kinds.py`):**
- Each fight adds a line to the character's own file, `_characters/<first session>/creatures.jsonl` in the sessions folder.
- A session belongs to the character whose save it starts from. This holds for both drivers and every way of starting. After a death the character still knows what it learned.
- Old numbers give way to new ones: at most 8 strikes of a class, 6 waits and 60 fights count.

**Also found:** sessions started from the web page, or with `vibqa play start`, fought without the measured settings in `knowledge/duel/settings.json`. Every start uses them now (`play/fight_settings.py`).

Tests: `tests/test_play_kinds.py`.

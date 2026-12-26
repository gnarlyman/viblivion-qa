# AI-579: She practiced a spell for seven minutes and gained two points

**AI Play** · fixed in code and tests, not yet seen in the game · seen in `rt_shara_11`

A point of Restoration takes 17 casts at first and over 200 later on. She cast 513 times in a row.
A practice now ends after 90 casts without a point (`too_slow`), and that skill is not offered for practice again in the session. It still grows when she uses the spell in earnest.

Tests: `tests/test_play_chores.py`.

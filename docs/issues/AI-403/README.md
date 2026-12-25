# AI-403: Books are read

**Status: BUILT on 2026-12-24, seen live in test sessions.** Not yet seen in a career.

## Seen

The user noticed that books are left on bodies and shelves, though they can raise a skill or start a quest.

From the master file: the game has 887 books. 110 raise a skill when opened for the first time. 36 have a script that moves a
quest, adds a topic or marks the map.

## Built

- **`loot`** opens such a book where it lies, or takes it from a body and reads it (`books.py`, `loot.py`). Opening a book that
  belongs to someone is no crime, taking it is. So an owned one is read and left.
- **Once only:** what was read is kept with the save.
- **Not at the wrong time:** a book for a major skill waits while the level must not end yet.
- **With care:** when taking a book sets something off, she takes it only with nobody near.
- **`loot` with the reference** of a book or another loose thing goes there and takes it.

## Measured

`book_test_005` and `006`: "Your Armorer skill increased.", with the book taken in 8 steps. Opening the same book again brought
nothing.

Three things came up on the way: a book on a shelf was refused as another floor, the Tab key does not close a book, and a book
was read twice in a session without a storage record. All are fixed.

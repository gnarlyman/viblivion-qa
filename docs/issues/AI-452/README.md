# AI-452: The proof was read and left where it lay

**Status: FIXED on 2026-12-24 in code and tests. Live evidence is still to come.**

## Seen

`shara_after_054`, decisions 12 to 78, A Brotherhood Betrayed. She opened Gelebourne's Journal in Raynil's room. The page said "Taking is
unavailable. Choose Exit to leave the book here." She left it, went to Carius, and the only answer there was "I have no proof with me." She
went back, read the journal once more, left it again, and then won Carius over with two rounds of persuasion, which changed nothing. She was
at it from decision 20 until the run was stopped at 78.

## Cause

- Whether an open book may be taken is known from the crosshair at the moment it is opened. A notice about the quest came up before the
  pages did, and with that the permission was forgotten. Nobody owns this journal.
- The second time no notice came up, and taking was allowed. But nothing told her that a quest is after this book.

## Fix

- The permission outlives a notice.
- An open book that the game marks as a quest item, that nobody owns, and whose taking sets nothing off is taken along without a question.
- A search takes such a book too, read or not.

`belongings.book_permission`, `belongings.quest_book`, `books.for_quest`, `onward._take_along`, `loot._loose`. Tests:
`tests/test_play_books.py`.

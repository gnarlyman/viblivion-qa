# AI-400: Books closed as they opened

**Status: FIXED on 2026-12-24, seen live.** Game-issue candidate: see below.

## Seen

`shara_after` could not take the Mysterium Xarxes. Each press of the Activate key opened the book and closed it again. The same
happened in 73 of 84 recorded presses on a book since build 135.

The default Activate key is Space, and in the book menu Space closes the book. With the crosshair at rest on a book the menu
opened and got the same press. While the name under the crosshair was still fading in, the book stayed open.

## Fix

The crosshair is flicked aside and back before the press (`protocol.open_book`). The book stayed open 12 times out of 12, on two
books.

## Not known yet

Whether Retail closes the book too. No parity run was made, so this is not filed as a game issue.

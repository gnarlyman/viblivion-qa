# AI-513: the same locked door fifteen times, and the key left on the body

**AI Play / Looting, Doors** · fixed in `src/vibqa/play/loot.py`, `src/vibqa/play/told.py`

## What happened

The door to The Hunter's Abyss opens with two keys, and two hunters carry one each. `onward_try_053` killed both and searched
them. The keys stayed on the bodies, and so did 93 gold. At the door it read "You must have the Hunter's Run keys to open this
door." and used the door again, fifteen times between decisions 34 and 69. When it searched the body again the answer was "You
took what was useful". In the end it opened the body by hand and used "Take All" there, because one tab showed only little. That
took everything on the other tabs too, 92 over what it can carry. It spent about 17 decisions on putting things down, among them
its only silver sword.

## Cause

- **The search:** a row that lies half outside the list is clicked on the tab of its kind. After the potion the list showed the
  Alchemy tab only. The search never went back to the whole list.
- **The door:** what it said stood among the notices she had just read. Nothing kept her from trying again.

## Fix

- The search goes back to "All items" when a tab has nothing more for her.
- "Take All" says that it takes everything the body holds, on the other tabs too, whenever a tab is open.
- What a door, a lever or a shrine asks for is read from its script: 36 of them in the game. The notice now goes on with "You do
  not have the Second Hunter's Run Key. Kurdan's Nord Hunter had it and lies dead near here: loot 0001FEED."
- While she lacks it, using the door again says the same without a try. A door that does not name an item may be tried twice, and
  again after a talk, a fight, a wait or another lever.

Tests: `tests/test_play_loot.py`, `tests/test_play_told.py`, `tests/test_play_vision.py`.

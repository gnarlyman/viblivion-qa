**Question:** which lines of the paths can be walked? **Owner:** `play/nav/rooms.py`.

Lindai, entrance: Elara `batch1_good_235` steps 599 and 608, and two other careers before (6 stuck walks). The path grid led from the entrance straight west for 558 units, through the wall, to the door of the Inner Tombs. The character ran into the wall for 390 to 1,279 frames at each visit.

- That line is not from the game. `navgrid._join_gaps` supposes a passage where one way ends and points at another.
- Of the 44 supposed lines in all rooms, 16 run through a wall by the floor map (also Aichan Prison, Fort Farragut, Fort Redman, Underpall Keep, Xaselm).
- Some lines of the game's own data do too: 44 of 11,646 in a sample of 43 rooms.

Fix: a supposed line with a wall on it is no way until something moves there. A line of the game gets its full price where the paths or the floor also lead round.

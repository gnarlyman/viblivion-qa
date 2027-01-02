# After a wait the search result still has people where they were before it

**Class:** AI play (harness), finding people. 2027-01-01, 17:18 MST.

## Seen
`batch1_knight_232` (Urzara, Hale) looked for Pyke at 17:47. Pyke was in Zoe Malene's locked house until ten in the morning. Urzara waited until ten. Pyke stood outside by then, a few steps away. The door still said "Pyke is behind it ... They keep to that place until 16:00 ... use wait_hour with until 16", so Urzara waited until 16:00, when Pyke goes back in, then until ten, until 16:00 and until ten again. The session ended as "stalled".

## Why
`vision.refresh_survey` renews a search result when she moves or when a way is barred. The hour was not part of it. The row still led to the house, and the hint at the door is made from that row.

## Fix
The hour of the game is part of the key. After a wait the same search says where the person is now.

## Checked
In the game data Pyke's day is: 10-16 at (-19679,60292) in the open, otherwise in the house.

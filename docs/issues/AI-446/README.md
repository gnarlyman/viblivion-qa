# AI-446: A thing behind the furniture was looked at from behind the wall

**Status: FIXED on 2026-12-24, seen live.**

## Seen

`shara_after_050`, decisions 12 to 57, in Raynil's room at Olav's Tap and Tack ("A Brotherhood Betrayed"). Gelebourne's Journal
(`00038448`) lies on the floor behind the drawers and sticks out at their south end. `go_to` aimed at it across the top of the drawers,
then walked out of the room and through the next door, and aimed at it again from the room beside it, at the wall. It did so twice.
Between and after that she looked for the journal by hand, with some 30 looks and steps, and then gave up and left for Anvil.

She also aimed nineteen times at a quest's notice (decision 9). It had come up while she was looking at a door, and a look does nothing
under a notice.

`shara_after_051`, decision 53, with the first fix: she stayed in the room and went towards the south end of the drawers. She stopped 74
units before the place chosen, where the drawers still covered most of the journal, and looked for it in vain again. A red edge of it shows
in the frame of that look.

## Cause

- When a thing cannot be seen from where she stands, `go_to` looks at it once more from its other side. It took the place nearest to the
  thing. That is 129 units from the journal and behind the wall of the next room, more than 400 units to walk. The place at the south end of
  the drawers is 156 units from the journal and in her own room.
- The aiming did not look at whether a box had come up.
- A corner of a walk counts as reached from up to 120 units away. For a look from another side that is too far.
- A long look turns some 5 degrees a frame, and passes an edge that is 4 degrees wide.

## Fix

- The shortest walk decides between the places on another side. A place behind a wall is a long walk away.
- A box that comes up ends the aiming, and the walk says `menu_opened`.
- She walks up to the place chosen, to within 45 units. Only when something stands on that very spot does she look from beside it.
- From there she looks for a small thing over its whole width, in three rows, 2 degrees at a time.

In the recordings of the three careers five other walks went round a thing indoors. Three of them would choose the same place again. The
other two are the same chest, which was reached once and missed once from the place chosen then.

Live: `shara_after_054`, decisions 11 and 39. She went to the journal in one walk of four seconds each time.

`skills._other_side`, `skills._aim`, `skills._comb`, `skills._go_to`. Tests: `tests/test_play_chair.py`, `tests/test_play_passage.py`,
`tests/test_play_walk_world.py` (Raynil's room).

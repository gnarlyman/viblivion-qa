# AI-446: A thing behind the furniture was looked at from behind the wall

**Status: FIXED on 2026-12-24 in code and tests. Live evidence is still to come.**

## Seen

`shara_after_050`, decisions 12 to 57, in Raynil's room at Olav's Tap and Tack ("A Brotherhood Betrayed"). Gelebourne's Journal
(`00038448`) lies on the floor behind the drawers and sticks out at their south end. `go_to` aimed at it across the top of the drawers,
then walked out of the room and through the next door, and aimed at it again from the room beside it, at the wall. It did so twice.
Between and after that she looked for the journal by hand, with some 30 looks and steps, and then gave up and left for Anvil.

She also aimed nineteen times at a quest's notice (decision 9). It had come up while she was looking at a door, and a look does nothing
under a notice.

## Cause

- When a thing cannot be seen from where she stands, `go_to` looks at it once more from its other side. It took the place nearest to the
  thing. That is 129 units from the journal and behind the wall of the next room, more than 400 units to walk. The place at the south end of
  the drawers is 156 units from the journal and in her own room.
- The aiming did not look at whether a box had come up.

## Fix

- The shortest walk decides between the places on another side. A place behind a wall is a long walk away.
- A box that comes up ends the aiming, and the walk says `menu_opened`.

In the recordings of the three careers five other walks went round a thing indoors. Three of them would choose the same place again. The other
two are the same chest, which was reached once and missed once from the place chosen then.

`skills._other_side`, `skills._aim`. Tests: `tests/test_play_chair.py`, `tests/test_play_passage.py`.

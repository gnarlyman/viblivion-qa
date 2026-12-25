# AI-493: Drowned with a water breathing potion in the pack

**AI Play / Water** · fixed in `src/vibqa/play/breath.py`, `skills.py`, `trip.py`, `danger.py`

## Seen

- `onward_try_046` ran out of breath in the well at Cheydinhal. It knew Buoyancy, the spell its guild gives for that very well.
- `onward_try_054` drowned in the Test of Courage (`000704CF`), a flooded shaft 4,700 deep. A chest at its top holds a potion of
  water breathing. It took the potion and dived (decisions 34 to 46):
  - At 9.8 seconds of air the walk ended with `low_breath`, 870 from the hatch at the bottom and 3,800 below the surface.
  - It opened the pack and closed it again without drinking.
  - `surface` gave up after 483 frames, 480 higher, with 1.1 seconds of air left.
  - After that, drowning took health, and each `go_to` ended for the loss of health after one to five steps.

## Fix

- Before a walk or a fight ends for want of air, she drinks a potion that lets her breathe under water, or casts such a spell.
  `surface` does the same first.
- A walk goes on when the air left is enough to get there.
- Losing health to drowning no longer ends a walk. Standing still costs more.
- `surface` may take 40 seconds instead of 8. A ceiling still ends it earlier.

## Checked in the game

`breath_lab_1`, one replay from the save at the top of the shaft (`onward_try_054_t00912`): at 9.7 seconds of air she drank the potion
by herself, and she reached the bottom with full health. The spell is only covered by unit tests.

She did not get through the hatch there: [AI-522](../AI-522/README.md).

Tests: `tests/test_play_breath.py`.

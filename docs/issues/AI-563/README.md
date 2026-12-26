# AI-563: She fell to her death in front of the Sigil Stone

**AI Play** · fixed, seen working in `rt_shara_09`, checked against the game data for all 12 towers with a path

`rt_shara_08` had reached the chamber with Captain Burd, unhurt. On the last walk she turned at the landing, went straight for the stone, and fell 700 units into the
pit. The run ended there.

The route has to end on a floor near the height of its goal, 110 units below it at most. The walkway beside this stone is 113 below, so the route ended at the
landing, 900 units away. In 9 of the 12 towers the route to the stone was wrong for the same reason. Kvatch is one of the three that were right.

- When no floor within 110 is near the goal, one within 130 counts. All 12 routes now end on the walkway.
- A straight walk indoors of more than 600 units over a floor far below is refused, with the advice to look for another way.

`rt_shara_09` started from the save in this chamber, walked to the stone along the walkway, took it and closed the gate at 277 of 277 health.

Tests: `tests/test_play_navgrid_interior.py`.

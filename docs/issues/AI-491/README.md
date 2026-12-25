# AI-491: Floors of pressure plates

**Status: FIXED on 2026-12-24, seen live.**

## Seen

The Test of Patience is three floors of plates. Each wrong one fires darts for 90 health. A picture in the scroll at the door shows the safe
ones, and the model cannot see it. `life_01` died there twice.

## Fix

The world index now has every plate of the game, and whether a trap is linked to it. On a floor of six plates or more she walks from safe
plate to safe plate and turns only in the middle of one. A portal that lies under the floor and has no path is told as sealed
(`out_of_reach`). `life_01_042` had aimed at it five times. Trapped plates in ordinary dungeons (8 cells have some) are not avoided yet.

Live: `life_01_046` crossed all three floors at the first try with full health (decision 12) and took the Element of Patience (13).

`plates.py`, `skills.py`, `world.py`, `hazards.py`. Tests: `tests/test_play_plates.py`.

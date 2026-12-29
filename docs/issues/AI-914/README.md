# {ID}: Wrong ground under her in the Fringe and in every walled city

**Class:** AI Play Issue (harness). Not a game bug.

**Seen by the user:** "it has lots of trouble navigating in the Fringe, keeps moving back and forth, I think its vertical awareness needs work" (Veyra, `batch1_neutral_120`).

## Cause
1. **The wrong land.** The Fringe, the walled cities and Kvatch are worlds within a world. The master file has heights for each, but the game never uses them: `TESWorldSpace::FindLandDataInFile` always asks the parent world. Our map (`play/ground.py`) used the place's own copy, or had none.
   - Over a quarter of all recorded sessions, where both differ, about 12,000 steps were on the parent's land and about 40 on the place's own.
   - In the Fringe a third of the steps were over no land at all.
2. **Judged in mid-jump.** She jumps as she runs (up to 180 units). "Her path is far below: she has lost it" was judged from her height in the air. 28 of 44 looks at the ground that began in the air were for a path she was on. Each one stopped her, and some sent her on a detour (turns 1355 to 1463: about 88 steps).
3. She was given 24 frames to land. From a slope that is too short, so the look began in the air again.

## Fix
- `ground.py`: the land of the outermost world, as in the game. The ways between separate paths (`crossings`) are worked out again from it.
- `footing.py`: `off` judges from the ground below her during a jump; `past` waits until she is down, and goes on walking when she is on her path after all.

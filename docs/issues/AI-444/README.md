# AI-444: Pinned in a corner behind an open door

**Status: FIXED on 2026-12-24, seen live.**

## Seen

`shara_after_049`, decisions 31 to 57, Raynil Dralas's room at Olav's Tap and Tack (door `000381BA`). She unlocked it and walked on while it
was still swinging. The leaf swept her into the corner between itself and the wall. For 26 decisions she tried travel, the way back to the
path, steps to every side, and then gave the room up. The door was under her crosshair the whole time.

## Cause

Known open doors are never used on a walk, because that would shut them in her face. Here shutting it was the way out.

## Fix

When a walk is stopped and the leaf of an open door stands between her and the next point, she shuts it, once per walk and with no enemy
near. After that the walk opens it again from the right side. Hinge and leaf come from the game: the door's reference point and the middle
of what is drawn.

Live: `shara_after_050`, decision 2. She shut the door from the corner and arrived in front of it.

`skills.open_leaf_between`, `skills._GateWalk._shut`. Tests: `tests/test_play_chores.py`, `tests/test_play_passage.py`.

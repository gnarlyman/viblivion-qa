# AI-586: She walked at the wall of an Oblivion keep for twelve minutes

**AI Play** · fixed, seen in the game (`rt_shara_13`: first ride on a lift, first bridge crossed) · seen in `rt_shara_12`

A keep is entered over bridges from the towers around it. The path data has no bridges and no lifts, so the doors 2,500 units above her were offered as 37 and 59 m away.

- **Bridges:** two tower doors at the same height with nothing below them are joined by a straight path (`floorroute.bridge`).
- **Lifts:** a plate with two trigger zones above each other is a lift. She steps on it, waits until it stands still and goes on. When it is on the other level she calls it (`play/lifts.py`).
- **Path gaps:** a gap up to 500 units on one level is walked, and a place with a single path counts as one even where that path ends short of its doors.
- **Namesakes:** a match behind an Oblivion gate is dropped when one of the same name is on this side.

Tests: `tests/test_play_lifts.py`, `tests/test_play_navgrid_interior.py`, `tests/test_play_planes.py`, `tests/test_play_world.py`.

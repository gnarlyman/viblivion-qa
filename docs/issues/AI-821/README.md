**Type:** AI Play Issue (`AI-*`), harness code. Not a game issue.

## Seen

The quest Corruption and Conscience needs the Suspicious Letter (`0003C37F`) in the Cheydinhal Castle Guard Barracks. All three careers have gone for it, and none has ever got it. The latest: `batch1_neutral_048` turns 8 to 13 and 61 to 64, and `batch1_knight_046` turns 0 to 4 (build 397).

She walks up to the wall of the guard room, 70 units from the letter, and gets `arrived_no_target`. The crosshair shows the wall (`00031C3A`). After two or three tries the letter is `target_given_up` for the rest of the session.

## Cause

The letter lies on the drawers in Ulrich's quarters, behind that wall. The path data of the barracks (`00031B58`) has two parts: 41 points, and 5 points for his room. The only way in is door `00000F95`, which leads to another spot of the same cell and opens with Ulrich Leland's Key.

`floorroute` knows this door. `go_to` asks it only when the target is far above or below, when no path is found, or when a walk ends `stuck`. A walk that ends at the wall ends with `arrived_no_target`, and that one did not ask.

`batch1_knight_037` turn 100 ended `stuck` by chance, was sent through the door and stood in the room. By then the plan was lost: the notice "Door opened with Ulrich Leland's Key." came first, the door took her through a second later, and she looked for the door instead of the letter.

## Reach

The rule below, run with the real maps over the recorded `go_to` results indoors in the `batch1_*` sessions: 14 of 38 `arrived_no_target` have a way through a door, all 14 in this room (letter 10, its two doors 4). Of 1,183 `arrived` none has one. The master file has 101 doors in 35 cells that lead into their own cell.

## Fix

`arrived_no_target` indoors asks for the doors too, at most twice for one thing. After a notice, she gives the unlocked door 1.5 seconds before she says that it did not open.

**Code:** `src/vibqa/play/skills.py` (`go_to`), `src/vibqa/play/onward.py` (`climbed`).

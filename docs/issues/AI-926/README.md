# A talk with a dead person ended in the pause menu, and nothing led out of it

**Class:** AI Play issue (harness). Not a game issue: the game reacts to the keys as it should.

## What happened
`batch1_good_124`, The Forbidden Grotto, turns 5099 to 5113 (2026-12-29 19:36 MST):
1. The plan said "ask Eldamil". Eldamil lay dead beside Elara.
2. `ask` walked there and pressed the use key. That opened the body (menu 1008).
3. `talk._guard` left what was not a talk with Escape. On a container Escape opens the pause menu (1013).
4. The safety rule of the live driver answered the pause menu with Tab, 11 times. The session counted as stalled and was taken up again from the last save.

## Causes
- `ask` never looked whether the person is alive.
- One key for all menus. In the recordings Tab closed 103 of 103 containers and 0 of 12 pause menus.

## Fix
- `ask` ends with `already_dead`, without a key press. For the plan this is impossible, not done, so it looks for another way.
- `DialogueOwner.way_out` knows the key for what came instead of a talk; `DialogueOwner.refusal` knows the button that leaves the pause menu ("Return").
- In the pause menu the driver has one move, "Return". Load, Options and Quit are no moves of a player.

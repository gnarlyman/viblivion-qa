# AI-496: Fighting with a staff

**Status: FIXED on 2026-12-24 in code and tests, seen in a replay.**

## Seen

The Test of Resolve takes all she has and offers an axe, a claymore, two sets of armor and a Staff of Lightning, against two Dreamworld
Minotaurs with 200 health each. `life_01_044` took the staff in hand (decision 8). Its list of weapons then said "nothing: you fight
bare-handed". It put the staff away for the axe and died.

## Fix

- `staffs.py` reads what each of the game's 69 damaging staffs does, and counts the shots, because only the inventory shows the charge.
- `ranged.py` is the fight itself. She keeps running to where, a moment from now, nobody can reach her, on mapped ground and out of corners,
  and shoots on the way with a lead for the flight of the bolt. Nobody innocent may stand in the line.
- `attack` uses a staff that is in her hand, and takes a carried one by itself in a hard fight. When it is empty or has no effect, she goes
  on with the blade.
- The list of weapons names what a staff does. A staff with a shot left is never stored.

## Replays

All from `life_01_044_t00109`, two minotaurs, 267 health:

| Run | Weapon | End | Damage dealt | Health lost |
| --- | --- | --- | --- | --- |
| staff_lab_4 | Staff of Lightning | both dead in 23 seconds | 400 with 10 of 16 shots | 0 |
| staff_lab_3 | Battle Axe of Soul Traps | died | about 180 | 267 and the potions |
| clay_lab_2 | Steel Claymore | died | 267 | 267 and 145 from potions |
| clay_lab_3 | Steel Claymore | died | 219 | 267 and 145 from potions |

One run with the staff is few, but it was not touched once. Bows and spells from a distance are not covered, and an empty staff is not
recharged yet.

`staffs.py`, `ranged.py`, `care.py`, `chores.py`, `market.py`. Tests: `tests/test_play_staffs.py`, `tests/test_play_ranged.py`.

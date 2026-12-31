**AI Play Issue.** `vanilla_new_evil` (level 12-13) died five times in the street battle after the Kvatch gate was closed (sessions 030, 031, 032, 035, 036). It was won in 037.

## What happened
- The other careers won this battle at level 5-9 on the first try, against Scamps and one or two Caitiffs. At level 13 there are four Clannfears (180 health each) and a Flame Atronach.
- In 035 and 036 there were about 25 visits through the city gate, and almost no blow was struck. A Clannfear with 36% health stood there for 20 minutes. Each visit cost 30 to 150 health.
- `duel` gave up as `outnumbered` three times after 42 frames with no swing (`ESCAPE_MARGIN`, `ESCAPE_MAX` 3 per cell). The other visits ended by choice: the texts say "OVER BUDGET ... split them through a door first", and the ways out rank first.
- 037 was won because one enemy was killed on each of four visits (decisions 112, 134, 138, 141), with healing outside between them. What is hurt stays hurt, and what is dead stays dead.

## Tried from `vanilla_new_evil_036_t04943` (build 407)
| Way | Runs | Result |
| --- | --- | --- |
| `ESCAPE` on | `lab_kv3` | one swing, left, nobody killed |
| `ESCAPE` off, fight to the end | `lab_kv5`, `6`, `7`, `8`, `9` | 2 won (198 and 55 health left), 3 died; the first duel killed one enemy in 4 of 5 |
| `ESCAPE` and `CORNERED` off, leave below 55% | `lab_kv10`, `11`, `12` | 3 died: `duel` only gave back at 25 to 33 health of 229, too late to walk to the door |

`lab_kv4` stalled through a fault of the test driver and does not count. Few runs: this shows a direction, not a rate.

## Causes
1. **Fight layer.** The question asked at a door is "can I beat all of them?". With a door behind her and healing outside it should be "can I finish this one and still get out?". For the fight layer plan, with AI-1082.
2. **Preparation asks for nothing new.** After three deaths in one place the part is set aside for `prepare_kvatch`. Its targets are fixed numbers from a level 8 character (Blade 46, 176 health + 18 for each time set aside). Session 034 began at 95 of 100, mended armor, brewed a few potions, was "ready" and went back. Nothing asks whether she could now win the fight that killed her, though `prospects` can price it (128 s, about 1,050 health). `career.py` must not change for now (H-528).

Nothing is built yet.

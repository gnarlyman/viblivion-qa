# AI-661: A gate that opens only from the other side is a wall

**AI Play / Navigation** · fixed in code and tests · found on 2026-12-26 in `rt_life_23`, `rt_life_24` and `rt_life_25`

Mazgra went to the same shut gate in Miscarcand again and again. The gate to Sel Vanua (`00014F7B`) is opened by a block (`00014F84`) that she cannot walk to from there. [AI-656](../AI-656/README.md) called such a gate shut only when another way round was known. Here none was known, so she kept trying. `rt_life_25` also went out of the front door and in again five times.

**The rule now:** a gate is a way from the side on which it can be opened, and a wall from the other. It holds for every gate, every character and every driver.

- Shut at first, with everything that opens it out of her reach: a wall. So is what lies behind it: doors, enemies, switches.
- It stops being a wall when she has seen it open.
- A switch behind another gate counts, if that gate can be opened first.
- A gate that a quest or a script opens by name is not called a wall, unless she found it shut. 32 of 469 are of this kind.
- A plate in the floor on her side is walked onto, like a switch is used.
- Going out by a door and in again by the same one is no way.
- With several shut gates on the way, she goes for the one that can be opened now and brings her nearer. In Sel Vanua the rule first named the gate behind the entrance, which opens from the far side only (`rt_life_27`).

**Ways down:** the only way to that block is a drop off a walkway, 356 units deep. The game's path data does not know it. `ledges.py` now looks at the solid shapes of every indoor place for a single safe drop (60 to 500 units) to another part, and for level steps that the path data leaves out. It takes 35 seconds, once per game file.

**Checked over the whole game:**

| | Doors that can be reached from outside |
|---|---|
| All gates taken for open | 3,059 |
| With the new rule | 3,021 |
| With the rule and the ways down | 3,080 |

- 162 places to step off or across were found in 107 places: 105 ledges, 57 level steps.
- Recorded play: all 108 times a character went through one of these gates, they had been on the opening side before.

**Seen in the game:** `rt_life_27` took the drop unhurt, pressed the block and went through the gate into Sel Vanua, two minutes after its start. `rt_life_28` found the block of the next gate there and used it. No session had come that far before.

**Still open:** 18 doors have no known way. They are in Silorn, Lipsand Tarn, Vahtacen, Nonungalo, Xedilian, Pinnacle Rock and Fort Farragut.

Tests: `tests/test_play_gates.py`, `tests/test_play_levers.py`.

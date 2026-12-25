# AI-517: Turned back by a strip she had crossed before

**AI Play / Walking** · fixed in `src/vibqa/play/hurting.py`, `src/vibqa/play/skills.py`

## Seen

Two dart traps guard a landing in The Hunter's Abyss (`0004EB4D`). They fire for as long as she stands in the trigger at
(-189, 2706, 741), about 30 health a second. A knee-high step runs through the same spot.

`onward_try_053` ran down over it for 23 health (decision 87). On its way back up (118, 119, 126, 127, 129, 130) the step held it
up for a moment in the darts. Every walk ended there because it was losing health, and the rule of [AI-501](../AI-501/README.md)
led it back down, about 40 health each time. Once it had already jumped up onto the step and was fetched back.

## Fix

- Ground that she has left on the far side counts as crossed. Such ground may cost a quarter of her health, four times over,
  before she turns back.
- While she passes ground that she knows and may still cross, a loss of health no longer ends the walk. Standing still in it only
  costs more.
- When she does turn back, the hint says that she has crossed it before, and for how much.

## Checked in the game

From the save before the way back (`onward_try_053_t01966`), with the same steps: search for the client and travel, four times.

| Session | Health lost at the strip | Result |
|---|---|---|
| `strip_lab_3` | 40 | over it at the third walk, at the door with the fourth |
| `strip_lab_4` | 45 | the same |
| `strip_lab_5` | 40 | the same |
| `strip_lab_6` | 44 | the same |

The save does not hold what she knows of the strip, so these runs show the rule for unknown ground: it lets her through now. The
part for ground crossed before is only tested in `tests/test_play_hurting.py`.

**Class:** AI play / harness issue. Not a game issue: the game exited cleanly with code 0.

## What happened

`batch1_knight_040` (build 393) ended with `stop_reason: error` after 13 decisions. Urzara was walking away from a lost fight toward Bruma, over open land near Dragonclaw Rock (cell `00004476`, about 42569, 171098), when the look ahead at the path raised:

```
skills._travel -> footing.ahead -> footing._surfaces -> solid.surfaces -> Surfaces.__init__
  -> solid._sampled: np.concatenate(columns)
ValueError: need at least one array to concatenate
```

The career went on by itself from its last save (`batch1_knight_041`).

## Cause

`src/vibqa/play/solid.py`, `_sampled`. It returns early when there are no faces at all. When there are faces, but none covers the middle of a column and none is steep, both branches are skipped, the three lists stay empty, and `np.concatenate([])` raises.

## Reproduction (offline, no game)

```python
import numpy as np
from vibqa.play import solid

sliver = np.array([[[0.1, 0.1, 0], [0.5, 0.1, 0], [0.1, 0.5, 0]]], np.float32)
solid.Surfaces(sliver, 0.0, 0.0, 64.0)   # ValueError
```

| Faces | Result |
| --- | --- |
| none | fine |
| one flat face over some column middles | fine |
| one flat sliver between column middles | **ValueError** |
| one flat face outside of the square | **ValueError** |
| the sliver and a big face | fine |

The faces of the live case were not recorded, so which of the two failing shapes it was is not known.

## Reach

Any walk over ground where the only solid thing near is such a face. Rare: one `errors.jsonl` among all session folders has it.

## Possible fix (not tried)

Start the three lists with the empty arrays of the early return, as `around` does with `out`. Add the two failing rows as tests in `tests/test_play_solid.py`.

## Evidence

`E:\ViblivionQA\ai_sessions\batch1_knight_040\errors.jsonl` (full traceback), `result.json`.

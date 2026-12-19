# AI-316: Haiku was left looking at the floor after go_to missed a door, with imps attacking

- **Domain:** AI Play Issue (`AI-*`), walker aim (`src/vibqa/play/skills.py`).
- **Session:** Haiku v17cs `20261219_150623_f3eb`, Fort Coldcorn, build 323.

## What happened

- Escaping four imps, Haiku sent `go_to` to the Old Wooden Door `000A9A28` (t156, t158, t160), 48 units away. Each ended `arrived_no_target` with the view pitched 80 degrees down; it then spent t159-t165 on `look` turns to level the view and face the door while the imps hit it (HP 135 to 100).
- `aim_pitch_deg` aimed 15 units above the door's reference point, which sits at its base: from 48 units that is about 64 degrees down. When the crosshair missed, the fallback sweep ended at its last pitch, 80 degrees down, and control returned there.

## Fix (harness)

- Doors are aimed at about their middle (`DOOR_AIM_RISE` 64 units above the base).
- An aim that misses with the view steeper than 30 degrees is levelled before the turn returns.

## Verification

- `tests/test_play_care.py::test_a_door_is_aimed_at_its_middle_not_its_base`. Live check pending.

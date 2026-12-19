# AI-259: swing doors have no open/shut state, and stale give-ups survive an opened door

_Formerly H-455._

**Domain:** Harness / QA Runner & Scripts / AI play navigation
**Status:** Fixed in the harness (uncommitted). Live check pending.

## What happened

DeepSeek v15w (`20261218_110954_bb60`, Canvas the Castle) tried to reach Chanel in Castle Chorrol Private
Quarters (cell `00028993`). Her room is behind `00035666` "Chanel's Quarters", a swing door with no
teleport (`passage: "local gate"`) at the top of the stairs.

| Turn | Action | Effect |
|---|---|---|
| 1689 | `go_to 00035666` | arrived below the door (`dist` 73, `dz` 76) |
| 1690 | `activate` | door opens. The result is only `completed`, with no state. |
| 1691 | `go_to 0002BA87` (Chanel) | `target_given_up`, `failed_approaches: 4`: "Unreachable this session". She was in view, 260 away. |
| 1693 | `activate` | door shuts |
| 1698 | `activate` | door opens (frame `t1702.png` shows it open, with Chanel inside) |
| 1702 | `activate` | door shuts |
| 1704 | `plan` | drops the quest: "repeating the stalled Chanel door" |

The frames are in `E:\ViblivionQA\ai_sessions\20261218_110954_bb60\frames\t1690.png` to `t1704.png`.
Chanel's failed approaches were counted at or before turn 1409, partly from parent sessions
(`Progress.remember_visit`), while the door was shut.

## Root cause

1. The shim reports no open or shut state for doors (`skills.py`: "the shim cannot see open or shut").
   Each `activate` toggles the door, so the model could not tell its 4 activations were undoing each
   other.
2. `go_to`'s `TARGET_GIVE_UP` (4) refuses a ref for the rest of the session. Opening a door changes the
   routes, but the count was never reset.

## Fix

- `esm_names`: the index (version 8) records `open_by_default`, the door references carrying the REFR
  `ONAM` marker. Oblivion.esm has 105, all swing doors. `00035666` is not one of them.
- `skills.gate_state`: the state as placed, flipped by each delivered activation
  (`skills.note_gate_toggle`, counted in `Session.execute`). An activation is not counted when the
  door is locked, a menu opens, the cell changes or the key was not delivered.
- `nearby`/`target` rows for local gates get a `swing` note when the player touched the door or the
  master file placed it open, for example "open: you opened it. Walk through it; activating it again
  swings it shut."
- The walker's gate opener does not activate a door the player left open.
- Opening a door clears the `failed_approaches` counts for targets within 1,500 units.
- `driver_clean.txt` explains toggling, and that opening a door resets the give-up count.

Limitation: NPCs also open and shut doors, so this is the state the player left the door in, not a live
reading. A live state would need the game-side observer, which is out of scope here.

Tests: `tests/test_play_door_swing.py`.

## Live check 1 (v15x `20261218_113045_76ed`): the note never appeared

DeepSeek opened Chanel's door at turn 150, and the toggle was counted. A replay of the recorded turn
through `skills.note_gate_toggle` gives `{'00035666': 1}`. But no `swing` note reached the model: it was
added in `Session._model_obs` before `vision.orient`, which is where `passage: "local gate"` is set, so
the check never matched. The note now comes from `vision.orient` (`skills.swing_note`), and
`test_the_model_sees_the_swing_note_on_local_gates_only` covers that path.

Chanel was 2,703 units from the player this time, elsewhere on her schedule, so the give-up was rightly
kept (the 1,500-unit limit). Her four old failures still stand. They were counted wherever she was at
the time.

## Live check 2 (v15y `20261218_113909_9778`, record 326): people move

`survey` found a mapped 2,037-unit route to Chanel. `travel` was still refused with
`target_given_up` on those four failures. They were replayed from parent sessions and carry no position.
`skills.given_up` now counts failures against an `NPC_`/`CREA` only when they were recorded within 400
units of where the actor stands now. **Verified live** in v15z (`20261218_115137_dfc6`). At turn 917
`go_to` Chanel arrived, with no refusal. The walker opened her door on the way, and from turn 918 the
model saw `swing: "open: you opened it…"` without toggling the door again. It talked to Chanel and
opened persuasion (t922-934). `Session.stuck_where` keeps the positions for this session. The
`failed_approaches` annotation and the `repeated_stuck` hint use the same count. Objects keep the old rule.
(`test_failures_against_a_person_count_only_where_they_failed`)

## Live check 3 (v17f `20261218_124546_8826`): the counted state was wrong

Haiku's run stalled at Chanel's door. The harness said `open: you opened it`, and the frames show Haiku against a shut door: forward walks moved 0.05-0.2 units. An earlier session had left the door open, and the save keeps doors as left, so Haiku's one activation (turn 12) shut it. Replaying every activation on the save chain did not fix this: it gives 11 (open) where the frame shows shut. People open and shut doors too.

New model (`skills.gate_state`): a state is claimed only from proof. A forward walk of at least 15 frames that moves less than 3 units with a swing door within 90 units and 40 degrees ahead proves it shut (`gate_bumped`). Each activation after that flips it. Otherwise the note says only that activations flip the door, and that a stopped walk means shut. The master-file `ONAM` placement was dropped because a save overrides it. Opening a possibly-open door still clears nearby give-ups. Replayed on the v17f records, the detector marks the door shut at record 342, Haiku's first stopped walk. Tests: `tests/test_play_door_swing.py`.

## Follow-up: shut gate too close to aim at (v15an)

DeepSeek v15an (`20261218_153832_c04e`) t18-29 at Anvil's Wooden Gate `00143F12`. The bump proof
worked: at t25 the gate was marked "shut: walking into it did not move you. Activate it once,
then walk through." But the player stood 38 units from the gate with its centre 48 units above,
so nothing was under the crosshair. Five look actions followed and the session ended `stalled`.
`vision.orient` now adds "You are too close to aim at it: move back about one step, face it, then
activate." when a shut gate is under `skills.GATE_TARGET_MIN` (60) and not the current target
(`tests/test_play_door_swing.py::test_a_shut_gate_too_close_to_aim_at_says_to_step_back`).

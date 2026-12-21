# AI-332: activate stood still for 3 s with bandits attacking

- **Domain:** AI Play Issue (`AI-*`), action checks (`session.py` `_blind_activation`).
- **Session:** DeepSeek `20261219_185847_982d`, build 323, Fort Istirus. Died at t90 (`stop_reason: dead`).

## What happened

- Three bandits (bases `0x00069ADD`, `0x0004B939`, `0x000C8CA3`). DeepSeek went for the door `00059056` to get out.
- t77: activate with bandit `FF00262C` under the crosshair, in front of the door. Nothing opened; the turn ran 180 frames. HP 54 to 30.
- t85: after a look, activate with nothing under the crosshair. Again 180 frames standing still. HP 26 to 6.
- t86-t90: a forward move, evade, heal, go_to the door again; dead at t90.

## Fix (harness)

- `PlaySession._blind_activation`, checked first for activate in new games outside menus:
  - nothing under the crosshair: refused with 0 frames, "use go_to with the ref of what you want to use";
  - a live hostile under the crosshair: refused, "attack it, or block, heal, or evade past it".
  - A dead body, a door, or any other target is unaffected.
- Test: `tests/test_play_retreat_chase.py::test_activate_with_nothing_or_a_foe_under_the_crosshair_is_refused`.

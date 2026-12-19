# AI-278: Occupied beds stalled a session

**AI Play Issue / combat and recovery.** Harness fix in place; live check pending.

## Problem

DeepSeek v15bx (`20261218_233931_0d79`) activated two Fighters Guild beds nine times at night and stalled. A guild member slept in each bed (frame `t0016`); activating an occupied bed does nothing, and the observation never said the bed was taken.

## Change

`PlaySession._unusable_bed` refuses a bed after two activations that opened no menu. It names a sleeper within 110 units and suggests another bed, an inn room, or waiting for morning.

## Verification

`tests/test_play_retreat_chase.py::test_a_bed_that_never_opens_the_rest_menu_is_refused_and_a_sleeper_is_named`. The next run (`20261218_234505_2dcf`) found a free bed after waiting an hour and levelled to 6, so the refusal itself has not fired live yet.

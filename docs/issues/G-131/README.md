# G-131 — Long-running cell animations freeze

Game Issue — animation timing. The world animation clock can stop advancing once one frame is smaller than half a representable increment. Higher simulation rates reach that threshold earlier.

## Upstream verification

**Merged** [#139](https://github.com/new-coke/viblivion/pull/139) (`0e99f53`). Rebase the cell clock to prevent long-play door and activator freezes. Supersedes [#121](https://github.com/new-coke/viblivion/pull/121) and [#138](https://github.com/new-coke/viblivion/pull/138), both closed. The measurements below cover the earlier proposals.

**Earlier tests of closed [#121](https://github.com/new-coke/viblivion/pull/121) at `6145aa7`.** Clean builds 307 and 311 gave V#12681/12683 for the 600k case and V#12682/12680 for aged save/load, repeated on V#12719. [Five rates](../../reports/nitime121/double_rates.jpg) · [door and quickload](../../reports/nitime121/double_door.jpg) · [audit](../../reports/nitime121/README.md). The separate Retail compatibility failure is [G-155](../G-155/README.md).

## Previous revision

[PR #121](https://github.com/new-coke/viblivion/pull/121) at `68bbcd4` covers the original freeze. The [QA report](../../reports/nitime121/README.md) compares clean builds 307 and 308, including the [five-rate captures](../../reports/nitime121/rates.jpg) and [door save/load sequence](../../reports/nitime121/doors.jpg). Base stayed closed while the candidate opened at all five rates. See the report for separate PR-only save/load failures. The PR was open at review time.

The [original freeze scenario](../../../scenarios/scripts/s_door_abomb_freeze.txt) gave V#12609 and V#12610. The [aged save scenario](../../../scenarios/scripts/s_nitime_door_aged.txt) gave V#12605/12606 and V#12639/12640.

## Earlier fork evidence

**Fork builds tested 2026-12-16:** [`gnarlyman/viblivion#17`](https://github.com/gnarlyman/viblivion/pull/17) (`3b8fd81`, on `main`) and [`#19`](https://github.com/gnarlyman/viblivion/pull/19) (#16 + #17, `c4d8085`). Doors freeze with the 600k repro on `main` 164 and #16 175 at 60 and 240 FPS, and pass on 179 and 180 (32/32 runs as predicted). The mid-swing save/load rebase passes, and there are no regressions vs #16 apart from small Retail-parity shifts in ambient animation phase. #115 alone only moves the 240 FPS freeze point from 36.4 h to 145.6 h. Retail freezes too.

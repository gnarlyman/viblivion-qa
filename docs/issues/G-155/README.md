# G-155 — Aged NiTime saves can stall on Retail

_Numbered G-138 locally until 2026-12-19; renumbered on merge because main already used G-138._
**Retired** with [#121](https://github.com/new-coke/viblivion/pull/121) (closed unmerged). Retail stalled at frame 639 on aged saves from the abandoned NiTime implementation. The result does not establish a failure or a pass for [#139](https://github.com/new-coke/viblivion/pull/139).

**Game Issue / animation and particle save compatibility.** Observed in [PR #121](https://github.com/new-coke/viblivion/pull/121) at `68bbcd4` and `6145aa7`. This is specific to the proposed change. Base `60e48ad` exported a loadable control.

On single-double build 311, aged V#12680 and V#12719 both timed out at frame 639. Base V#12682 and fresh V#12685 loaded. Two-second offsets worked in the aged fixture and 2.00001 s stalled. See the [boundary tests](../../reports/nitime121/compatibility.md) and [door captures](../../reports/nitime121/double_door.jpg). This failure requires a second engine to observe. There is no known Viblivion-only reproduction of the Retail hang.

Two independent [Bravil saves](../../../scenarios/scripts/s_nitime_door_aged.txt) on V#12606 and V#12640 stalled on Retail at frame 639. Substituting one saved Idle offset from the PR into the working V#12605 base checkpoint reproduced the stall. The [full investigation](../../reports/nitime121/compatibility.md) records affected references, private-copy controls, the proposed arithmetic explanation, [hashes and Retail results](../../reports/nitime121/cross_save.csv). The [original and proposed door behavior](../../reports/nitime121/doors.jpg) distinguishes the in-game fix from the compatibility failure.

A passing revision must allow Retail to load and re-save both aged checkpoints and preserve the door and loop states on return. The existing direction from Retail into the candidate passed on R#10012 to V#12677. No upstream changes were made.

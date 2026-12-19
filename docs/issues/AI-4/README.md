# AI-4 • `go_to` got stuck at shut gates

_Formerly H-193._

**Domain:** Harness / QA Runner (AI play skills). **Status:** fixed in `viblivion-qa` (uncommitted, 2026-12-14). Live check: X3_bot4. No game defect.

## What happened

`X3_bot3` (go_fish mock bot, build 135) collected all 12 scales by turn 130. On the walk back to Aelwin Merowald's house it then stopped about 90 units from a shut **Wooden Gate** (`00095BF2`) in Weye's garden wall, at roughly (705, 61826). `go_to {marker}` returned `stuck` five turns in a row, and its detours could not get round the wall.

![stuck at the gate](stuck-t3349.png)

## Fix

* `NameIndex.load_doors` (`esm_names`, index v4) lists every DOOR reference with an XTEL teleport, named or not. In `Oblivion.esm` there are 4397. The Weye gates `00095BF2` and `00095EC5` are not in it; `Door to Weye` `00031571`/`00031412` are.
* `skills.gate_to_open` / `skills.open_door`: when `go_to {marker}` is blocked, it first takes the nearest swing door or gate within 350 units before trying detours. It walks to the gate, puts the crosshair on it, activates it and replans. `go_to {ref}` does the same after its unstuck moves run out. Each gate gets at most 2 activations per walk: the shim cannot see whether a door is open, so a second activation undoes a wrong toggle.
* Load doors are never opened this way. Without the master-file index, every door counts as a load door.
* Opened gates are listed in the outcome (`"gates": [{"ref", "outcome"}]`). The prompt (`driver_v3.txt`) explains gates, and what to do if a walk is still `stuck` beside one.

## Verification

* `tests/test_play_v3.py::test_go_to_marker_opens_a_blocking_gate_never_a_load_door` and `::test_no_gate_opened_without_the_door_index`.
* Live: X3_bot4 (see AI-2).

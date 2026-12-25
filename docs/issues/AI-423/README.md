# AI-423: A walk to Baurus, 75 units away, ended at the locked gate behind him

**Status: FIXED on 2026-12-24 in code and tests. Live evidence is still to come.**

## Seen

`onward_try_035`, decision 24, The Path of Dawn, at the meeting in the sewers. She stood beside Baurus on this side of a locked gate. The
gate was under the crosshair, and `go_to` Baurus ended as `locked_door`. She turned round and spoke to him two decisions later.

## Cause

A walk ends at a locked door under the crosshair when the way leads through it. The way to a person starts and ends at nodes of the walking
graph, and the nearest nodes here lay on the other side of the gate.

## Fix

Whoever is nearer than the door, and on the same side of it, is not behind it.

`skills._through`. Test: `tests/test_play_walk_world.py`.

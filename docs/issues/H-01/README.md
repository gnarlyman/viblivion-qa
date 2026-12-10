# ~~H-01 (`P1`): `--shim` Console `prid` Target Drop~~

| Field | Value |
|---|---|
| **ID** | `H-01` |
| **Domain** | ~~Harness / QA~~ |
| **Category / Title** | `--shim` Real Console (`prid` / `pPickRef`) |
| **Status** | **RESOLVED IN `viblivion-qa`** *(PR #27 CLOSED)* |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Replaced unpaused `sHarnessConsole` in `--shim` mode with real paused `MenuConsole` typing via `vib_sdl2_shim.cpp` (`V#340`, `V#346`, `V#353`)

## Evidence & References

[viblivion_runner.py](../../../src/vibqa/runners/viblivion_runner.py), [vib_sdl2_shim.cpp](../../../tools/vib_shim/vib_sdl2_shim.cpp)

## Detailed Notes (Section D — Resolved Harness / QA / Retail Oracle Items (`H-01`..`H-20`, Strictly in `viblivion-qa`))

- ~~**H-01 (`P1`): `--shim` Console `prid` Target Drop**~~ — **RESOLVED IN `viblivion-qa`** ([viblivion_runner.py](../../../src/vibqa/runners/viblivion_runner.py), [vib_sdl2_shim.cpp](../../../tools/vib_shim/vib_sdl2_shim.cpp)): `--shim` now feeds console blocks (`0x29`/`text`/`0x1C`) directly into `Oblivion64.exe`'s native `MenuConsole` (filtering only redundant trailing `0x29` after auto-closing teleports via `_find_redundant_autoclose_tilde_indices`). Verified on `build_id = 11` without PR `#26`: `s_havok_alchemy_traps` (`V#340`: `prid 0009FDE6` activated, `saves=1`, `98.66%` state) and `s_wave4_traps_hinges_oblivion_shaders` (`V#346`: `prid 00154d01` activated, `saves=1`, `97.40%` state).

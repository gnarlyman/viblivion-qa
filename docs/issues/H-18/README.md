# ~~H-18 (`P2`): Timing (`vib_sdl2_shim.cpp` Chorrol `f02699` Pine `REFR 0x0000181B` Epoch Drift)~~

| Field | Value |
|---|---|
| **ID** | `H-18` |
| **Domain** | ~~Harness / QA~~ |
| **Category / Title** | Timing (`vib_sdl2_shim.cpp` Chorrol `f02699` Pine `REFR 0x0000181B` Epoch Drift) |
| **Status** | **RESOLVED IN `vib_sdl2_shim.cpp`** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

`VIBQA_FILETIME_FRAME_OFFSET` `+18`-frame boot-to-world shift crossed `120.0s` epoch, altering `TreeWhitePineFree` (`0x0000181B`, `XSED=None`) SpeedTree RNG; fixed via anchor-pinned `VIBQA_FILETIME_WORLD_FRAME` in `vib_sdl2_shim.cpp`

## Evidence & References

[vib_sdl2_shim.cpp:595-611,2034-2048](../../../tools/vib_shim/vib_sdl2_shim.cpp#L595-L611)

## Detailed Notes (Section D — Resolved Harness / QA / Retail Oracle Items (`H-01`..`H-20`, Strictly in `viblivion-qa`))

- ~~**H-18 (`P2`): Timing (`vib_sdl2_shim.cpp` Chorrol `f02699` Pine `REFR 0x0000181B` Epoch Drift)**~~ — **RESOLVED IN `vib_sdl2_shim.cpp`**: `VIBQA_FILETIME_FRAME_OFFSET` `+18`-frame boot-to-world shift crossed `120.0s` (`100s + 1200f / 60Hz`) `FILETIME` second boundary, changing `srand((UInt32)time(0))` RNG for `REFR 0x0000181B` (`TreeWhitePineFree`, `XSED=None`) SpeedTree branch sway; fixed via anchor-pinned `VIBQA_FILETIME_WORLD_FRAME` in [vib_sdl2_shim.cpp:15,595-611,2034-2048](../../../tools/vib_shim/vib_sdl2_shim.cpp#L595-L611).

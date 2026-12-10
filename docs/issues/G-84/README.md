# G-84: `SetLight3x`/`SetLight1x2x` Point-Light Black-Out Tests `fShadowLODDimmer > 1.0` Instead of Retail's `afScale < 1.0`

| Field | Value |
|---|---|
| **ID** | `G-84` |
| **Domain** | Game Issue (Decompilation mismatch) / Rendering / Shader |
| **Category / Title** | `SetLight3x`/`SetLight1x2x` Point-Light Black-Out Tests `fShadowLODDimmer > 1.0` Instead of Retail's `afScale < 1.0` |
| **Status** | **OPEN — found by static check (x87 stack walk); not built or tested** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

In Retail `0x007EDCD0` and `0x007ED6C0`, the value on the x87 stack at the point-light test is `afScale`: the `fShadowLODDimmer` product is consumed by `fmul m32`/`fstp`, then `fld1; fcompp; test ah,0x41; jne` blacks out the light when `afScale < 1.0`. So Retail is `if (bPointLight && afScale < 1.0) colour = BLACK`. viblivion (`BSShaderLightingProperty.cpp` :555 in the G-80-fixed worktree, :643) tests `fShadowLODDimmer > 1.0`, a value always in [0, 1] (`ShadowSceneLight.cpp:496-505`), so it never blacks out. `afScale` is `fForcedDarkness`, below 1 only on actors under `DarknessEffect`, so the visible effect is limited to those actors (Retail darker; inferred). Fix: test `afScale < 1.0f`. Not G-82's cause (the direction is opposite). Found during the G-80 wide validation (`scratchpad\g80w`). Needs a scenario with a `DarknessEffect` actor lit by a point light to confirm.

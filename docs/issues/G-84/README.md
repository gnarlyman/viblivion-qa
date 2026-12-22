# G-84: `SetLight3x`/`SetLight1x2x` Point-Light Black-Out Tests `fShadowLODDimmer > 1.0` Instead of Retail's `afScale < 1.0`

| Field | Value |
|---|---|
| **ID** | `G-84` |
| **Domain** | Game Issue (Decompilation mismatch) / Rendering / Shader |
| **Category / Title** | `SetLight3x`/`SetLight1x2x` Point-Light Black-Out Tests `fShadowLODDimmer > 1.0` Instead of Retail's `afScale < 1.0` |
| **Status** | **Merged** [#123](https://github.com/new-coke/viblivion/pull/123) (`baf50ca`). Darkened objects now lose point lighting when `afScale < 1`, matching Retail. |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

In Retail `0x007EDCD0` and `0x007ED6C0`, the value on the x87 stack at the point-light test is `afScale`: the `fShadowLODDimmer` product is consumed by `fmul m32`/`fstp`, then `fld1; fcompp; test ah,0x41; jne` blacks out the light when `afScale < 1.0`. So Retail is `if (bPointLight && afScale < 1.0) colour = BLACK`. viblivion (`BSShaderLightingProperty.cpp` :555 in the G-80-fixed worktree, :643) tests `fShadowLODDimmer > 1.0`, a value always in [0, 1] (`ShadowSceneLight.cpp:496-505`), so it never blacks out. `afScale` is `fForcedDarkness`, below 1 only on actors under `DarknessEffect`, so the visible effect is limited to those actors (Retail darker; inferred). Fix: test `afScale < 1.0f`. Not G-82's cause (the direction is opposite). Found during the G-80 wide validation (`scratchpad\g80w`). Needs a scenario with a `DarknessEffect` actor lit by a point light to confirm.

## Verification (2026-12-16)

- **Retail disassembly (capstone):** the claim is confirmed in both functions.
  - `SetLight1x2x` `0x007ED6C0`: the `fShadowLODDimmer` product is popped by `0x7eda22`–`0x7edae9`. Then `0x7edaef fcompp; test ah,0x41; jne 0x7edb3b` compares 1.0 with `afScale`, so the light goes black when `afScale < 1`.
  - `SetLight3x` `0x007EDCD0`: the same test is at `0x7ee126`.
- **What sets it:** `fForcedDarkness` changes only through `RecursiveSetForcedDarkness`, which is called only by `DarknessEffect`.
- **No vanilla repro:** no record in Oblivion.esm or the 10 DLC plugins uses `DARK` (named "DO NOT USE - Darkness").
- **Fix:** branch `fix/g84-point-light-darkness` `058436c` (build 212).
  - On `s_inn_roxey`, all 8 shots are pixel-identical to `main` 164 (V#10735/V#10739 vs V#10737/V#10741).
  - `s_pr16_night_torch_terrain` shows no change beyond the scenario's own noise.
  - A test-only patch forcing `fForcedDarkness=0.5` (builds 213/214, V#10749/V#10762 vs V#10755/V#10766) shows the fix blacking out the fire and candle light. On `main` the room is only dimmed.
- **Static audit of nearby comparisons:** no further mismatches in these functions or in `0x007D6390`, `0x007D4570`, `0x007D46C0`, `0x007D34C0`, `0x007D2280`, `0x007C8480`.
  - Line 540 of `TestFrustumCull` (`fNewD4 > 1.0f`) matches Retail.
  - The other shader property files were not audited.
- Raw files: `E:\ViblivionQA\scratch\g84\` (local).
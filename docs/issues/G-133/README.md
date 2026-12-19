# G-133: `83711c7` adds a "past end = 0" branch for env and eye-env maps that the exe lacks

- **Domain:** Game Issue (`viblivion`) / Vanilla Byte-Match (Rendering, LOD fade).
- **Reported:** by the user on 2026-12-16 as a review note.
- **Commit:** [`83711c7`](https://github.com/new-coke/viblivion/commit/83711c782a5cf240feb577578a195df755ee0a1f), "BSShader: fix 2.x envmap, eye-envmap, and specular LOD fade range to match 1.2.0416 (#58)". It is on `main`.

## Finding
- **What the commit did** in `BSShaderPPLightingProperty::GetRenderPasses`, for all three fades (specular, env map, eye env map):
  - It added `else if (LODEnd <= fDist) fade = 0.0f;`.
  - It changed the divisor to `LODEnd - LODStartFade`.
- **What the exe does:** per the user, the exe has the extra "past end = 0" check for **speculars only**. The env-map and eye-env-map fades go straight to the `fT` formula.

## Does it matter? (code analysis, not run-tested)
For the env-map and eye-env-map fades, with `fDist >= StartFade` and `LODEnd != 0`:

| Case | Exe (no branch) | Viblivion (branch) |
|---|---|---|
| `End > Start`, `fDist >= End` | `fT >= 1`, fade 0 | 0 |
| `End == Start`, `fDist > Start` | `fT = +inf`, fade 0 | 0 |
| `End == Start == fDist` | `fT = NaN`, `fT < 1` is false, fade 0 | 0 |
| `End < Start` (bad INI) | `fT <= 0`, fade `1 - fT >= 1` | 0 |

- **Default settings:** the output is identical. The only difference is a misconfigured INI with `fEnvMapLODEnd` or `fEyeEnvMapLODEnd` below its `StartFade`. There the exe makes env maps stronger than normal (fade above 1), while Viblivion turns them off.
- **Speculars:** they match the exe.

## Proposed fix
- Remove the two extra `else if` branches, keeping the corrected divisor, so the code matches the exe exactly.
- This is low priority, and only for byte-match fidelity. It would go to the fork.
- **Optional check:** set `fEnvMapLODEnd` below `fEnvMapLODStartFade` in a test INI and compare env maps against Retail.
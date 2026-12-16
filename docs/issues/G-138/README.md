# G-138: under #115, the third-person camera ends a zoom-and-pan at a different pitch from Retail (60 FPS)

- **Domain:** Game Issue (`viblivion`) / Camera (third person). **Introduced by upstream #115** (`f896df4`); inherited by fork #16 (`10386f2`) and the full stack (build 207). Not on `main` and not on #113 alone.
- **Status:** OPEN, found 2026-12-16 with the new scenario [`s_pr16_mouselook_pan`](../../../scenarios/scripts/s_pr16_mouselook_pan.txt). Cause not traced to a line.
- **Player-visible:** after the scenario's third-person zoom segment (key held while the mouse moves) and the pan that follows, the camera rests lower and further left than in Retail and on `main`; the framing stays different while the player stands still. The player's own position and yaw are the same on every build; the end pitch is 0.252 rad on #115 builds against 0.264 on `main` and Retail (about 0.7°).

## Evidence (60 FPS, `--shim --weather-sync`, Retail golden from the smoke run)
| Build | Runs | Mean pixel diff vs Retail at f2327 / f2427 |
|---|---|---|
| `main` 151 | V#10560, V#10708 (old shim), V#10709 | 0.9 / 1.0 |
| #113 alone 165 | V#10732 | about 0.9 |
| **#115 alone 147** | V#10734 | **15.9 / 14.6** |
| **#16 175** | V#10573, V#10707 (shot sync off), V#10710 (old shim) | **15.9 / 14.6–15.6** |
| **full stack 207** | V#10588 | **15.9 / 14.6** |

- **Not the harness:** the input logs (`IN f=` lines in `shim.log`) are identical on every build, the state track matches `main` with no frame offset, and #16 shows the same offset with the screenshot hold off and on the old shim.
- **Not latency:** a one-shot-per-frame burst around the end of the walking pan ([`s_pr16_mouselook_burst`](../../../scenarios/scripts/s_pr16_mouselook_burst.txt), R#10727, V#10726–10731) matches Retail frame by frame (best offset 0 on 30 of 32 frames) on every build, and the render thread on/off (165 vs 210) makes no difference there.
- Picture: [`zoom_f02327_retail_151_147_175_207.png`](zoom_f02327_retail_151_147_175_207.png) (Retail, `main`, #115 alone, #16).

## Likely area
#115's sub-tick look / display-rate camera path applies mouse look between ticks; the vertical component during the zoom segment seems to be accumulated or clamped differently from Retail. Next step: trace the pitch per frame through the zoom segment on 147 vs 151 (`shim_state.jsonl`) to find the first frame where it diverges, then read the #115 camera code for that input path.

## Not checked
- Whether a plain first-person pitch sweep shows the same loss (the first-person pans in the scenario match).
- 144/240 FPS: #115 builds beat `main` there overall, but this segment was not isolated.

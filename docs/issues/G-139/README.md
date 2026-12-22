# G-139: with #113's render thread, the first third-person frames after a console turn show a different body pose and camera framing

- **Domain:** Game Issue (`viblivion`) / Rendering, render thread. **Introduced by upstream #113** (`45bbd7e`); present on fork #16 and every stack built on it.
- **Status** — **Open** after [#113](https://github.com/new-coke/viblivion/pull/113) (`94508f4`). Third-person framing briefly changes after a console turn. The render-thread-off control matched the original base. Player impact on merged code remains unverified.
- The full-stack bisect found this on 2026-12-16. Screenshot pairing remains a possible explanation.
- **What is seen:** 8 frames after the console closes following `player.setangle z 184.47` in third person, #113 builds show the body already turned toward the new heading and a different chase-camera framing. The player state (position, yaw) is identical to `main`. About 60 frames later the pictures match again.

## Evidence
| Build | `s_pr81_icmarket_flicker` f1827 | `s_shadow_fade_check` f1827 |
|---|---|---|
| `main` 151 | 90.2 % | 95.5 % |
| #113 alone 165 | 32.8 % | 45.6 % |
| #113 with `VIBLIVION_OPT=RenderThread=0` (scratch 210, V#10670/10671) | back to `main` (92.80 / 94.08 headline) | |
| #16 175, stacks 186/191/192/204/207 | same as 165 | same as 165 |

Pictures: [`g2_pr81_f1827_rt0.png`](g2_pr81_f1827_rt0.png) (Retail, `main`, 165, 165 render thread off, stack), [`g2_shadow_fade_check_f1827.png`](g2_shadow_fade_check_f1827.png).

The earlier impression that the stack's Market stone looked "more purple" was this framing difference, not lighting.

## Next step
A one-frame-spaced screenshot burst around the console close on 165 vs 210 vs Retail, as was done for G-138, would show whether #113 draws the turned body one frame early (player-visible) or the capture is off.

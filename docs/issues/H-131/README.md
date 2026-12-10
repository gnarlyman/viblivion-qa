# ~~H-131: One-Off ~10 pp Outliers on the Same Build, Shim and Golden~~

| Field | Value |
|---|---|
| **ID** | `H-131` |
| **Domain** | Harness / QA Runner (nondeterminism) |
| **Category / Title** | One-Off ~10 pp Outliers on the Same Build, Shim and Golden |
| **Status** | **Actor: FIXED (scenario script); Swamp: stochastic, can't be fixed by script (H-137)** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

**Rate** (10 new passes per build on a clean harness, shim `E4549781`): swamp 1 in 24 (V#4554); actor 2 in 24 (V#4353 build 63, V#4676 build 53, so not tied to a build). Typical runs repeat to ±0.05 pp. **Swamp:** the earlier "darker/bluer" description was wrong. Mean colours match within 1–3; the cloud layer is displaced. The `coc TelepeExterior` load clears the boot override and the climate rolls a new weather: Rain `38EF2` in 26 of 26 typical runs, Thunderstorm `38EF1` in V#4554. The pin to Clear follows about 655 frames later, but the cloud scroll keeps the offset (H-137). **Actor:** the script hard-coded the `placeatme` Bandit as `ff0008ff`. A random Mud Crab spawn at the WeyeExterior load (`ff0008fd`, CREA `0xB7F`; Retail spawns it too) moved the Bandit to `ff000900`, so every `ff0008ff` command failed (`Invalid reference` in Harness.log). The Bandit was free, fought, was killed, and pushed the player. **Fix:** place and restrain the Bandit before the `coc` (it is then always `ff0008fd`), and `moveto player` after the load; events from 850 on shift +152 (exit 10260). New golden R#4712, in which the crab spawned and the Bandit was still correct. 12 of 12 runs on builds 63/53 have Bandit `ff0008fd` and no ref errors, headline 97.91 (one 97.34, a weather roll). Ignore R#4703 and V#4702: they were exploratory runs. Evidence: scratchpad `h131\`.

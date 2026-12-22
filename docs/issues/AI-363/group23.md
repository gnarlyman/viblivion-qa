# Group 23 · Door holds and ledge guard replay

**Keep the crossing veto. Limit the new ledge guard to Reapers Sprawl.** These are two separate findings. The repeated holds cost c80 ten HP, and the player survived that encounter. The fatal fall happened later, while fighting the Sigil Keeper alone. See [AI-363 Parts Q and S](README.md).

## Which foe prevented the crossing?

Group 23 used build 323, frozen trial `consistent_23` (`8c5a19e0ae7f`). In `sig_c80`, return door `0001D0E3` led back outside through `000220A0`. The planner found the door in all five attempts. The [first check](c80_t3229.png) shows the door under the crosshair. The player was drawing Scamp `208E`.

| Sequence before decision | Model turn | Walk to door | Other hostiles within 2,000, shown as ref (distance, height above player) | Outcome |
|---:|---:|---:|---|---|
| 3250 | 49 | 40 | 2090 (1,251, +911) | held_door |
| 3313 | 50 | 41 | 2090 (1,191, +917), 209A (1,238, +917) | held_door |
| 3381 | 52 | 52 | 2090 (1,196, +916), 209F (1,123, +916) | held_door |
| 3454 | 54 | 12 | 2090 (1,662, +890), 209F (1,259, +908) | held_door |
| 3560 | 56 | 11 | 2090 (1,396, +902), 20A2 (1,680, +862) | [Fought 208E alone](c80_t3574.png) and killed it |

At each pre-step observation the mage Caitiff `2090` and any live summoned Scamp had no sight line. The pathgrid did not connect them to the player. Replaying the observations with the frozen attacker ledger, ESM and pathgrid gave `_unsafe_pull=True` and `safe_to_cross=False` every time. Disabling only the secondary-hostile test in the replay made all five checks pass. This isolates the veto. It cannot establish who would have followed through the door. The [c10 and c12 recordings](../AI-352/README.md) show upstairs enemies following players outside without prior sight.

## What happened after repeated holds?

From c58 through c82, four encounters returned `held_door` more than once against the same lead at the same door with the same permanent blocker. All used `0001D0E3`. The set of summoned companions varied in c68 and c80. Counting only identical sets leaves the c64 and c76 retries and the last c80 retry.

| Session | Lead, blocker | Holds | Gross HP loss holding | Next attack and gross HP loss | Minimum HP in next attack |
|---|---|---:|---:|---|---:|
| c64 | 2092, 2093 | 2 | 18 | Two enemies close for 157 ticks, both died. Lost 157.6 | 35.0 |
| c68 | 208A, 208C | 2 | 0 | Solo kill. Lost 62.3 | 127.7 |
| c76 | 2092, 2094 | 2 | 38 | [Two enemies close](c76_t3657.png) for 128 ticks. Lost 159 and died | 0 |
| c80 | 208E, 2090 | 4 | 10 | Solo kill. Lost 164.5 | 57.5 |

Gross loss sums positive before-to-after HP decreases across physical steps. Healing can offset it. A close pair means the opponent and at least one other enemy were both within 400. In c64 and c76 the second foe went from unseen and 899 or 909 units above the player to visible and about 100 below by the second veto. In c68 and c80 the blocker stayed upstairs. The sample supports rechecking live positions before advising a fight. It gives little reason to force a crossing after a fixed number of attempts.

## How far should the ledge guard apply?

The Keeper fight in c80 started at 176 HP. At [sequence 7034](c80_t6996.png) the player was backing up on the slope. By [7050](c80_t7012.png) the player was below the lip. Landing at 7070 cost 69.8 HP. The second fall at 7118 took the remaining 112.8 HP. The Keeper still had 80.

The [movement replay](scripts/edge_guard_audit.py) reads physical duel inputs and joins the trace by sequence. It applies the existing ledge, shaft and rim guards first and then asks which remaining movement keys `EDGE_GUARD` would suppress. Each row counts decisions that requested a back or side step. Turning, attacking and shielding can still occur when movement is removed.

| Scope | Decisions | Changed | All requested movement removed | Changed with two foes within 300 | All movement removed with two foes within 300 |
|---|---:|---:|---:|---:|---:|
| All cells, initial c58–c82 sample | 28,478 | 641 | 469 | 91 | 69 |
| Reapers Sprawl only | 1,530 | 62 | 62 | 0 | 0 |

There were **no two-foe decisions within 300 in the Reapers Sprawl sample**. A future fight of that kind remains untested. All 62 affected decisions were single backward inputs against the Keeper, comprising 36 recoveries, 25 swing follow-throughs and one mend. The guard removes the movement at c80 sequences 6968–6976 and 7032–7040. That result establishes key suppression only. A live run would be needed to measure survival.

The unrestricted version would remove seven consecutive kite movements in [c69 at 8846–8852](c69_t8798.png). The earlier guards already removed back and forward, leaving right as the requested movement. Both enemies were 119–195 units away. Another concern is diagonal movement. Among 2,993 two-key decisions, 109 would lose a key despite the combined 60-unit projection passing, while 12 would pass despite the combined projection failing. The projection uses the recorded yaw before each turn and estimates direction only.

| Session | Reapers Sprawl sequences affected |
|---|---|
| c67 | 6674, 6761–6774, 6795–6796 |
| c69 | 6939, 6942, 6973–6979 |
| c73 | 6634–6642 |
| c77 | 7306, 7324 |
| c80 | 6968–6976, 7032–7040 |
| c82 | 6651–6652, 6881–6882, 6892–6893, 6898 |

The original comparison ended with the last sampled movement at c81 sequence 8827 and c82 sequence 8899. Use the following commands from the QA checkout with the session logs and local ESM available.

```powershell
.\.venv\Scripts\python.exe docs\issues\AI-363\scripts\edge_guard_audit.py --initial
.\.venv\Scripts\python.exe docs\issues\AI-363\scripts\edge_guard_audit.py --initial --unrestricted
```

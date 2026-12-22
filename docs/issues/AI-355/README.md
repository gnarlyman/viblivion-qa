# AI-355 — Chasing an idle enemy on a disconnected platform

**AI Play / combat and fight memory.** Build 323, Kvatch gate. The player ran
against a rock wall while a Clannfear Runt moved overhead on a separate platform.

## Evidence

Both sessions targeted `FF002057`, base `0003E9CC`, in cell `00021082`.
The Runt finished at 75 of 75 HP in each. Neither duel swung a weapon.

| Session | Recorded behavior | Replay with the change |
| --- | --- | --- |
| `sig_p24` t1169 | [At the wall](p24_wall.png) after 116 steps and 1,160 frames. The Runt was 747 units above the player. | The first six input turns matched. At t1059 the Runt lost sight of the player, 655 units below it. Control returned before the first chase step. |
| `sig_p25` t1521 | From the [foot of the slope](p25_start.png) to [the wall](p25_wall.png) in 101 steps and 1,010 frames. The Runt was 784 units above the player. | At t1420 the Runt was already out of sight, 770 units above. The controller returned without issuing movement. |

In `sig_p24` the player lost 5 HP at each of t1054, t1061, t1064 and t1066,
then healed 7. These losses were consistent with [Harrada Root damage](../AI-41/README.md).
The shim does not identify the source of the hit. The old fight memory blamed
the Runt for the net 13 HP and warned against its entire kind.

## Controller change

The exterior pathfinder may return a straight segment across a height gap
when no route joins the two levels. In both recordings the nearest level
nodes belonged to separate components of the same exterior worldspace.

The controller now returns `stuck` with `disconnected_above=true` for a lone,
idle foe out of sight on a higher component when no route connects level
anchors and there has been no engagement. The result preserves the HP change
and identifies the hostile still present. The fight ledger ignores this
approach. Connected climbs, active opponents, downhill chases and missing
pathgrid data retain their ordinary handling.

Regression tests are in `tests/test_duel_chase.py`. The recorded-input check
used the original observations and pathgrid, comparing each compiled turn
until the controller returned. It cannot predict the player's next decision.

A screen of 207 recorded attack actions with duel steps in `sig_p1` through
`sig_p25` found the height, component and inactivity conditions in 12 of
17 stuck actions and none of the 150 actions reported as kills. The screen
checks historical inputs and is separate from the two controller replays.

## Verification on build 323

**Fixed in QA.** Both live trials loaded `sig_p25_t01326`, moved to
`00068951` and targeted `FF002057` with the same controller snapshot.
The control disabled only the disconnected-level check. All compiled
inputs matched through turn 17. The probe stopped after this one attack.

| Session | Steps | Frames | Player HP | Outcome |
| --- | ---: | ---: | ---: | --- |
| `duel_chase_cc5_off` | 116 | 1,160 | 176 → 158 | [Stuck at the wall](cc5_wall.png) |
| `duel_chase_cc5_on` | 12 | 120 | 176 → 176 | [Returned control at the slope](cc5_return.png) |

In both trials the Runt was alive at 75 HP. Neither counts as a kill.
For the reachable control, the `sig_p26` recording at t1369 starts with
the Runt 67 units below the player. Replaying the controller with the
prior Runt's t1092 reach and strike history reproduced all 251 compiled
inputs through t1619. The controller returned `killed` and the same ref
had `dead=1` despite a residual HP reading of 0.1. The [end of the
fight](p26_runt.png) follows the care steps at t1627. This was a replay
of the earlier run's observations, not a second live kill.

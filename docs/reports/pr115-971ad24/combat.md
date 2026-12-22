# Tutorial rat combat

**Failed Retail replay at the Retail clock.** Main killed the rat in all four Retail-clock runs. PR #115 left it alive in all four. With an exact 60 Hz clock, the result reversed in both repetitions. All twelve runs show three attack-related fatigue drops, and the PR earned Hand to Hand credit even when the rat survived. The approach diverges before the first button press. Standalone combat behavior and the first differing hit decision remain unverified.

The [scenario](../../../scenarios/scripts/s_probe_combat_00038176_00022ff6.txt) stages the same digest-checked save in cell `00022FF6`, follows a recorded mouse and keyboard sequence, throws three unarmed attacks, then records an F5 snapshot. The target is rat `00038176`. Build 322 is [main 66e2ce4](https://github.com/new-coke/viblivion/commit/66e2ce459e4acf46d136787665b2cb8a36159833). Build 323 is [PR head 971ad24](https://github.com/new-coke/viblivion/commit/971ad24775ba5aec0ea50b803b9e0c61d0278d68). The runs used a headless 60 Hz shim and the same Retail reference R#10285. The run manifests and frame logs distinguish the integer 17/17/16 ms cadence from the exact 60 Hz clock. All captured three shots without synchronization timeouts. The first pair used shim digest `58e88e1ced…`. Every repeat and clock control used `a5a611f5da…`, including the Retail-clock repeats with the same approach and outcome as the first pair.

| Clock / interpolation | Main V# | PR V# | Main / PR at F5 | Hand to Hand usage gain |
| --- | --- | --- | --- | --- |
| Retail / default | 13020, 13192, 13214 | 13021, 13193, 13215 | Killed / alive | +1.8 / +1.2 |
| Retail / off | 13210 | 13211 | Killed / alive | +1.8 / +1.2 |
| Exact 60 / default | 13203, 13221 | 13199, 13224 | Alive / killed | +0.0 / +1.8 |
| Retail R#10285 | — | — | Killed | +1.8 |

The seed's Hand to Hand usage is 5.615124. Each killing snapshot records rat life state 1 and the player `00000014` as killer. The survival snapshots have no changed life state and a zero killer field. The [decoded saves and fatigue events](evidence/combat-runs.csv) include every repeat. [The first attack screenshot](evidence/combat-f01227.png) shows the rat in different positions and different stages of the swing on the two clocks. [The later screenshot](evidence/combat-f01396.png) shows the corpse in the runs that earned the kill and the camera facing cave geometry in the two survival runs.

## First differences

Shim script frames 0–800 are shared by all twelve runs. The 193 input events, player pitch and yaw, cell, weather, mode and captured flags match across them. The probe's trigger at 63 is the first approach mouse movement. The three attack presses are at 475, 508 and 560. Retail pairs with shim frame `n` at sampled frame `n + 743`, including the one-frame [Retail Present offset](../../issues/H-225/README.md). [Sampled coordinates](evidence/combat-frames.csv) include the aligned Retail track.

| Script frame | Event | Retail clock gap | Retail clock gap with interpolation off | Exact 60 gap |
| ---: | --- | ---: | ---: | ---: |
| 8 | First Retail-clock position difference, vertical settling before input | 0.005768 | 0.005768 | 0 |
| 78 | First forward input reflected in position | 0.215437 | 0.215437 | 0 |
| 79 | First exact-clock position difference | 0.107422 | 0.107422 | 0.000031 |
| 466 | Approach just before paths separate | 0.603 | 0.603 | 0.004 |
| 469 | Exact-clock gap first exceeds one unit | 3.969 | 1.028 | 1.264 |
| 475 | First attack press | 7.509 | 1.227 | 8.597 |
| 508 | Second attack press | 8.088 | 7.907 | 42.864 |
| 560 | Third attack press | 45.921 | 55.678 | 101.671 |
| 800 | Final sampled position | 151.240 | 179.998 | 198.888 |

The distances are main versus PR in game units. At frame 78, the horizontal step is 5.173 units on Retail and main with the Retail clock, and 5.388 on the PR with either clock and on main with exact 60. The ratio of 0.96 matches 16 ms divided by 1/60 s. PR runs on the two clocks have identical reported positions through frame 467. Their first separation is 1.705 units at 468. On exact 60, main and PR stay within 0.01 units through frame 468. Both separations predate the first attack. At the third press, PR under the Retail clock is 55.54 units from the aligned Retail player position. PR under exact 60 is 4.29 units away. Main under the Retail clock is 9.83 units away and kills the rat despite the offset. These are player coordinates. The rat's position and the separation between the actors at the strike were not logged.

The recorded button edges establish delivery to the shim. In all runs the player's fatigue drops by about 6.83 after each of the three presses, including when the rat survives. For example, under the Retail clock the drops are at 496/527/580 on main and 495/527/581 on the PR. In the engine's melee animation path, the game handles the strike and then charges fatigue. Its Hand to Hand credit is queued after target resolution and granted after the attack animation. Those observations establish swings and differences in credited attacks. The saved usage total cannot identify which swing earned credit or how much damage it did. [Strike and fatigue](https://github.com/new-coke/viblivion/blob/971ad24775ba5aec0ea50b803b9e0c61d0278d68/src/Oblivion/AI/Actor.cpp#L14862-L14889) · [Target resolution](https://github.com/new-coke/viblivion/blob/971ad24775ba5aec0ea50b803b9e0c61d0278d68/src/Oblivion/AI/Actor.cpp#L6853-L6885) · [Queued skill credit](https://github.com/new-coke/viblivion/blob/971ad24775ba5aec0ea50b803b9e0c61d0278d68/src/Oblivion/AI/Actor.cpp#L6985-L6988) · [Granted skill credit](https://github.com/new-coke/viblivion/blob/971ad24775ba5aec0ea50b803b9e0c61d0278d68/src/Oblivion/AI/Actor.cpp#L15146-L15158).

## What the controls establish

Main supplies its frame delta to player updates. The PR runs player and AI updates at the fixed step and stages input for those updates. Turning interpolation off removes the PR's pose blending while retaining its fixed simulation. Main's interpolation setting also controls an older Havok stepping branch when `iUpdateType=0`, so the toggle is not the same intervention on both executables. The original outcome persists with the setting off. Changing the display clock at the same nominal 60 Hz reverses the outcome, even though the input event sequence stays identical. [Main player update](https://github.com/new-coke/viblivion/blob/66e2ce459e4acf46d136787665b2cb8a36159833/src/Oblivion/Misc/Main.cpp#L2931-L2955) · [PR tick loop](https://github.com/new-coke/viblivion/blob/971ad24775ba5aec0ea50b803b9e0c61d0278d68/src/Oblivion/Misc/Main.cpp#L3344-L3412) · [PR fixed-step scheduler](https://github.com/new-coke/viblivion/blob/971ad24775ba5aec0ea50b803b9e0c61d0278d68/src/BSHavok/bhkWorld.cpp#L2694-L2748) · [Main interpolation gate](https://github.com/new-coke/viblivion/blob/66e2ce459e4acf46d136787665b2cb8a36159833/src/FpsUnlock.cpp#L273-L277).

The evidence favors a clock-sensitive encounter whose attack outcomes change with the approach and actor timing. The melee lookup uses target range, strike angle and line of sight. The captures lack per-strike rat position, selected target, hit and damage telemetry, so none of those individual checks can be assigned as the cause. This probe fails Retail replay parity under the standard Retail clock. A general combat regression remains unverified. A follow-up below tests stationary melee. Per-strike rat contacts remain unmeasured. [Melee lookup](https://github.com/new-coke/viblivion/blob/971ad24775ba5aec0ea50b803b9e0c61d0278d68/src/Oblivion/AI/CombatController.cpp#L534-L597).

## Passed control with a restrained target

In a separate game test Aelwin Merowald was restrained on Talos Bridge and returned to the same spot before each punch. The player stood still in the Weye seed with fists drawn. Each trial checked both start positions and measured the target's health loss three times. The player and target began each punch 68.66 to 70.01 units apart. All twelve strikes dealt 1.2100 health damage. These are in-engine fixed steps. They bypass the variable approach and use a human target, so they cannot settle rat-specific hit tests.

| Script | Main log and first punch | PR log and first punch | Checks |
|---|---|---|---|
| [60 FPS](melee60.txt) | [V#13274](evidence/13274.txt) [frame](evidence/13274-punch0.png) | [V#13275](evidence/13275.txt) [frame](evidence/13275-punch0.png) | 5/5 each |
| [240 FPS](melee240.txt) | [V#13276](evidence/13276.txt) [frame](evidence/13276-punch0.png) | [V#13277](evidence/13277.txt) [frame](evidence/13277-punch0.png) | 5/5 each |

An earlier setup toggled Ready and forced target health to 5000. The first attack readied fists, and health fell from 5000 to 14 on the next attack. All four runs gave those values ([V#13270](evidence/13270.txt), [13271](evidence/13271.txt), [13272](evidence/13272.txt), [13273](evidence/13273.txt)). Those trials were unsuitable for damage comparisons. The final controls removed both overrides.

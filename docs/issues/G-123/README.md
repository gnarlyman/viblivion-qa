# G-123 - Two tutorial fights give different outcomes under the same recorded inputs

**Low-priority observation. Both encounters are outside the active defect backlog.** On 15 December 2026 the player reached the same encounter on build 135 (`5a9f1a0`), build 151 (main `30628bd`) and Retail. The saved life state of the same actor differed on both repeats. The player paths also drifted, so these runs cannot establish a combat defect.

## Disposition

On 15 December 2026 both encounters were downgraded to `replay_variation` under the [functional parity policy](../../AI_PLAY_INVESTIGATION.md#functional-parity). The same player inputs produced different target life states, in opposite directions. Neither replay established that the two players actually made equivalent contact. The omission controls rule out the recorded movement alone killing either rat. They cannot establish whether a particular blow should have landed.

Retain the [measurements and decisions](functional_review.json) for future comparisons. Neither encounter counts as verified coverage or an active game defect. An identical replay has low priority when fresh alternatives exist. Reopen if there is evidence of a specific rule violation under matched conditions, such as confirmed equivalent hits giving incorrect damage, or of a player-visible failure such as an encounter that consistently blocks normal progress despite adaptive retries.

## Timing follow-up

[H-225](../H-225/README.md) corrected the harness comparison of completed frames. The frame numbers in the original tables and coordinate files below retain each engine's raw labels. For the same completed update pair Retail world frame `n+1` with shim `n`. The mean horizontal gap on the approach fell below 0.01 units in both encounters. The [aligned measurements](../H-225/combat.json) still show gaps near 39 and 34 units at the last attack. The measured differences remain after alignment. In the second encounter the paths also diverged with attacks omitted.

## First encounter, rat 00159838

| Side | Initial contact, 1026 | After the interaction, 1220 |
| --- | --- | --- |
| Retail R4 | ![Rat in the player's view](retail-contact.png) | ![Player faces the wall](retail-after.png) |
| Main V10 | ![Rat in the player's view](port-contact.png) | ![Rat at the player's feet](port-after.png) |

The screenshots establish the different positions. The [saved actor records](evidence.json) establish the outcome. The results refer to private investigation `92544225726d4b9da55e8d08daf69716`. Local run IDs do not refer to the shared database.

| Engine | Original attack inputs | Same movement with attack buttons omitted |
| --- | --- | --- |
| Retail | R4 and R2 alive | R1 and R3 alive |
| Build 135 | V8 and V7 dead | V5 and V6 alive |
| Build 151 | V10 and V11 dead | V9 and V12 alive |

## Standalone reproduction to try in Oblivion64.exe

1. Load the [tutorial save](start.ess) in the Imperial Substructure. Leave the starting view unchanged for about one second.
2. Turn left toward the passage, move ahead to meet the approaching rat and keep moving toward it. Use the normal attack control four times in roughly two seconds.
3. Stop and look at the rat. Check its state by opening the console and entering `prid 00159838`, then `GetDead`. The recorded port encounter ends with the rat dead.

Manual reproduction remains unverified. Movement and attack timing affect the outcome.

## Investigation

The [recorded timeline](interaction.txt) came from `NG_v4_03_t00847`, decision 89, turn 873. No manual target or path was supplied to the investigator. Both engines delivered the 100 recorded in-world events plus a final quicksave press and release. In the controls only the attack button edges were removed. The seed and all four positive Viblivion runs identified the same actor reference `00159838`, initially alive. The port saved life state 2 with the death event set. Retail and the controls had no death state or death event.

The player coordinates are close at world frame 271. By frame 384 the positive pair differs by about 37 game units in the horizontal plane. This is enough to question whether later inputs reached the actor in the same way. Any future damage comparison should establish equivalent contact first.

The comparison worker could not reload the PowerShell stdin entry point for the second build. All four game captures had completed successfully. The same comparator ran directly on those captures against the original four pinned Retail runs. The recovered report is `recompared.json` in the trial directory. All 12 saved outcomes and input logs were independently rechecked. The candidate was excluded from confirmed sweeps.

## Second encounter, rat 00038818

The direction reversed in a different checkpoint. In [the second trial](second-evidence.json), Retail recorded a dying actor (life state 1, death event still clear), while both Viblivion builds recorded an actor still alive. All six attack omissions left it alive. These observations are about the state at the snapshot, with no claim about the final death animation.

| Side | First attack, 1063 | After the interaction, 1180 |
| --- | --- | --- |
| Retail R4 | ![Player aimed at rat](second-retail-contact.png) | ![Rat visible to the left](second-retail-after.png) |
| Main V12 | ![No rat in view](second-port-contact.png) | ![Player looking down at the floor](second-port-after.png) |

| Engine | Original attack inputs | Same movement with attack buttons omitted |
| --- | --- | --- |
| Retail | R4 and R3 dying | R1 and R2 alive |
| Build 135 | V6 and V7 alive | V8 and V5 alive |
| Build 151 | V12 and V9 alive | V10 and V11 alive |

Investigation `7eec1a3a2f5c44b1991649d0da1322b4` selected `NG_crumb_02_t00891`, decision 170, turn 917. The source observation reported death with one health point left. Later observations confirmed the death flag. The investigator gave it lower priority and checked the actor in independent replay saves. R4 and V12 start at the same horizontal coordinates. At the first recorded attack (world frame 311) they are about 1.4 game units apart, at the second (344) about 34, and at 438 about 83. The [timeline](second-interaction.txt) is excluded from the registry. Opposite outcomes in the two encounters make a general claim about higher or lower damage unwarranted.

### Standalone reproduction to try in Oblivion64.exe

1. Load the [second tutorial save](second-start.ess) in the Imperial Substructure.
2. Turn left, move toward the rat, then look down and attack twice about half a second apart while continuing forward.
3. Stop, open the console and enter `prid 00038818`, then `GetDead`. In the recorded port encounter the rat is still alive.

The manual steps are approximate and unverified.

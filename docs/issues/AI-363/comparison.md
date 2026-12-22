# Where c57 lost health after the veto

In [AI-363](README.md), `sig_c57` survived the Corridors fight with 36.468 of 176 HP. **Only 10 of the 160.532 damage occurred during a door hold.** The player walked away from the door before the first hold action. After the last hold action, the player took another 150.532 damage and recovered 21 HP.

## Group 15 audit

See also the [group 16 audit and retreat analysis](group16.md).

All three sessions matched the trial roster and all 553 driver prompts matched the goal including the archetype. Each had one autonomous attempt with a complete log. Only c57 closed the gate.

| Session | Prompts | Confirmed attackers dead | Outcome |
|---|---:|---:|---|
| c55 | 97 | 17/18 | Died fighting Scamp `20C1`. [Worker timeouts](../H-259/README.md) had ended before death. |
| c56 | 285 | 25/28 | [Returned to the lower exterior](../AI-362/navigation.md#live-check-in-group-15), died with `205C`, `206E` and `2074` alive. |
| c57 | 171 | 26/26 | Closed the gate at full health. |

## Three wins from the same save

All three used build 323 and `kvatch_pregate_steel_clean_t00060` (save SHA-256 prefix `9b22df0741bf`). The offline attacker audit requires death evidence for every confirmed attacker before taking the Sigil Stone. A solo pull below means a crossing back to cleared ground with a single pursuer killed there. It excludes fights beside a door and manual crossings.

| Session | Confirmed dead at stone | Solo pulls | Minimum HP | Model turns | First Scamp fight in Corridors |
|---|---:|---:|---:|---:|---|
| c36 | 24/24 | 1 | 29.862 | 160 | Pulled `20E7` through `85FA1`, 29.862 HP at kill |
| c38 | 26/26 | 2 | 65.719 | 168 | Pulled `20C1` through `85FA1`, 123.197 HP at kill |
| c57 | 26/26 | 3 | 14.596 | 170 | Crossing at `85FA0` vetoed, killed `20B5` inside with `20B6` nearby |

- **Early pulls.** c38 brought one Scamp outside through `1D0E3`. c57 brought two out separately through that door at model turns 36 and 44. At turn 53 it brought a Dremora through `1D118` from Rending Halls back to Blood Feast. c57 started each crossing at 176 HP and had 134.6, 104.096 and 123.578 HP at the respective kills.
- **Corridors.** c36 and c38 entered via `1D580`, then crossed back during the fight at model turn 70. c57 entered via `1D581`. Both Scamps had already aimed casts at the player by sequence 5695, before the veto. c57 fought inside, then manually took `85FA1` at turn 81 with just 26.468 HP. All three re-entered via `1D580` and followed the high bridge route through Reaper's Sprawl, back to Corridors and upper Blood Feast. c38 made an extra return through `1D4F0`.
- **Limits.** c57 had no attack outcome of `timeout`, so it gives no test of the new instruction to heal before retrying a timeout. These three selected wins used different controller configurations. They cannot establish a win-rate improvement.

## Model turn 78 in the frozen group 15 controller

| Physical sequence | Observed action | Damage | Healing |
|---|---|---:|---:|
| 5677–5800 | Veto at 5786, then seven `close_in` actions at 5794–5800 | 0 | 0 |
| 5801–5803 | Three `door_hold` actions, [hit at 5802](c57_t5772.png) | 10 | 0 |
| 5804–6029 | Hide, [advance under fire](c57_t5776.png) and fight | 68.073 | 21 |
| 6030–6190 | [Both Scamps within 300](c57_t6000.png) | 82.459 | 0 |

The log's `kite.veto_hold` records adoption of a hold. The movement restriction still depends on the foes' distance and height. At 5794 both Scamps were more than 150 units above the player. At 5801 the player had advanced 345 units from the veto location. The second Scamp's height difference had dropped to 145.7. It rose from 148.2 to 157.7 at 5804, disabling the restriction. The later veto at turn 141 recorded **zero** hold or cover actions.

The first Scamp came within 300 at 5864, after 40 damage. Both were within 300 for the final 161 steps. The timing does not identify the source of each hit. The post-freeze change to accept one distant foe on the same floor would first meet that condition at 5795 on this trace. Only a new run can show what happens after the player changes course.

## Model turn 85

Waiting after the manual crossing failed to restore health. Fighting `20B6` took 84.167 HP. Twelve successful mends restored 84 HP, and the player used a Restore Magicka potion. The apparently small change from 26.468 to 26.301 HP hides a [minimum of 14.596 HP](c57_t6374.png). The return to 176 HP happened after combat.

## Evidence

Use `tools.kvatch_audit` on `sig_c36`, `sig_c38` and `sig_c57` under the AI sessions root. For c57 use trial `consistent_15` (hash prefix `cd0d91c482d0`) and `--check-prompts`. The audit passed from the specified save. The game's session verdict remains `unverified` for assisted origin. The stone was acquired at log turn 9880 and the gate closed at 9882.

The table sums downward and upward HP changes separately from physical `turns.jsonl` steps with a sequence number, excluding model summaries. Distances use the two live hostile references in each step's before-observation. The frame links use the recorded filenames. The mend and potion counts come from the `duel_trace.jsonl` end record for `FF0020B6`.

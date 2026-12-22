# AI-361 · Can a load door buy time against a summon?

**Summoned Scamps followed through the exact door reached in c64. Clannfear pursuit remains unverified.** Keep the second-hostile check. Crossing this door and waiting for the rest of a 45-second summon would expose the player to both enemies if the Clannfear behaves like these Scamps.

## Same door, same build

Build 323 (`971ad24775`), door `0001D4F0`, Blood Feast `0001D0C8` to Corridors of Dark Salvation `00085E4F`. In each case the hostile summoned Scamp (`000C8924`) had no line of sight before crossing. The same reference appeared alive and hostile in the destination. Both HUD captures identify a Dremora Caitiff's Scamp.

| Run | Crossing log turn | Scamp ref and distance before | Destination world frame | First Caitiff sample | First Scamp sample | Evidence |
|---|---:|---|---:|---|---|---|
| sig_c32 | 6754 | FF0020B1 at 1,420 | 94124 | FF00208E at +263 frames | 94417, +293 frames (4.88 s), 275 units | [Arrival](c32_t6609.png) · [Scamp in melee](c32_t6689.png) |
| sig_c33 | 8773 | FF0020CD at 1,388 | 101525 | FF002096 at +278 frames | 101808, +283 frames (4.72 s), 171 units | [Arrival](c33_t8600.png) · [Scamp in melee](c33_t8650.png) |

The two foes first appeared just 30 and 5 frames apart respectively. The times are sampled at 60 world frames per second, so the actual crossings may have happened earlier. Both arrivals came after the normal four-second pursuit grace. The group 19 kite watch allows 15 seconds but returns on first contact, which can precede a second arrival by a fraction of a second.

## Why c64 stayed in the Blood Feast

In `sig_c64` the first live sample of Clannfear `FF0020C0` was world frame 79700. At [log turn 7676](c64_t7534.png), frame 79997, the player had 176 HP and targeted `0001D4F0`. Summoner `FF002094` was 1,245 units away without sight. The Clannfear was 1,294 units away, hostile and **had sight**. At [turn 7701](c64_t7559.png) it was 118 units away on the same side of the door.

Replaying the door observation through frozen `consistent_18` returned `wait_out_summon = (0, 0, True)`. The sight condition prevented any waiting. The final boolean permits the next check. That check returned `_unsafe_pull = True` and `safe_to_cross = False`. The recorded kite result was `escape_aborted` with `veto_hold = True`.

The attack on turn 117 started at 176 HP and returned `lost` at 79.064 HP. Turn 118 ended in death at world frame 81341, 27.35 seconds after first sighting. The nominal time remaining was 17.65 seconds if first sighting coincided with creation. At the door the nominal time remaining was about 40 seconds. No cell change occurred while the Clannfear was present in c31, c49 or c64.

## Group 19 replay and crossing audit

The frozen group 19 helpers (`ec40c5cddbaf`) first selected the Clannfear on the observation [after log turn 7690](c64_t7548.png), world frame 80133. The player still had 176 HP. The Clannfear was 463 units away, closing from 505, with sight. The caster was 1,144 away without sight. The controller estimated 37.8 seconds left and selected `0001D4F0`, 90 units away with 41 units to its approach point. This checks the trigger and door selection only. The actual c64 run stayed in the room.

For the pre-group-19 `sig_*` logs, I counted physical steps with a sequence number, a changed cell and a live summon in the last observation before activation. I matched base and full reference within the same attempt until the next transition, end of log or the first sample past 50 seconds. All 11 cases within 1,500 units involved hostile Scamps (`000C8924`). Neither pursuit nor separation of a strong summon is established by these cases.

| Session | Log turn | Action | Door | Summon | Distance | Destination samples | First seen across |
|---|---:|---|---|---|---:|---:|---|
| c06 | 8823 | activate | 1DAB1 | 20D0 | 498 | 284 | Unseen |
| c32 | 6754 | escape_door | 1D4F0 | 20B1 | 1,420 | 413 | +293 frames |
| c33 | 8773 | escape_door | 1D4F0 | 20CD | 1,388 | 486 | +283 frames |
| c36 | 4099 | activate | 1D127 | 20BD | 1,458 | 407 | Unseen |
| p11 | 3401 | activate | 93EDF | 20B4 | 825 | 15 | Unseen |
| p16 | 4092 | activate | 1D581 | 20B0 | 467 | 396 | Unseen |
| p33 | 2692 | pull_door | 1D0E3 | 2091 | 1,478 | 545 | Unseen |
| p37 | 3003 | activate | 1D581 | 20B2 | 516 | 270 | Unseen |
| p9 | 3515 | activate | 1D127 | 20B2 | 1,272 | 57 | Unseen |
| p9 | 3975 | activate | 1D127 | 20C7 | 1,467 | 71 | Unseen |
| p9 | 4055 | activate | 1D11B | 20CB | 421 | 10 | Unseen |

The five cases at 421–825 units all lacked a destination sighting. The two positive cases used a different door and began farther away. Those differences and varying time left make the counts unsuitable as a Clannfear pursuit probability. The earlier six-row sample included p9 turn 4210, a model summary of an attack with no physical step. Its actual crossing was turn 4067, before the summon in question was present. In c06 the activation was turn 8823.

In the frozen group 19 implementation, `_kite_cross` calls `escape` with a 900-frame limit. A hostile within 1,500 immediately starts a nested duel. If nobody is detected, the hint says the summon cannot follow and quotes time remaining from before the approach and watch. The recordings contradict that guarantee. Recheck the clock at handoff, warn that either foe may still arrive, and keep watching for a partner during the fight.

## A different outcome at another door

Build 323 session `20261220_192715_0ac7`, log turn 450, door `0001DAB1` from Sigillum Sanguis to Blood Feast. The player left hostile Scamp `FF0020F0` and Caitiff `FF0020DC` behind. The Caitiff appeared at destination frame 8078, 165 frames after arrival. The Scamp was absent from all 62 valid destination samples. When the player returned at turn 518, frame 8609, the same Scamp was alive in the original cell. That supports separation over this visit, about 11.6 seconds. It cannot prove the creature never crossed between samples.

## Scope and recommendation

The archive search covered the local `ai_sessions` and `gate-volume/ai_sessions` turn logs. It matched raw nearby actors by session, attempt, reference and base. The crossing examples use physical steps and a changed interior cell, excluding outdoor grid boundaries and model summaries. The three Clannfear sightings are the only live instances of base `000C8BCD` found in that scan. The two same-door examples demonstrate a possibility, without establishing a pursuit rate for other summons.

The build's [summon creation](https://github.com/new-coke/viblivion/blob/971ad24775ba5aec0ea50b803b9e0c61d0278d68/src/Oblivion/Magic/SummonCreatureEffect.cpp#L444-L455) sets up a commanded actor. [Actor pursuit](https://github.com/new-coke/viblivion/blob/971ad24775ba5aec0ea50b803b9e0c61d0278d68/src/Oblivion/AI/Actor.cpp#L4485-L4490) and [door activation on a path](https://github.com/new-coke/viblivion/blob/971ad24775ba5aec0ea50b803b9e0c61d0278d68/src/Oblivion/Pathfinding/PathLow.cpp#L661-L682) provide a possible route. These paths cannot predict whether a particular creature will follow.

For an OUTLAST probe, track both references across the transition. Reassess on either arrival, damage or loss of cover. A missing reference alone cannot establish expiry. Keep this separate from the current safe wait in cover before crossing.

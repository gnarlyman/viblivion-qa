# AI-361: Death to a summoned Clannfear that would have expired

**Domain:** AI Play / combat tactics (`src/vibqa/play/duel.py`)
**Status:** OPEN
**Found in:** `sig_c49` (group 13, `var/agent-chat/consistent_13`), confirmed in `sig_c31`.

## What happened

`sig_c49` died in the Blood Feast (`0001D0C8`) at model turn 131. It had 17 kills and full health until then.

1. Travel stopped near Dremora Caitiff `FF002089` (base `00092D9A`, 74 HP).
   - The Caitiff kept its distance but did attack:
     - an attack wind-up (`act 2`) at seq 8992–8994, then a cast (`act 3`) at seq 8994–9001, from 960–1,100 away; the Clannfear appeared during this cast (step 3);
     - an aimed cast at seq 9028–9031 from 1,129 away (`fact 2` at 9026–9027, then `fact 3`), booked by `attackers.evidence` and still outstanding in the attacker audit.
     - *(Corrected 2026-12-22; this line first read "never attacked: `fact -1` throughout". The duel trace and `turns.jsonl` both show the actions above.)*
2. The kite ran 841 → 1,406 units, and the Caitiff did not follow.
   - `kite_door` (seq 9024, door `0001D4F0`) gave up. The duel went to `close_in` toward the Caitiff, which was 1,258 away and in sight. The leash only applies out of sight.
3. At seq 8999 a Clannfear `FF0020D2` had appeared next to the Caitiff: base `000C8BCD` (SummonClannfear), 180 HP.
   - Walking toward the Caitiff brought the knight to it: 1,212 → 238 units.
   - It attacked at seq 9041, and the duel switched to it.
   - The HUD reads **"Dremora Caitiff's Clannfear"**: [c49_summoned_clannfear.png](c49_summoned_clannfear.png), [c49_clannfear_fight.png](c49_clannfear_fight.png).
4. Against the Clannfear the knight dealt 23.1, took 143.7 and died. It carried no potions.
   - The projected margin was −388.
   - No early exit applied:
     - `ESCAPE` needs two foes on us;
     - `hp_low` is vetoed by `cornered`, because a foe this close keeps pace.

`sig_c31` died the same way. Clannfear `FF0020A2` (base `000C8BCD`) appeared next to Caitiff `FF00209F` during a cast ([AI-352](../AI-352/README.md), seventh group).

Group 18 added a third death in `sig_c64`. [Door pursuit evidence](doors.md) shows summoned Scamps following through the exact door c64 reached in under five seconds. None of the three players crossed while a Clannfear was present.

## The summon's time limit

From the Caitiff's spell list in `Oblivion.esm` (`00092D9A` SPLO → LVSP `000887F5` LL0DremoraMageSummonLvl100):

| Effect | Creature (summon base) | Duration |
| --- | --- | --- |
| ZSCA | Scamp (`000C8924`) | 20 s |
| ZFIA | Flame Atronach (`000C8BC9`) | 30 s |
| ZCLA | Clannfear (`000C8BCD`) | **45 s** |
| ZDAE | Daedroth (`000C8BCE`) | 30 s |
| ZSPD | Spider Daedra (`0018BA22`) | 20 s |
| ZSTA | Storm Atronach (`000C8BCB`) | 40 s |
| ZXIV | Xivilai (`0018BA25`) | 30 s |

The 20 s for the Scamp matches the 1,157–1,235 frames measured in c32/c33.

How long the knight lived after the Clannfear first appeared:

| Run | Clannfear | First seen (world frame) | Death | Survived |
| --- | --- | --- | --- | --- |
| c49 | `FF0020D2` | 102,195 | 104,099 | 31.7 s |
| c31 | `FF0020A2` | 64,796 | 66,984 | 36.5 s |
| c64 | `FF0020C0` | 79,700 | 81,341 | 27.4 s |

The knight died roughly 9–18 seconds before estimated expiry, counting from the first sighting. Killing the caster (74 HP) also removes the summon.

`VIBQA_DUEL_WAIT_SUMMON` (`engagement.wait_out_summon`) already waits out summoned Scamps at the exit, but only base `000C8924`, for up to 22 s.

## Proposed change

1. **Summon clock.** Record the world frame when each summon-base reference is first seen. The remaining time is its duration minus its age.
2. **Outlast.** *(Not built: no `VIBQA_DUEL_OUTLAST` flag exists. `summon_wait` below covers the not-on-us case.)* Applies when the foe is a summon with time left and we are not winning the exchange. The knight then:
   - keeps its shield up;
   - backs off along the kite or trail route;
   - strikes only into a recoil;
   - never lunges or closes in.

   The duel ends when the summon expires.
3. **No chase into a fresh summon.** If the caster we are closing on has a summon with time left, do not close in. Hand back to the model with the time remaining instead.
4. **`wait_out_summon` for all seven bases**, with per-base durations (Codex, `engagement.py`).

### c31 is a different case

In c31 the caster came to us, so waiting would not have helped:

- Caitiff `209F` pursued (`fact 3`), then attacked at 412, and its Clannfear came with it.
- From seq 4358 both were on us. The duel's targets:
  - It stayed on whichever foe it was already fighting.
  - `SWITCH_OPEN` moved it to whichever foe recoiled.
- So most blows went to the Clannfear (180 → 146). The Caitiff ended at 59.5 of 74 while 100–210 away.
- Killing the Caitiff would have removed both foes.

Most damage was taken while blocking (by the previous tick's action):

| Run | `block` | `swing_follow` | `recover` | `kite` |
| --- | ---: | ---: | ---: | ---: |
| c49 | 108.1 | 34.6 | 29.1 | 19.6 |
| c31 | 128.7 | 16.7 | 27.7 | 15.0 |

Standing behind the shield does not hold a Clannfear off.

## Changes in the working tree (2026-12-22)

| Change | Where | Flag (default off) |
| --- | --- | --- |
| Summon clock: first world frame of each summon-base ref; `summon_left()` | `navguide.SUMMON_S`, `note_summons`, `summon_left`; called from `session.step` | always on (record only) |
| Wait out a strong summon (≥ 100 HP) that is not on us (> 500, not attacking, has not hit us): new kind `summon_wait`. It takes the place of lunges, holds and `close_in`; hiding, tether and door hold still run. Trace field `summon` = [ref, s left]; result `summon_waited`. | `duel.py` | `VIBQA_DUEL_SUMMON_WAIT=1` |
| Model hint `summoned` on nearby summons: seconds left, dies with its caster, keep away if stronger | `session._mark_summons` | `VIBQA_DUEL_SUMMON_WAIT=1` |
| With a summon on us (within its reach + 200), target a Caitiff within 400 | `duel.py` (after `_pick_opponent`) | `VIBQA_DUEL_CASTER_FIRST=1` |
| `wait_out_summon` handles all seven bases, with a deadline set from the clock (Codex) | `engagement.py` | both `VIBQA_DUEL_WAIT_SUMMON=1` (the original exit wait) and `VIBQA_DUEL_SUMMON_WAIT=1` (the extension) |

Tests (`tests/test_duel_chase.py`):

- The c49 geometry gives `summon_wait` with the flag on (fresh, or 13 s left) and `close_in` with it off.
- There is no wait for:
  - an expired summon;
  - one on us;
  - one attacking;
  - a 16 HP summoned Scamp.
- Clock arithmetic.
- The c31 geometry targets Caitiff `209F` with `CASTER_FIRST` on, and the Clannfear with it off.

Lab check before any live run: `duel_lab` against `000C8BCD` with a summon clock started at the beginning of the duel. Arm a is the current controller, arm b is the summon wait (the lab below used `SUMMON_WAIT` + `CASTER_FIRST`, as OUTLAST was not built). Compare HP lost by 45 s and deaths before 45 s.

## Lab: summoning Caitiff (2026-12-22)

Setup:

- `tools/duel_survival.py ccsum1_{0..3}_{a,b} caitiff_mage`, build 323, node `kvatch_pregate_steel_clean_t00060`.
- Launcher: `scratchpad/kvatch/lab_summon.ps1`.
- Arm a has the group 13 env. Arm b adds `VIBQA_DUEL_SUMMON_WAIT=1` and `VIBQA_DUEL_CASTER_FIRST=1`.
- Flags were checked in each `survival.json` `duel_env`.

At this player level the lab Caitiff summoned **Scamps** (`000C8924`, 80 HP): 1–4 per rep, about 25 s apart. It never summoned a Clannfear. Below the 100 HP threshold, `summon_wait` never fired, so the lab tests **`CASTER_FIRST` only**.

| Rep | a: outcome | a: ticks on caster | b: outcome | b: ticks on caster |
| --- | --- | ---: | --- | ---: |
| 0 | timeout, caster alive, 105.5 HP left | 69% | timeout, caster alive, 167.3 HP left | 98% |
| 1 | killed, 111.3 left | 70% | killed, 98.0 left | 100% |
| 2 | killed, 137.6 left (identical runs) | 100% | killed, 137.6 left | 100% |
| 3 | **dead** (hp_low, 166.4 dealt / 192.5 lost) | 78% | killed, 25.4 left | 80% |

- Arm a: 2/4 kills, 1 death. Arm b: 3/4 kills, 0 deaths.
- Where the arms differ, b kept the caster as its target: reps 0 and 1 went from about 70% of ticks to 98–100%.
- Four reps per arm are not a verdict (AGENTS §3). The direction is positive, and b had no death.
- The `survival.json` HP for a dead rep reads 176 (last sample before the death). Use `duel_trace` `dealt_lost` for that rep.
- Group 18 encountered a live Clannfear in [c64](doors.md). The summon already had sight at the door. The protected wait never started. The lab has yet to exercise this case.

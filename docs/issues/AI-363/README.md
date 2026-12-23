# AI-363: A kite that cannot cross walks back into the pack, and a kite in contact sheds nobody

**Domain:** AI Play / combat tactics (`src/vibqa/play/duel.py` kite, door hold)
**Status:** OPEN. Fix in working tree (`VIBQA_DUEL_VETO_HOLD`, `VIBQA_DUEL_KITE_FUTILE`, tests); live check in group 15 (`consistent_15`, `sig_c55`–`sig_c57`).
**Found in:** group 14 (`consistent_14`, `sig_c52`–`sig_c54`), 0/3.

## Group 14 results

| Session | End | Model turns | Kills | Killer | Cause |
|---|---|---:|---:|---|---|
| `sig_c52` | dead | 42 | 7 | Scamp `FF00209B` (Blood Feast) | First duel timed out at 176 → 80 (Scamp 80 → 59.7). The model reattacked at 80 HP (archetype "reattack after timeouts") and died. |
| `sig_c53` | dead | 68 | 9 | Caitiffs `FF0020A6` + `FF0020A5`, summoned Scamp `FF0020BD` (Rending Halls) | Part A below. |
| `sig_c54` | dead | 47 | 6 | Scamp `FF00209B` (Blood Feast) | Part B below. |

`SUMMON_WAIT`, `CASTER_FIRST` and `RETURN_ATTACKER` ([AI-361](../AI-361/README.md), [AI-362](../AI-362/README.md)) were on. None fired: no `summon` tick in any trace, and no attacker-route event.

Scamp `209B` record: killed in c36, c38, c50 (kited first) and c53 (kited first from near the entry). It killed us in c30, c47, c52 and c54.

## Part A: a vetoed crossing, then back into four Caitiffs (`sig_c53`)

At model turn 68 the knight attacked Caitiff `20A6` at 176/176 near `[1002, 1276]` in Rending Halls (`0001D0C7`). Duel trace, seq 4132–4489:

1. **4132–4190, kite.** It led `20A6` about 1,480 back to door `0001D118` ("Door to The Blood Feast") and lost the Caitiff's sight. Health stayed at 176. ![at the door](c53_t4152.png)
2. **4190, crossing vetoed.** `escape()` returned `escape_aborted` (second alert: Caitiffs `20AA`, `20A5` and `20AD` were alert 1,300–1,600 off, inside `QUIET_RADIUS` 2,000). The veto calls `_mark_door_hold`, but only a new duel reads that mark. The running duel set a plain tether at the door mouth.
3. **4195, back down the corridor.** `20AA` saw us from 1,152 (`hunted`), so the plain tether lapsed. Hide found no route (`HIDE_TRAIL=0`), and `close_in` walked about 1,000 back down the corridor. ![walking back](c53_t4157.png)
4. **4204–4489.** It fought at the end of the corridor with four Caitiffs and a summoned Scamp `20BD` in sight ([frame](c53_t4195.png)). It dealt 98.5 and lost 181.4 (176 → 0). About 120 HP was lost with no foe in blade reach, most likely to spells.

`sig_bait7b` died the same way ("it hovered at 1640 by its kin, and the duel went back in to them").

**Fix (`VIBQA_DUEL_VETO_HOLD=1`, default off).** After a vetoed kite crossing, the running duel takes the door hold at once, using the existing `DOOR_HOLD` / door-cover code. A caster in sight no longer draws us out. If the hold runs out (`DOOR_HOLD_FRAMES`) with nobody in reach, the duel ends `held_door` with the door and a hint: go through the door to leave them, or wait out of their sight for one to come alone. `kite.veto_hold` is recorded.

## Part B: a kite in contact that separated nobody (`sig_c54`)

At model turn 47, Scamp `209B` met the knight at `[943, −97]` in the Blood Feast (`0001D0C8`). The duel (seq 3407–4344) dealt 57.9 and lost 246.6 in 66 s, with only 4 strikes:

| Kind | Ticks | HP lost | HP dealt |
|---|---:|---:|---:|
| swing_follow (11 heal casts, 4 strikes) | 308 | 126.6 | 51.9 |
| kite | 442 | 89.4 | 0 |
| others | 184 | 30.6 | 6.0 |

- **The kite.** It planned once (end `entry`, door `0001D0E3`). `209B` was in contact for 288 of the 442 kite ticks and took 69.4 HP. Scamp `209C` followed 550–980 behind for the whole kite, in sight, so nobody was shed. The trail back was 2,106 long against a pathgrid route of 1,951, so a shortcut gains little; the problem is that the kite went on although it separated nothing.
- **The heals.** Each cast healed +7 and tied the knight up for about 20 ticks while `209B` followed in from 260–290 (`MEND_CLOSING` stops only within reach + 100). Net change per cast: −3 to −21. Across all `sig_c*` / `sig_p*` duels, a heal with the opponent 200–300 off nets +0.2 to +0.4 (n ≈ 700). In recoil under 200 it nets +3.3 (n 281), and beyond 500 it nets +4 to +6.
- **Baseline cost in contact,** per 100 ticks across `sig_c*`: kiting 36.9, swing_follow 20.1.

**Fix (`VIBQA_DUEL_KITE_FUTILE=1`, default off).** After `KITE_FUTILE_FRAMES` (4 s) in contact, if the nearest other foe is not at least `KITE_SHED_GAIN` (300) further back than when contact began, the kite stops and the knight fights the foe on it. `kite.futile` and `kite.contact` are recorded.

## Archetype change for group 15 (`sig_c52`)

"reattack after timeouts" became "after a timeout, heal above 60% health before reattacking".

## Tests

- `test_a_vetoed_crossing_holds_the_door_instead_of_walking_back_in[on/off]`: on → `door_hold`, then `held_door`; off → it leaves the door.
- `test_a_kite_in_contact_that_sheds_nobody_turns_to_fight[on/off]`: on → the kite stops after 4 s of contact with the other still 1,237 off; off → it backs off throughout.
- Full suite: 3,229 passed. `ruff check src tests`: clean.

## Group 15

`consistent_15` = group 14 + `VETO_HOLD` + `KITE_FUTILE` + the archetype change. Hash `cd0d91c482d0…`, 126 files; the snapshot equals the working tree. Sessions `sig_c55`–`sig_c57`.

| Session | End | Model turns | Kills | Notes |
|---|---|---:|---:|---|
| `sig_c57` | **gate closed** (log turn 9882) | 170 | 22 | Verdict `unverified` only for "assisted run", as for c36 and c38. No human turns, no forced stop. |
| `sig_c55` | dead | 95 | 13 | Solo Scamp `20C1` in 85E4F: 48.5 dealt for 244.2 lost; all 6 recoil windows below half health went to a heal (part C). |
| `sig_c56` | dead | 284 | 22 | At the stone at turn 252, refused over exterior Scamp `FF00205C` ([AI-362](../AI-362/README.md)). Went back outside, and in exterior `2109C` Scamps `2074` and `206E` (both casting) caught it 2v1: 171 → 0. |

What the new flags did in `sig_c57`:

- **`KITE_FUTILE` fired 4 times, and all 4 ended in kills.**
  - t65: Caitiff `209F`, 176 → 96.6.
  - t85: Scamp `20B6` at 26.5 HP with no heal or potion, 26.5 → 26.3.
  - t133: Caitiff `20B8`, 176 → 45.
  - t159: Caitiff `20D6`, 176 → 34.
- **`VETO_HOLD` fired twice.**
  - t141: Caitiff `2098`, door `0001D4F0`, killed, 170.6 → 114.
  - t78: Scamp `20B5`, door `00085FA0`, killed but 176 → 36.5. The hold lasted only 3 ticks (seq 5801–5803). Then hide, close_in and chase walked in, and both Scamps were on the knight from seq ~6034. The model then retreated through door `00085FA1` on its own and won the next fight (t85).
- **Follow-up fix (after the group 15 freeze, so it goes to group 16).** The hold needed two foes "on our floor" (within `DOOR_HOLD_DZ` 150). `20B5` was 105–119 above us, and the second Scamp was most likely just over the limit. A vetoed door is now held while the foe we lead stays far (`veto_door and ground_far`).
  - Test: `test_a_vetoed_door_is_held_with_the_second_foe_on_another_floor`. Its "on" case fails without the change.
  - Suite: 3,231 passed.

## Part C: recoil windows spent on heals (`sig_c55`)

Scamp `20C1` (`0002D802`, 80 HP) fought the knight alone in 85E4F, with no other foe within 600, from 176 HP to death. It dealt 48.5 and lost 244.2 over 3,871 frames, with 8 strikes (4 landed) and 11 heals of +7. In that duel, **all 6 recoil windows below half health went to a heal and none to a strike**. `MEND_URGENT` gives a window below half health to the heal first. The Scamp ended at 31.5, just above the `FINISH_FIRST` threshold (max(30, 3 × per_strike)), and per_strike counts misses.

Across 214 solo Scamp duels in `sig_c*`:

| Group | n | Dealt | Lost | Heals | Windows | Windows healed |
|---|---:|---:|---:|---:|---:|---:|
| Killed | 139 | 75.7 | 74.6 | 2.3 | 2.3 | 0.1 |
| Cheapest half of kills | 69 | | 41.5 | 1.0 | 1.8 | 0.0 |
| Costliest half of kills | 70 | | 107.3 | 3.6 | 2.7 | 0.2 |
| Worst losses (c09 `20AA`, c17 `2138`, c35 `20D7`, c55 `20C1`) | 4 | | 189–244 | 11–22 | | 3–7 |

First response to a window across a whole session: c55 healed 14 of 49, c57 7 of 101, c38 2 of 90, c36 0 of 70.

**Fix (`VIBQA_DUEL_MEND_RACE=1`, default off; after the group 15 freeze).** Below half health a window goes to the strike, not the heal, when this duel has cost more per window than a heal gives back (`lost_total / windows > HEAL_PER`, after `MEND_RACE_MIN` = 2 windows). Above `MEND_DIRE` only. `race_struck` is recorded.

- Tests: `test_a_window_goes_to_the_blow_when_heals_cannot_keep_up[on/off]` (on: strike, off: heal) and `test_a_window_still_goes_to_the_heal_while_heals_keep_up` (the sig_p13 lesson).
- Suite: 3,234 passed.

## Exterior Scamp `FF00205C`

| Sessions | Fought `205C` | Killed it | Result |
|---|---|---|---|
| c30–c33 | yes | yes | c33 closed the gate |
| c36, c38 | no | — | both closed the gate |
| c49–c56 | yes | no (timeouts, 75.6 / 94.4 at 602 ticks) | c50 and c56 refused at the stone ([AI-362](../AI-362/README.md)) |
| c57 | yes, twice | no | no refusal, so it never reached the attacker ledger in c57 |

## Group 16

`consistent_16` = group 15 + `MEND_RACE` + the VETO_HOLD floor tweak. Sessions `sig_c58`–`sig_c60`.

### Group 16 results

| Session | End | Model turns | Kills | Notes |
|---|---|---:|---:|---|
| `sig_c58` | **gate closed** (log turn 16172) | 313 | 28 | Verdict `unverified` only for "assisted run". No human turns, no forced stop. **First run to recover from the [AI-362](../AI-362/README.md) refusal.** Refused at the stone at turn 190 over `205C`. It went back out (turns 216–267) and killed the Scamps that killed c56 (`206F` t222, `206E` t227, `2074` t230), then `2072` (t239), each alone at full health, healing or recovering magicka between fights. It killed `205C` at t245 when it came alone (176 → 176), then returned and took the stone at turn 312. `MEND_RACE` fired in 3 duels; `KITE_FUTILE` once (killed). |
| `sig_c59` | dead | 8 | 3 | At turn 2 the model chose `move` along the entrance path, unlike every other run (survey or activate). The opening became one duel against Scamp `2039`, Stunted Scamp `2037`, Clannfear Runt `203E` and `203A`. That duel killed 3 of them, then timed out at 176 → 15.6 with `2039` at 29 (179.1 dealt, 209.4 lost; `MEND_RACE` fired 10 times, with 7 heals). Following the archetype ("heal above 60% health before reattacking"), the model then **retreated at 16 HP from the Scamp in contact** and died at turn 8 (`hp_drop`). |
| `sig_c60` | **gate closed** (log turn 11631) | 177 | 22 | Verdict `unverified` only for "assisted run". No human turns, no forced stop. `VETO_HOLD` at t131 (Caitiff `20C0`, 150 → 139) and t132 (Caitiff `2092`, 139 → 19.9, with `MEND_RACE` firing 11 times); both killed. The model then healed to 55 and recovered before going on. `KITE_FUTILE` at t152 (`2093`, 176 → 109) and t163 (`20D8` in 1D4D5, 165 → 118); both killed. |

- **The opening is nearly deterministic.** c49–c58 and c60 all killed `2039` first, losing exactly 85.5 or 110.5. `MEND_RACE` did not fire in c58's or c60's first duel.
- **c59's death has two candidate causes, not separable from one run.** Either `MEND_RACE` in a crowded fight, or the archetype change, which makes the model walk away from a fast foe at 29 HP instead of finishing it. A retreat from a Scamp in contact at low health is already known to fail (`CORNERED`).

**Group 16: 2/3 gates closed (c58, c60).** Progression: group 13 0/3, group 14 0/3, group 15 1/3, group 16 2/3.

## Group 17

`consistent_17` (hash `485a9ed59a47`) repeats `consistent_16` exactly: same code, env, archetype and command. It measures how consistent group 16's 2/3 was. Sessions `sig_c61`–`sig_c63`.

### Group 17 results

| Session | End | Model turns | Kills | Notes |
|---|---|---:|---:|---|
| `sig_c61` | dead (exterior `21072`) | 54 | 7 | Turn 35: a long duel in 1D0C8 with Caitiff `2090` (84 → 53, us 166 → 102) ended `stuck`. Carry capacity fell 275 → 175 at turn 36 and came back at turn 42 (a timed drain; no other `sig_*` run shows one), so 184.75 carried left it over-encumbered. Turns 36–40 went to dropping arrows. Turn 41: it re-engaged `2090` at 106 (above the archetype's 60%) and had it at 17/84 by 91 HP. Then Scamp `208E` joined, and **the duel swapped to the full Scamp three times** (seq 3506, 3518; Part D). `2090` died 130 ticks later, at 91 → 28 (`MEND_RACE` 2 windows). It retreated from `208E` (60/80) and took the exit at turn 45. Outside, `208E` followed: wait and heal were refused as `unsafe`, then two plain `move forward` turns, a retreat (`retreat_failing`), and death at turn 53. |
| `sig_c62` | **gate closed** (log turn 10643) | 183 | 25 | Verdict `unverified` only for "assisted run". No human turns, no forced stop. Lowest duel-trace health 25.6 (t78, a full Scamp engaged at 83.9 and killed). `VETO_HOLD` 2 (one `held_door`), `KITE_FUTILE` 3, `MEND_RACE` 0. It healed or recovered magicka between most fights. |
| `sig_c63` | dead (Corridors of Dark Salvation `85E4F`) | 90 | 13 | Reached 85E4F at turn 75 at full health. Turn 78: the kite's escape walked about 2400 and one floor down to door `00085FA0`, the crossing was vetoed and `VETO_HOLD` held the door for all 600 frames while Scamp `20A3` cast from 800–1000, 119 above: 176 → 137, 0 swings, 0 dealt, no cover found (Part E). Turn 80: it killed `20A3` alone, 137 → 54 (`MEND_RACE` 10). Turns 81–88: it went back and forth through doors 85FA0/1D581 with Scamp `20A4` following. Both waits were refused as unsafe (pursuit pending; `20A4` came through two turns later), and both heals were single +7 casts (`partial`). Turn 89: it attacked full `20A4` at 68 (39%; the archetype says 60%) and died with `20A4` at 14.9/80. A solo Scamp kill costs a mean 74.6 health (n = 139: cheap half 41.5, costly half 107.3). |

**Group 17: 1/3 gates closed (c62).** Groups 16 and 17 together, on identical code: **3/6** (c58, c60, c62).

Lowest health below is the duel-trace minimum, not the per-turn sample. The per-turn samples miss lows reached inside a fight: c62 t78 started at 83.9 against a full Scamp, fell to 25.6 and won.

| Session | Result | Lowest health (trace) | Fresh-foe duels started below 170 |
|---|---|---:|---|
| c58 | closed | 18.4 | t19 80 → 38 (kill) |
| c60 | closed | 5.4 | t7 150 → 96 (kill) |
| c62 | closed | 25.6 | t7 150 → 96 (kill); t78 from 83.9 (kill, per Codex in [c61.md](c61.md)) |
| c59 | dead t8 | 14.3 | none: the fatal opening started at 176 (Part D) |
| c61 | dead t53 | 3.9 | t41 106 → 28 (kill, died after) |
| c63 | dead t90 | 4.6 | t89 68 → 0 |

The winners also came close to death, and they also won fights started below full health. Starting health alone does not separate the outcomes. Codex's count across 44 sessions: of 8 attacks on a full Scamp started below 110 health, 4 killed it, 1 timed out and 3 died ([c61.md](c61.md)). Codex recommends keeping the tactical attack available, not a hard floor.

## Part D: a near-dead foe dropped for a fresh one (`sig_c61`, `sig_c59`)

`_pick_opponent` keeps a foe at or under 30% health as the target only while it is within `reach.ours + 60`. Caitiffs step back after each recoil. At c61 seq 3506, `2090` (17/84) was at 218, 7 past the window, so the pressing Scamp `208E` (80/80, swinging from 181) took the target.

Across every `sig_*` duel trace there are **36 such swaps** (the weak foe alive and under 300 away, the new target above 60%). From the swap to the end of the duel they cost a median 33 health:

| Session / seq | Weak foe (hp, d) | Swapped to (hp, d) | Lost after | Duel end |
|---|---|---|---:|---|
| `sig_c59` 471 | `203E` 12, 180 | `2037` 40, 178 | 134 | timeout (then dead) |
| `sig_c08` 395 | `2037` 11, 183 | `2039` 71, 67 | 85 | hp_low |
| `sig_bait10a` 450 | `208E` 21, 216 | `2090` 74, 130 | 79 | hp_low |
| `sig_kite12a` 746 | `208F` 24, 193 | `208D` 80, 65 | 77 | killed |
| `sig_c57` 9102 | `20D5` 25, 139 | `20D6` 64, 129 | 76 | killed |
| `sig_c61` 3506 | `2090` 17, 218 | `208E` 80, 181 | 50 | killed `2090` |

The c59 opening, the first fatal duel of group 16, also had this swap. That is a third candidate cause for c59 besides `MEND_RACE` and the archetype.

**Fix (`VIBQA_DUEL_FINISH_WEAK=1`, default off; after the group 17 freeze).** The foe already engaged stays the target while it is at or under 30% health and within `FINISH_WEAK_R` = 300. It applies only to the current target, so a new weak foe still needs `reach.ours + 60`.

- Test: `test_a_backed_off_weak_foe_stays_the_target_over_a_fresh_one_pressing_in` (flag off: the c61 swap; flag on: held; at 420 the presser wins again).
- Suite: 3,245 passed.

## Part E: a door hold in a caster's sight with no cover (`sig_c63`)

A door hold waits for foes to come down the passage to us. A Scamp casts from where it stands. At c63 seq 5890–5989, `20A3` cast from 800–1000, 119 above, for the full `DOOR_HOLD_FRAMES`. The cover step (`DOOR_COVER_R`) is meant for this, but `door_covers` is 0 in **all 17 door holds** across `sig_*`. Replayed offline at c63 turn 79 (`cover_replay.py`): `navguide.cover_candidates` finds 0 nodes in the 83-node 85E4F grid. Its pathgrid-detour test finds no hidden node near this door.

![c63 holding door 00085FA0 in the open corridor; Scamp 20A3 casting from far down it](c63_t5930_hold_pelted.png)

*c63 t5930: the hold in the open corridor, with Scamp `20A3` casting from far down it.*

![c63 last duel: health nearly gone, Scamp 20A4 in melee](c63_t6620_last_duel.png)

*c63 t6620: turn 89, health nearly gone, with full Scamp `20A4` engaged at 39%.*

Few holds were shot at: 2 of 17 hold windows cost 20 or more (`sig_bait5a` 28, `sig_c63` 39). Most cost 0.

**Fix (`VIBQA_DUEL_HOLD_PELTED=1`, default off; after the group 17 freeze).** A hold ends once it has cost `HOLD_PELT_LOSS` = 15 with nobody in reach and no cover route. A vetoed hold then returns `held_door` with `pelted` and a hint to break their sight. `hold_pelted` is recorded on every duel result.

- Test: `test_a_door_hold_under_fire_with_no_cover_ends_early[on/off]` (off: the full hold and the old hint).
- Suite: 3,250 passed.

## Group 18

`consistent_18` (hash `65008cc297a4`) = `consistent_17` + `FINISH_WEAK` (Part D) + `HOLD_PELTED` (Part E) + Codex's post-group-17 care and situation guidance ([c61.md](c61.md)) + Codex's prompt wording, appended to the archetype: "Heal before advancing into a fresh fight when clear. During door pursuit, try healing before waiting. If pressed with no safe exit, defend and punish openings." Sessions `sig_c64`–`sig_c66`. Four changes at once: three runs measure the combination against the 3/6 baseline, not any single change.

### Group 18 results

| Session | End | Model turns | Kills | Notes |
|---|---|---:|---:|---|
| `sig_c64` | dead (1D0C8, upper Blood Feast) | 118 | 15 | Had the Sigil Keep Key and opened the Citadel Hall door (t107). Turn 117: the model attacked summoner Caitiff `2094` at 769, but the duel fought its summoned **Clannfear `20C0`** (166.8 HP, blows of 20–29; ours about 11). `CASTER_FIRST` needs the caster within 400 and it was at 950; `SUMMON_WAIT` needs the summon not on us. 153 → 94 with the Clannfear at 145.4, then the caster came in and both took us 94 → 10 (`lost`). Turn 118: the Clannfear finished us. Dead 27.4 s after the Clannfear was first seen, **17.6 s before it would have expired** (45 s): the third such death after c31 and c49 ([AI-361](../AI-361/README.md)), whose OUTLAST proposal is not built. |
| `sig_c65` | dead (1D0C8) | 49 | 6 | Turn 46: `VETO_HOLD` at the entry, nobody came (`held_door`, 176 → 176). Turn 48: a `wait` in cover, 176 → 153. Turn 49: it fought Caitiff `2093` from 153 and had it at **6.8/84 by 59.5 HP, Scamp `2092` still 930 off**. For the next 250 ticks no blow landed (Part F). `2092` arrived at seq ~3510 and killed us at seq 3712, `2093` at 2.7. |
| `sig_c66` | dead (Sigillum Sanguis `1D4D5`) | 152 | 21 | The furthest of group 18: it had the key, opened Sigillum Sanguis at full health (t147–148), and died on its ramps. Turn 152: summoner Caitiff `20CB` came down at it. Its summoned Scamp `20D5` (80 HP, under `SUMMON_WAIT_HP`, so neither `SUMMON_WAIT` nor `SUMMON_SHED` applies) joined at seq 9038 and Caitiff `20CA` woke at seq 9178. Most of the duel was kiting in contact on the ramps (`fdz` −98 to +201), 123.9 → 32.5, with `20CB` brought to 19.7 and then 10.1/74. Dead with all three alive. |

**Group 18: 0/3.** None of the deaths came from the group 18 changes. `HOLD_PELTED` fired once (c64 t46, ended after 18 lost; c64 lived 72 more turns). `FINISH_WEAK` held a weak target 13, 6 and 3 ticks, and none of those ties to a death. Three different causes:

| Session | Death | Fix after the group 18 freeze |
|---|---|---|
| c64 | a summoned Clannfear on us, its caster 950 off | `SUMMON_SHED` (Part G) |
| c65 | a foe one blow from death left standing for 250 ticks | `LAST_LANDED`, `GUARD_HYST` (Part F) |
| c66 | summoner, its summoned Scamp and a second Caitiff on the Sigillum Sanguis ramps | none yet |

Groups 16–18, nine runs: 3 gates closed. c64 and c66 reached the last tower.

## Part F: a foe one blow from death, guarded for 250 ticks (`sig_c65`)

**[Recorded c65 replay](c65-replay.md)** · The first candidate implementation produced no new strike on the recorded inputs. The Caitiff stayed at 6.8 HP for 193 decisions. The finisher counted the first part of each power attack, and the blocking history prevented the longer guard from turning into a power attack.

![c65 at seq ~3600: Caitiff 2093 at 6.8 health in front of a raised shield, Scamp 2092 at the right edge](c65_t3600_dither.png)

*c65 frame t3600: Caitiff `2093` (6.8/84) in front of our raised shield, our health low, Scamp `2092` coming in at the right.*

Two separate gates kept the sword still.

1. **The last-hit line was too low.** `last_one` is `fhp <= max(LAST_HP, LAST_SHARE × per_strike)`. `per_strike` averages every strike on the kind, misses and weak bashes included: for the Caitiff ledger it was 205.5 / 31 = 6.6, so the line was 3.3. Each of the five blows that landed in this duel took 9.6–10.8. 6.8 was one blow, but `last_hit` (which ignores what the foe is doing) never fired.
2. **Guard and close-in flipped every tick.** Our reach was 162, so the engage line (`reach.ours - ENGAGE_SLACK`) was 142. `2093` hovered at 139–145. A tick past the line sent `close_in`, which zeroes `idle_frames`; the next tick inside it sent `guard`. A power attack needs 8 idle frames, two guard ticks at `TICK` = 4, and a bash 40, so neither came. Across `sig_*` there are **2,619 such in-reach flips**, and 29 sessions have a streak of 10 or more. The c-run opening against Scamp `2039` (seq ~1045) is among them in most runs.

**Fixes (default off; after the group 18 freeze).**

- `VIBQA_DUEL_LAST_LANDED=1`. A foe is also `last_one` once its health is at most `LANDED_SHARE` = 0.8 of the smallest of our last `LANDED_N` = 4 landed blows on its kind in this duel (two or more seen). The check is `_finishable`. Test: `test_a_foe_under_one_landed_blow_is_finishable` (the c65 ledger and blows; off: 3.3 line; on: finishable; one blow is not a measure; 9.0 over the 8.2 line is not).
- `VIBQA_DUEL_GUARD_HYST=1`. Once guarding a foe, `close_in` takes over again only when the foe moves `GUARD_HYST_D` = 20 past the engage line, so at `reach.ours` itself. Test: `test_a_foe_hovering_on_the_engage_line_is_guarded_into_a_power_blow[on/off]`. On a foe hovering ±3 about the line, both arms open with three exploratory lunges; then off flips guard/close-in with no power or bash, and on throws a power blow every second tick.
- Suite: 3,253 passed.

## Part G: shedding a summon through a door (`sig_c64`)

`sig_c64` is the third death to a summoned Clannfear, after c31 and c49 ([AI-361](../AI-361/README.md)). It died 17.6 s before the summon's 45 s were up. AI-361's OUTLAST was never built, and its own data shows that blocking does not hold a Clannfear off.

**Summons can follow through load doors.** The [physical crossing audit](../AI-361/doors.md#group-19-replay-and-crossing-audit) found 11 transitions with a live summon within 1,500 units in the pre-group-19 `sig_*` logs. All were summoned Scamps. Five close crossings (421–825 units) had no sighting on the far side. The same individual summons reappeared after two longer-distance pulls, [c32](../AI-361/c32_t6689.png) and [c33](../AI-361/c33_t8650.png), through the exact door selected by the c64 replay. Both appeared within five seconds, only 30 and 5 frames after the first Caitiff. Clannfear pursuit remains unverified.

**Group 19 experiment (`VIBQA_DUEL_SUMMON_SHED=1`, default off).** With at least 8 seconds left, a summon of at least 100 HP within its reach plus 300 units triggers one escape attempt per duel. The planner prefers the entry door, then an available exit within 1,200 units. Replaying [c64 at turn 7690](../AI-361/c64_t7548.png) selected `0001D4F0`, then 90 units away. The earlier 419-unit measurement at the start of model turn 117 was to a different door.

The crossing bypasses the second-hostile veto. The controller starts a duel on first contact, so the first follower may soon have company. If none is detected during the 15-second watch, the frozen `kited_away` hint incorrectly guarantees the summon cannot follow and uses a clock estimate from before the crossing. Treat separation as provisional.

- Tests: `test_a_strong_summon_on_us_is_shed_through_a_door[on/off]`; `test_no_shed_for_a_summon_about_to_go_weak_far_or_without_a_door[nearly_gone/weak/far/no_door]`; `test_a_failed_shed_crossing_fights_on_here`.
- Suite: 3,260 passed.

## Group 19

`consistent_19` (hash `ec40c5cddbaf`) = `consistent_18` + `LAST_LANDED`, `GUARD_HYST` (Part F) + `SUMMON_SHED` (Part G). Sessions `sig_c67`–`sig_c69`.

### Group 19 results

| Session | End | Model turns | Kills | Notes |
|---|---|---:|---:|---|
| `sig_c67` | dead (85E4F, after a fall in 1D0C8) | 138 | 15 | Had the key. Turn 128: `travel` stopped on `hostile_near` 1,292 from the tower door, on the upper ring. Turn 129: attacked Caitiff `2092`; while fighting `2093` a `power` and its `swing_follow` held forward beside the lip (seq 7991–7994, z 4299). It **fell down the central shaft** to z 2463: 123.7 → 67.2 on landing, later 23.3, and the turn ended at 9.3 (Part H). Healed in part, then Caitiff `2093` came down and killed it at t138. |
| `sig_c68` | dead (1D0C8, upper ring) | 146 | 15 | Had the key. Turn 145: `travel` walked 840 out from the tower door before `hostile_near`. Turn 146: a **2v1 against Scamp `208E` and Caitiff `208F` for 205 of 499 ticks**. The kite back to the entry never reached it (1,465 frames, `door_waited` 0, then `KITE_FUTILE`). 176 → 0, dealt 123.3 for 172.6. `208E` sat at **2.5 HP in reach for 23 ticks** while we were at 12.1, dire and with no heal castable; no last hit (Part I). |
| `sig_c69` | dead (Sigillum Sanguis `1D4D5`) | 154 | 20 | Past the ring with the key. Killed summoned Scamp `20ED` (176 → 158). Turn 154: attacked summoner Caitiff `20EA` with Dremora `20E9` (base `47389`) 463 off. Crowded for 514 of 607 ticks, 3+ for 164, and two more summoned Scamps (`20F8`, `20FA`). 158 → 0, dealt 75.4 for 191.7; `20EA` left at 11. Frame t10100 shows **"You are over-encumbered"** mid-fight (Part J). |

**Group 19: 0/3.** Two of the three died with the key on the upper Blood Feast ring, as c64 did in group 18. Groups 16–19, twelve runs: 3 gates closed.

![c67 t7945: looking up from the floor below the ring at a Caitiff after the fall](c67_t7945_shaft_fall.png)

*c67 frame t7945 (about seq 8001): after the fall, looking up at Caitiff `2093` on the ring above.*

**The upper ring decides most carrying runs.** Upper-ring duels in successful runs, one foe at a time, cost 50–70 HP (c60 `2093` 176 → 109; c62 `2093` → 118, `2094` → 126). With the pair together they cost 120–172 (c58 → 53.7, c66 → 58.4, c68 → 0). c62 split them by attacking from the tower door: `VETO_HOLD` held the door, nobody came, and it fought each later alone. c67 and c68 first walked 840–1,292 into the ring on `travel` and were caught between them.

**A crossing at the ring cannot happen.** Every kite-door crossing in c28–c69 ended `escape_aborted`. `engagement.safe_to_cross` refuses while any other hostile is within `QUIET_RADIUS` = 2,000. `_fallback` also skips any door whose destination is this cell, which the ring's entry (the same-cell portal `000C6C2F`) is. On the ring the kite can only hold that door or fight. Codex's call; noted here as the reason "retreat through the door until one follows" does not run on the ring.

## Part H: a blow that stepped into the shaft (`sig_c67`)

`navguide.crosses_shaft` (cell 1D0C8, z ≥ 4100, any segment passing within 620 of the center) guarded only `close_in` and the chase. A blow holds forward too: `swing_follow` (`hold("forward")` while the foe is just past reach), `power`, `punish`, `last_hit` and `lunge`. The pathgrid ledge probe (`_ledges`, 120 ahead) saw ground on two of the three ticks before the fall.

**Fix (default off; after the group 19 freeze, in group 20): `VIBQA_DUEL_SHAFT_GUARD=1`.** Every move key whose `SHAFT_PROBE` = 160 step would cross the shaft is refused for the tick, forward included. The check is `_shaft_keys`, added to the `_Keys` refusal set.

- Tests: `test_shaft_keys_refuse_only_the_steps_over_the_upper_ring_shaft` (facing in, along and out; back from the lip; the floor below; another cell) and `test_a_blow_beside_the_shaft_lip_does_not_step_over_it[on/off]` (a `punish` on a foe on the lip: off holds forward, on does not).
- The duel trace now records `pxy`, `yaw` and `kr` (kite route points left): c67's fall and c68's kite could not be placed from the trace.

## Part I: the last hit barred at dire health (`sig_c68`, `sig_c65`)

`last_hit` and the last `bolt` both required `not dire` (health under `MEND_DIRE` = 0.12, 21 of 176), so the heal comes first. When the heal itself is barred (a melee threat each tick), neither happens. Across `sig_*` there are two duels with 20+ ticks of a finishable foe in reach and unstruck at dire health: **c65 `2093` (26 ticks, we died at 1.1) and c68 `208E` (23 ticks, we died with it at 2.5)**. Both were deaths. (`others_clear` never bars it in these trials: `VIBQA_DUEL_CLEAR` is off.)

**Fix (default off; in group 20): `VIBQA_DUEL_LAST_DIRE=1`.** At dire health the last hit or bolt is still taken in any tick where no heal is ready (`not mend_ready`). Test: `test_a_dire_duel_with_no_heal_ready_still_takes_the_last_hit[on/off]` (off: `close_in`; on: `last_hit`).

## Part J: Drain Strength with arrows in the pack (`sig_c69`, `sig_c61`)

![c69 t10100: "You are over-encumbered." while facing Caitiff 20EA in Sigillum Sanguis](c69_t10100_overencumbered.png)

*c69 frame t10100 (about seq 10154): "You are over-encumbered." in the summoner fight.*

- The start save carries 171.75 of 275.
- Dremora Scout `3478`'s hits add **Dremora Field Arrows** (`000872A5`) at one weight each. The stack varied by run, including 15 in c69, 13 in c62 and 9 in c68.
- Spell `00014946` (`DRAT`, Drain Attribute) takes 20 Strength for 10 s, so capacity falls by 100. At 186.75 that is over the limit. In Oblivion an over-encumbered player cannot move: no kite, no back-step, no dodge.
- c61 t35 read capacity 175 under 184.75 and its kite ended `stuck`. c69 shows the message mid-duel.
- In c50–c69 only c61 and c69 showed live overload. c66 remained mobile at 181.65 of 250. The other 12 deaths showed reduced capacity only at zero HP, with no weight reading. All four wins stayed at 275.
- At 171.75 (no arrows), one drain leaves 175: still mobile, by 3.25.
- The physical observations show 450 overloaded samples in c61 and 488 in c69. The new `cap` trace field records carried weight and capacity per tick after the group 20 freeze.

See [the capacity audit and upper portal replay](precautions.md) for the two default-off experiments `VIBQA_DUEL_ARROW_RESERVE` and `VIBQA_DUEL_RING_ENTRY`. AI-343 still handles existing overload.

### Group 20

`consistent_20` (hash `ae6350ee6452`) = `consistent_19` + `SHAFT_GUARD` (Part H) + `LAST_DIRE` (Part I) + the `pxy` / `yaw` / `kr` trace fields. Sessions `sig_c70`–`sig_c72`, plus `sig_c73` (trial amended to hash `56ce18f4ad9e`, play code unchanged): `sig_c72` stopped on `driver_timeout` at model turn 106 (no model reply in 120 s), alive at 176 with the key, and counts as no verdict. Frozen before the `cap` trace field and before the `SUMMON_SHED` hint was corrected; Part G's correction stands: summons can follow through doors.

### Group 20 results

| Session | End | Model turns | Kills | Notes |
|---|---|---:|---:|---|
| `sig_c70` | stalled (1D0C8, upper ring) | 216 | 18 | Had the key, and **won the ring**: turn 174 Caitiff `2092` (176 → 113), turn 175 `2093` (healed to 176 inside it; dealt 71.1 for 86.2). But the `2093` duel drifted off the walkway onto the outer slope: radius 815–900, z 4265 → 4227, with the walkway at 4272 and nodes at radius 655–778. After the kill we slid to (−555, 553, 4188) and were wedged: in 40 turns, `move` in every direction, `jump`, `travel` and `rejoin_path` changed our position by at most 2 units (Part L). |
| `sig_c71` | dead (1D0C8, upper ring) | 130 | 17 | Had the key. Turn 125: `travel` again stopped about 870 from the tower door. Turn 126: the kite to the entry got within 174 of the door and stalled (Part K). Lone Caitiff `2095` reached us and got 0 damage in 100 ticks of kiting; then `2094` joined. 2v1 for 342 of 563 ticks, 176 → 4.5, dealt 98.9 for 192.5. `last_hit` at 4.5 HP (dire, no heal ready: `LAST_DIRE`) killed `2094`. The model then chose `evade`/`move` at 5 → 1 HP, and `2095` finished us at t129. `SHAFT_GUARD`: no fall; we stood as close as radius 623. |
| `sig_c72` | `driver_timeout` at t106 | 106 | 13 | No verdict: no model reply in 120 s, alive at 176 with the key. Replaced by `sig_c73`. |
| `sig_c73` | **goal met** (Subjacent Sigil Stone) | 222 | 21 | Turn 146: `travel` stopped on `hostile_near` 1,100 out on the ring. Turn 147: Caitiff `2092` fought **alone**; `2093` never came within 724. The kite led toward the entry (209 kite ticks; `KITE_FUTILE` ended it with the other 1,285 off). Costly, 176 → 34.6, dealt 155.0 for 162.4, at radius 654–871 (the outer slope again, no wedge). Turns 148–156: healed in place to 168 before moving on (waiting was blocked). In Sigillum Sanguis it healed to full first. Summoner `20C9` (crowded by `20C8` for 146 of 278 ticks, nearest 35): 176 → 123. Then `20C8` alone, 123 → 77.3 → healed to 176. It took about 35 turns of looking to find and take the stone. No fall; `last_hit` not needed at dire health. |

**Group 20: 1/3** (c73 closed the gate; c70 stalled wedged after winning the ring; c71 died there; c72 no verdict). Groups 16–20: **4 of 15** (c58, c60, c62, c73). What the four wins share:

- **One ring Caitiff at a time, mostly.** c60, c62 and c73 fought the upper-ring Caitiffs separately. c58 fought the pair together (crowded 244 ticks) and got through at 53.7; c66 did the same at 58.4 and died later in Sigillum.
- **A full heal before the next fight**, even when it took nine turns (c73 t148–156).
- **The summoner fight in Sigillum Sanguis survived a crowd** when it started at full health (c62 → 98, c73 → 123).

Every death and stall with the key happened on the ring: c64, c67, c68, c70 and c71.

## Part K: a kite that stood still one point short of the door (`sig_c71`)

![c71 t7312: facing the fire column at the center of the ring, the tower door's landing beyond the lip](c71_t7312_kite_stuck.png)

*c71 frame t7312 (about seq 7350): stalled, facing the door's bearing (yaw 57–59), straight at the central column.*

- The ring's tower-door pad at (−359, −359) lies at radius 508, inside the lip, on a spur into the shaft.
- From (−505, −454) the straight line to it passes radius about 593. The ledge probe refused `forward` every tick, correctly: only a path gets there.
- The kite has no stuck check (draw and lure do). It held its one remaining point (`kr` 1) and stood still from seq 7308 to 7404.
- While still kiting (move and shield only) in contact with `2095`, alone and with `2094` 1,000 off, it dealt 0 in 100 ticks. `KITE_FUTILE` did not end it, because the other foe never closed to within 300 of where it had been.
- c68's 1,465-frame kite, at a constant 997 from `208E`, looks like the same stall. It predates the `pxy` trace, so it can't be checked.

**Fix (default off; after the group 20 freeze): `VIBQA_DUEL_KITE_STUCK=1`.** A kite leg that has not moved for `DRAW_STUCK` = 40 frames ends.

- Bound for the entry, it counts as arrived: the door branch walks the rest with `go_to` and then crosses, or holds the door after the veto (the c62 pattern).
- Otherwise we fight where we stand.
- `kite.stuck` counts these.
- Tests: `test_a_kite_that_cannot_move_ends[on/off]` and `test_a_kite_stuck_short_of_the_entry_goes_on_to_the_door[on/off]`.

## Part L: wedged below the ring's outer edge (`sig_c70`)

![c70 t10511: wedged against a sloped wall below the ring walkway](c70_t10511_wedged.png)

*c70 frame t10511: the last frame, wedged against a sloped wall below the walkway.*

The `2093` duel started on the walkway (radius 713, z 4325). A `power` lunge at seq 10030–10036 carried us from radius 775 to 884 and from z 4322 to 4264. Every tick after that was off the pathgrid's walkway, on the slope toward the outer wall.

- `LEDGE_PERCH` flagged `left`, `forward` or `back` on most ticks, but z kept falling: 4265 → 4250 → 4234 → 4227 by the kill at seq 10368.
- `wait_hour` then left us at z 4188, radius 781: a crack under the walkway's outer edge.
- No legitimate input moves the player out of it.

**Fix (default off; after the group 20 freeze): `VIBQA_DUEL_RIM_GUARD=1`.** The outer bound to `SHAFT_GUARD`'s inner one, in duels only (travel and `go_to` are untouched).

- In cell 1D0C8 at z 4150–4400, a move key whose 160 step would end past radius `RIM_R` = 820 and farther out than we stand is refused.
- A step back in is always allowed.
- Tests: `test_rim_keys_keep_us_on_the_upper_ring_walkway` and `test_a_blow_at_the_walkway_edge_does_not_step_off_it[on/off]`.
- The evidence is one run, and the ring's exits outward have not been mapped. If it goes into a group, check the `pxy` trace for duels pinned at radius 820 near an exit.

### Group 21

`consistent_21` (hash `afec200ab6de`) = `consistent_20` + `KITE_STUCK` (Part K) + `RIM_GUARD` (Part L) + the `cap` trace field + the corrected `SUMMON_SHED` hint + Codex's `ARROW_RESERVE` and `RING_ENTRY` ([precautions.md](precautions.md)). Sessions `sig_c74`–`sig_c76`.

| Session | End | Model turns | Kills | Notes |
|---|---|---:|---:|---|
| `sig_c76` | dead (1D0C8, lower Blood Feast, z −184) | 54 | 7 | Turns 50 and 52: kited Scamp `2092` to door `0001D0E3` (to another cell). The crossing was vetoed for the second foe, and `VETO_HOLD` held the door; both times it ended `HOLD_PELTED`: `2092` and `2094` cast from 880+ and 535+, −13 and −11, and never came. Turn 53: the model attacked `2094` with `2092` near. 2v1 for 127 of 263 ticks, 152 → 0, dealt 72.0 for 157.6, `2094` left at 12. No drain trouble: capacity 275 every tick (`cap`). |
| `sig_c74` | **goal met**: gate closed at turn 9780, 176/176 HP | 139 | 19 | `tools.kvatch_audit`: PASS, 22/22 engaged attackers confirmed dead, min HP 64.3, one life (harness verdict `unverified`: assisted origin). 23 duels. Each of the first 21 fights (exterior through the Rending Halls and the ring) started at 176. 19 of 23 duels had no tick with a second foe within 400 of us. The kite-then-fight pattern ran on `2091`, `2090`, `209B` and `2094` (`kited`/`held_door`, then `killed`, each alone). The one real 2v1 was the last, in Sigillum: Caitiffs `20D6` and `20D7` together from seq 8588. We fought `20D6` first, 84 → 0 by seq ~8920, then `20D7` alone; HP 176 → 64.3 → 94.8 with mends. Arrows were picked up (+8 `000872A5`), but no drain overload was seen. [c74_t8649_sigillum_caitiff_pair.png](c74_t8649_sigillum_caitiff_pair.png) |
| `sig_c75` | dead (1D0C8, Blood Feast top, by the Sigillum door) | 137 | 19 | Key taken; 26 duels to Sigillum. The ring fight on `2092` was `held_door`, then `killed` alone. Entered Sigillum `1D4D5` at 176 (seq 8520). Summoned Scamp `20C6` (`000C8924`) was kited toward the entry and expired 6 route points short (`kr` 6 at seq 8674–8675; `killed` at 80/80, 1,494 off; the next duel began at the same world frame 92997). The next duel, on its Caitiff `20C3` (`00092D9A`, 1,588 off, unseen), had no route and held at `[-601,1093,-866]`. `20C3` came alone, but summoned Scamp `20CB` (seq ~8747), and `20C2` (84 HP) came from 2,052. Three were on us from seq 8814 (2v1+ for 198 of 271 ticks), 176 → 35; `20C3` and `20CB` died. At 35 HP the model took the Sigillum door out (turn 9094). `20C2` came through at 148: 16 tether ticks, mends +8.7 each, Restore Magicka drunk; `2093` joined at seq 9300. Died at 4.3 → 0. Carry weight 207.75 of capacity 275 (arrows; capacity 275 in every sample), so no drain overload. [c75_t8754_sigillum_scamp_3v1.png](c75_t8754_sigillum_scamp_3v1.png) |

**Group 21: 1 of 3** (c74). Groups 16–21: 5 of 18 (c58, c60, c62, c73, c74).

What c74 did that c75 and c76 did not:

- It never had two foes on it before Sigillum. 19 of 23 duels had no second foe within 400.
- It healed to full HP before every fight.
- Its Sigillum pair were two Caitiffs with no summons left. c75 met a summoning Caitiff and a second foe, with the fight held mid-ramp, away from the door.

## Part M: a pelted door hold that never crossed (`sig_c76`)

The first guard `2092` was a Scamp (base `0002D802`). At turn 51 the
evade walked for 20 frames before `2094` triggered `hostile_near`.
[Both sightings remained current after the second hold](../AI-362/navigation.md#persistent-last-sightings-after-the-group-21-freeze).

The hold's own hint says "Go through it to break their sight", but the planner's second-foe veto still bars the crossing. So the model's only moves were to wait in their sight or walk in.

**Fix (default off; after the group 21 freeze): `VIBQA_DUEL_CROSS_PELTED=1`.**

- When a vetoed hold ends `HOLD_PELTED` (nobody in reach, cover not found) and the door leads to another cell (`world.door_destination`), the duel crosses once, as a chased crossing (no veto).
- It fights whoever follows alone (`_kite_cross`), or ends `kited_away`.
- A same-cell portal never qualifies: no foe has yet been seen following down the ring's portal.
- Test: `test_a_pelted_door_hold_crosses_to_break_their_sight[other_cell/off/same_cell]`.

## Part N: a stale draw route (`sig_c51`)

Reported by Codex from the c51 trace.

- seq 297: lead `2036` was in melee at 208 and second `2039` was at 1,193. A 2-point draw route was queued.
- seq 297–349: the route stayed queued (trace `draw[0] = 2`), but `swing_follow` and `mend` ran ahead of it in the branch order. It was walked only at seq 320–328.
  - During that walk the lead stayed 295–324 away. It did not follow.
  - The second closed from 662 to 454.
- The route was cleared only by "no second", "lead beyond 400" or "lead nearly dead". None of these happened.
- By seq 351 both foes were on us: `2036` at 96 and `2039` at 175. The duel ended `hp_low`.

**Fix (default off): `VIBQA_DUEL_DRAW_FRESH=1`.**

- A queued route that has not been walked for `DRAW_STALE` (120 frames) is dropped and re-planned from where we stand.
- A route whose next point is nearer a second foe than to us is dropped, and a new route is barred for `DRAW_RETRY`. Backing off along it would take us toward the other foe.
  - The same check refuses a fresh route.
- Tests:
  - `test_a_draw_route_toward_the_second_foe_is_refused[on/off]`
  - `test_an_unwalked_draw_route_goes_stale_and_is_planned_again[on/off]`
  - `test_draw_into_second_compares_the_next_point_with_each_second_foe`
  - `test_a_queued_draw_checks_the_next_point_once_one_is_reached[3 cases]`: points already reached are pruned before the check, so the check runs on the point we walk to next. Without the reorder the flag-on case fails (it draws on).
    - This case is synthetic, from a Codex review: player at −390 on route −400/−800, second at −900. c51 never reached its first point; the seq 325 rejection is the ordinary first-point check.
- Codex's AI-360 replay reached the same rule independently: "recheck each queued point against visible pursuers ... HOLD when backtracking brings the second closer".
- [The c51 physical-step replay](../AI-360/replay.md#when-the-queued-route-turned-unsafe) recovered the positions. At 320 the player was closer to the first point (308 vs 371). The Runt first became closer at 325 (273 vs 289). The age check uses controller frames, so the route was only 92 frames old at 320.

## Part O: a vetoed hold marked but not held (`sig_c57`)

Reported by Codex ([comparison.md](comparison.md)).

- At door `85FA0` the veto set `kite.veto_hold`, but the tether binds only while a foe is on our floor (`|dz| < DOOR_HOLD_DZ`, 150).
- seq 5786–5800: both Scamps were 165–355 above or below us, so `close_in` walked seven steps first.
- The hold lasted three ticks, 5801–5803, ending when `20B6` crossed the 150 line and back.
- The `veto_hold` marker alone therefore does not show we stayed at the door.

**Fix (default off): `VIBQA_DUEL_VETO_STICKY=1`.**

- A vetoed hold stays bound to the door whatever height the foes stand at.
- It ends only on its own terms: someone in reach, a cell change, `DOOR_HOLD_FRAMES`, or `HOLD_PELTED`.
- Test: `test_a_vetoed_door_is_held_with_both_foes_off_our_floor[on/off]`. With both foes off our floor (+215 and −200), the control marks `veto_hold` and never sends `door_hold`.

## Part P: a kite cut short by an expiring summon (`sig_c75`)

- In Sigillum, the duel kited summoned Scamp `20C6` toward the entry door (`kite.end = "entry"`, 566 frames, no contact).
- The Scamp expired 6 points short of the door (Codex: `kr` 6 on the last two kite ticks; the next duel began in the same world frame, 92997, so the transition qualifies for the 10 s window), and the duel ended `killed` with the route unfinished.
- The next duel, on its Caitiff `20C3`, began with no route, so `hold` waited at the spot. That spot was where the three foes met.

**Fix (default off): `VIBQA_DUEL_KITE_CARRY=1`.**

- When a kite toward the entry ends in a kill, the rest of the route is kept (`session._kite_carry`).
- The next duel in the same cell, within `KITE_CARRY_FRAMES` (10 s of world time), walks it to the door first. Result field: `kite.carried`.
- At the door, the existing `kite_door` rules apply: cross if it is chasing, otherwise hold the door mouth.
- Tests:
  - `test_the_next_duel_walks_on_to_the_door_a_fallen_pursuer_was_kited_toward[on/off/stale/other_cell]`
  - `test_a_kite_toward_the_entry_that_ends_in_a_kill_keeps_its_route[on/off]`
- Not addressed: after the model's door escape at 35 HP, the fresh `20C2` followed straight through. Mends of +8.7 could not outpace it.

## Part Q: an arrival door lost to an idle Scamp outside (`sig_c79`)

Codex's fix; the evidence is in [c79.md](c79.md).

- In c79, the landing check had marked the exterior arrival not clear, because of idle Scamp `206F` 1,932 away. Every door lookup then returned None, even with the reciprocal door 22 units away (Group 22, c79 row).

**Fix (default off): `VIBQA_DUEL_PRESSURED_RETURN=1`** (`engagement.py`).

The arrival door is recovered only under pressure. All of these must hold:

- at least two live alert actors are within 2,000 on our level;
- we are within 110 of the reciprocal door's approach;
- the exterior sighting is at most 20 s old.

It exempts just one thing: a single explicitly non-hostile Scamp (`0002D802`) beyond 1,500 that is absent from current sight and from the attacker ledger. No other quiet, lock or pursuer check is bypassed.

The crossing veto still applies: `safe_to_cross` stays False. So the door returns the veto-hold path (`VETO_STICKY`, `HOLD_PELTED`, `CROSS_PELTED`), not a free crossing.

- Tests:
  - `test_pressured_return_recovers_door_without_permission_to_cross`
  - `test_pressured_return_stays_narrow` (15 controls)
  - Both pass in the working tree (16 selected).
- Replay with the flag on and off over c53, c58, c73, c76 and c79: only c79 changed (fallback walk 22).

## Part R: what a summoned Scamp costs, and two ideas not built

Measured over the `sig_c58`–`c79` logs, prompted by c75 and c78. Scripts: [scripts/](scripts/) (`scamp_cost.py`, `scamp_actions.py`, `scamp_recast.py`).

HP lost per 100 duel ticks with a summoning Caitiff (`00092D9A`) within 1,200:

| Its summoned Scamp (`000C8924`) | Ticks | Lost per 100 |
|---|---:|---:|
| none near | 9,079 | 17.9 |
| near, out of sight | 3,344 | 14.8 |
| 300–1,200, sees us | 4,008 | 28.6 |
| within 300 | 3,536 | 41.1 |

- All 100 summoned Scamps had 80 HP. The `SUMMON_WAIT_HP = 100` comment assumes 16 HP, so `SUMMON_WAIT` and `SUMMON_SHED` never apply to them.
- **Not built: shed the Scamp through a door.** In 4 of 5 crossings with a live summoned Scamp about 1,000 away, it came through in 3.5–4.8 s. This agrees with [AI-361 doors.md](../AI-361/doors.md).
- **Not built: back off until it expires.** With the Scamp within 300, `kite` and `draw` lost about 21 per 100, against 52 for `power` + `swing_follow` + `recover` together, but they deal no damage. When the Caitiff outlived its Scamp, another appeared within 15 s in 31 of 57 cases (median gap 2.3 s).
- Limits:
  - These are correlations; the situations in each row differ.
  - Losses are booked to the tick they land on, so a blow taken during a swing can fall under `recover`.
  - A re-summon is credited to the only Caitiff seen in the last second. Codex reproduced 31 of 57 (median 2.3 s). In 28 of the 57, that same Caitiff also showed a cast action and a magicka drop over 30 in the 60 frames before both Scamps appeared.
  - Gaps run between sightings, and several casts by one Caitiff are not independent.
- **Weak support: keeping both foes in front of the shield** (`scamp_angle.py`; both within 300, 13–22 duels per row).
  - Lost per 100 by the angle between them: 37.7 (under 45°), 48.1 (45–90°), 66.5 (90–135°), 45.0 (135–180°). It does not rise steadily.
  - Both within 60° of our facing: 41.9. One beyond 60°: 49.5. Not built on this evidence.
- **Not built: rush the Caitiff before its first summon** (Codex, `sig_c58`–`c79`: [first_summon.md](first_summon.md)).
  - 44 distinct hostile `00092D9A` in 16 sessions. All 44 summoned (43 Scamps, 1 Clannfear). None came within 180 or lost health first. The closest was c78 `20BD`: it cast at 337, and we got to 280 after the release.
  - Median distance when first hostile was 889, and the summon appeared a median 2.02 s later. The cast itself (magicka drop) came at 1.47 s, from a median 937 away. At the roughly 300 units/s noted for this armour in `duel.py`, 1.47 s covers about 440.
  - These logs contain no attempted rush, so this is a distance argument, not a tested tactic.
  - `EARLY_SUMMONER` is not a rush. It only interrupts travel for a newly alert, unseen, isolated Caitiff with a clear retreat. It changed seven stops (c58, c60, c69, c70, c71, c73, c77); all seven kited until the first summon, and all seven Caitiffs eventually died.

## Part S: a backstep off the Reapers Sprawl walkway (`sig_c80`)

- The duel was one-on-one with the Sigil Keeper `000878D5`, at z 1,997 in `00033B5E`.
- seq 6959–6976: `recover` held back for 18 ticks. We went from 67 to about 90 units off the mapped path and onto a slope.
- seq 7032–7040: a second backstep, then we slid into the shaft. We fell from z ~1,861 to −975. A first landing at z ~767 cost 154.6 → 84.8 (seq ~7070). It healed to 112.8 while sliding, and the second drop to −975 took it to 0 (seq 7118). The Keeper was still at 80.
- `_ledges` refused nothing during the first backstep. It accepts any point within `LEDGE_NEAR` (200) of the path.
- `SHAFT_GUARD` and `RIM_GUARD` only cover the upper Blood Feast ring (`0001D0C8`).

**Fix (default off, not in group 23): `VIBQA_DUEL_EDGE_GUARD=1`.**

- It applies only in Reapers Sprawl (`EDGE_CELLS`), and refuses a back or side key when all of these hold:
  - the 60-unit step ends more than 90 off the path (`EDGE_OFF`);
  - it ends farther off than where we stand;
  - a mapped floor lies 300 or more below (`EDGE_DROP`).
- Forward is not covered, because blows and chases need it.
- Replayed on c80 ([scripts/edge_guard_replay.py](scripts/edge_guard_replay.py)): it stops the backsteps at 6968–6976 and again at 7032–7040.
- Why only there: Codex replayed the unrestricted version over `sig_c58`–`c82`.
  - 91 extra refusals came with two foes within 300, and 88 of those were in the Blood Feast. 69 of the 91 left no movement at all.
  - Worst case: c69 seq 8846–52, seven kite steps with both foes 119–195 away.
- Within Reapers Sprawl it refuses 62 of 1,530 back and side decisions (4.1%), all against the Keeper and none with a second foe within 300. No diagonals were affected in that sample. By run: c80 18, c67 17, c69 and c73 9 each, c82 7, c77 2. The longest run of refusals is c67 seq 6761–74.
- Known flaw: each key is judged alone. Of 2,993 remaining diagonals, 109 had a key refused although the combined step was safe, and 12 unsafe ones were missed.
- Falls are rare: three in those runs (c67, c74, c80), and c80's was the only one that killed outright. This rule would not have stopped c67's, which was forward (Part H).
- Tests: `test_edge_keys_refuse_only_steps_off_the_path_above_a_drop` (6 cases) and `test_a_backstep_from_a_blow_does_not_leave_the_walkway[on/off/blood_feast]`.

## Part T: kiting a Caitiff away from its own Scamp (`sig_c81`)

Reported by Codex.

- Sigillum, seq 10557: Caitiff `20D2` was 246 away, in sight, with its lasting partner `20D1` dead.
- seq 10573: its new Scamp `20F4` counted as another foe, and a 21-point kite to the entry began.
- By seq 10902 we had not swung once and had lost 30. `20D2` was 876 above us at 74/74, with Scamp `20F7` in place of `20F4`.

Codex's count over `sig_c58`–`c82` ([scripts/scamp_kites.py](scripts/scamp_kites.py)), for kites from a `00092D9A` where only summons were near:

| Kite began | Kites | HP lost | Damage to the Caitiff |
|---|---:|---:|---:|
| within 400 | 5 | 222.3 | 0 |
| farther | 11 | 12.0 | 0 |

- All eight door crossings tried in these fights were vetoed.
- The longer kites are part of the wins c74, c77 and c78, so they stay.
- Fights without such a kite cost less: a mean of 76.0 HP and 40.8 s over 6 kills, against 121.0 HP and 62.2 s over 12. The samples are small and differ. Three of the six were fights after a crossing, and only two were ordinary fights from full health.

**Fix (default off, not in group 23): `VIBQA_DUEL_KITE_OWN_SUMMON=1`.**

- No kite is planned when the opponent is a summoning Caitiff within 400, in sight and on our floor, and its only company is timed summons under 100 HP.
- Once it stays to fight, it keeps fighting for the rest of that duel. A lasting foe ends that, even if the foe leaves again. It does not carry over to the next duel.
- Result field: `kite.own_summon` (ticks).
- Codex's replay of the 16 starts:
  - It stops four of the five close kites: c78 seq 5454 and 7954, c81 seq 10573, c82 seq 8108. The fifth, c72 seq 4380, was 210 above us, so it still kites.
  - All 11 longer kites are unchanged, and no c74 or c77 plan changes.
- Standing near a Scamp is itself costly (Part R), so this needs a live trial.
- Tests: `test_no_kite_from_a_close_caster_over_its_own_summon` (8 cases) `test_a_fight_with_a_caster_over_its_own_summon_stays_a_fight` (4 cases) and `test_a_lasting_foe_ends_the_stay_even_after_it_leaves` (2 cases).

### Group 22

`consistent_22` (hash `9114340a7609`) = `consistent_21` + `CROSS_PELTED` (Part M) + `DRAW_FRESH` (Part N) + `VETO_STICKY` (Part O) + `KITE_CARRY` (Part P). Sessions `sig_c77`–`sig_c79`.

- Codex's AI-362 attacker-return objective is live in this group. `VIBQA_DUEL_RETURN_ATTACKER=1` has been set since group 20, and its new code landed after the group 21 freeze.
- Four duel changes plus the attacker return make this an exploratory group, not a clean comparison with group 21.

| Session | End | Model turns | Kills | Notes |
|---|---|---:|---:|---|
| `sig_c77` | **goal met**: gate closed, 176/176 HP | 172 | 22 | `tools.kvatch_audit`: PASS, 25/25 engaged attackers confirmed dead, min HP 54.0. 27 duels; 24 had no tick with a second foe within 400. `2095` was the exception: two foes for 198 of 609 ticks, and the duel drew for 140 ticks (176 → 156). Codex audit: the second foe was summoned Scamp `20A0` (`000C8924`, 80/80 throughout). It expired at seq 4716, still 166 away, 1,155 world frames after seq 4510. This was surviving until the summon expired, not separating a permanent pair. One draw route; `DRAW_FRESH` never rejected or replanned it (maximum age 108 frames). Over the duel: 62.0 lost, 42 healed (33.7 lost and 14 healed during the 206 ticks with `20A0`). The kite-then-fight pattern ran on `208A`, `2094`, `20A9`→`208B`, `20AE` and `208C`. **Sigillum was split**: the duel kited `20D6` back down to the bottom by the entry (z −1,035; `KITE_STUCK` counted it arrived) and waited out of sight while summons `20D9`/`20DC`/`20DE` came and went. `20D6` came alone and was killed (176 → 119). After that, `20D5` was fought alone up the ramp (176 → 54.7). |
| `sig_c78` | **goal met**: gate closed, 176/176 HP | 213 | 26 | `tools.kvatch_audit`: PASS, 33/33 engaged attackers confirmed dead, min HP 24.0. 33 duels; 28 had no second foe within 400. Kite or held door, then the kill alone: `2090`, `208F`, `209A`, `20BB`, `2093`. The near-death was summoning Caitiff `2091` (`00092D9A`) at z ~519. `2091` was kited first, but then its summoned Scamps `20B1` and later `20B3` (`000C8924`) were on us with it for 355 of 459 ticks, 156 → 24.4; `2091` died (see the c78 note below). Also `2071` was started at 116, not full (116 → 25.4, alone). Sigillum: Scamp `20EE` expired; `20EB` (base `FF002046`) took 1,010 ticks, 156 of them with summons near, min 64, before the duel timed out. It was then finished alone. |
| `sig_c79` | dead (1D0C8, lower Blood Feast, at the arrival door) | 48 | 7 | Entered from the exterior through `220A0` and landed at `[0,-1479,-160]` beside reciprocal door `0001D0E3`. Kited Scamp `2083` back to the entry (`kite.end = "entry"`) and reached the door at seq 2697, but no crossing was tried: `kite.door_waited = 10` and there is no `kite.door`, so `_kite_door` returned None (see below). The duel tethered at the door mouth. `2082` (in sight) hovered at 880 and `2083` at about 1,000. `2084` came in, and the duel drew on it at the door without crossing. From seq ~2938 three were on us at the door mouth, 111 → 20. `2083` died (114.8 dealt for 176.8 lost); then `2082` `hp_low` at 13.6. The model took an exit at 10% and died. Part Q. |

**Group 22: 2 of 3** (c77, c78). Groups 16–22: 7 of 21 (c58, c60, c62, c73, c74, c77, c78).

- The three goal runs in groups 21–22 (c74, c77, c78) killed every engaged foe, with minimum HP 64.3, 54.0 and 24.0.
- In those runs, 19 of 23 (c74), 24 of 27 (c77) and 28 of 33 (c78) duels had no second foe within 400.
- What remains most dangerous is a **summoning Caitiff** (`00092D9A`) with its fresh Scamp and a third foe: c75 died to it, and c78 fell to 24.4 against it.

c78 note. Codex replayed `2091`, seq 5415–5873, on frozen g22 ([c78.md](c78.md)).

- Targeting was right:
  - `CASTER_FIRST` was eligible on 355 ticks and chose the caster on all 355.
  - It overrode 26 picks: 19 from `SWITCH_OPEN`, 7 normal. None of them was a power start.
  - The duel picked a Scamp only while the caster was beyond 400: 11 kite ticks and 20 recover ticks.
- There was no burst left to add:
  - 211 ticks were within reach + 25, and 78 of them were openings.
  - All 78 were spent striking: 5 power, 73 `swing_follow`, no block, mend, kite or zap.
  - There were four windows: 5586–99, 5628–62 (recoil, then stagger), 5694–5708 and 5860–73. Every one opened with a power attack.
  - The ledger books `power_recoil` ×4 = 56.2 dealt for 25.2 lost. The fifth strike, in the fourth window, made the kill; the 60.6 dealt counter misses the final packet.
- The cost was the time between windows:
  - 147.9 of the 166.5 raw HP lost came outside the 78 opening ticks.
  - The worst gap, seq 5709–5859, cost 82.9 lost against 13.8 recovered.
- Which foe caused that loss is probable, not source-tagged; burns overlap:
  - Same-step drops sum to 67.5 for the six Scamp melee transitions and 35.2 for the nine Caitiff ones.
  - Six of seven Scamp Flare releases (`000A97DF`, 6 damage) were followed by about 6 damage within 0–3 steps.
  - The Caitiff's mace adds an ongoing fire burn (Gift of Flame `0001494C`).
- Overall: 166.5 lost, 34.8 gained.
- So widening `CASTER_FIRST` or adding burst has little support. Breaking the summons' sight was the next idea; Part R measures it and finds no support for a door or for waiting.

c79 replay. Codex replayed the frozen g22 code at seq 2697 (log 2734). `_clear_landing` had rejected the exterior arrival when we activated (log 2661), because idle Scamp `FF00206F` (`0002D802`, not hostile) stood 1,932 away and +68 high, inside `QUIET_RADIUS` 2000 and `LEVEL` 150. So `_entry` was None, and `_fallback`, `_kite_door` and `escape_door` (via `exit_door`) all returned None. This happened even though the reciprocal `0001D0E3 → 000220A0` was live and unlocked, with its approach 22 units from us. `_missing_pursuer` was False.

Counterfactual (Codex): removing only `206F` at log 2661 restores `_entry = 220A0` and `_fallback`/`_kite_door = 1D0E3` (a 22-unit walk). `safe_to_cross(2083)` stays False, because others were alert, so this restores the veto-hold path, not a sure crossing. Controls c53, c58 and c73 had clear landings at their crossings (41/42/41 walk). Codex added a narrow, default-off landing re-check in `engagement.py`, keeping the crossing veto (Part Q).

### Group 23

`consistent_23` (hash `8c5a19e0ae7f`) = `consistent_22` + `PRESSURED_RETURN` (Part Q). Sessions `sig_c80`–`sig_c82`. The play source is otherwise unchanged from group 22, except for comment-only edits in `duel.py`.

Codex's evidence, with frames: [group23.md](group23.md) (the c80 vetoes, repeated door holds, and the restricted `EDGE_GUARD` comparison).

| Session | End | Model turns | Kills | Notes |
|---|---|---:|---:|---|
| `sig_c80` | dead (33B5E, Reapers Sprawl, fell) | 97 | 13 | Backed off the walkway during a one-on-one with the Sigil Keeper and fell down the shaft (Part S). Before that, four door holds in a row on `208E` at `0001D0E3`: each crossing was vetoed, and 10 HP was lost in all, below the 15 that `HOLD_PELTED` needs, so `CROSS_PELTED` never applied. The model then fought `208E` alone and killed it (166 → 57.5). |
| `sig_c81` | **goal met**: gate closed, 176/176 HP | 169 | 24 | `tools.kvatch_audit`: PASS, 31/31 engaged attackers confirmed dead, min HP 37.1. Two-foe fights: `2036` (99 of 261 ticks), `3478` (116 of 728), `2094` (245 of 302) and `2095` (217 of 390). In Sigillum, `20D2` took four timed-out duels before it was killed; one of them was the kite in Part T. |
| `sig_c82` | **goal met**: gate closed, 176/176 HP | 172 | 23 | `tools.kvatch_audit`: PASS, 28/28 engaged attackers confirmed dead, min HP 44.4. In Sigillum, Caitiff `20DC` was led out through `0001DAB1` while `20DB` stayed behind, then killed (173.7 → 44.4). `20DB` was then fought alone from full health. |

**Group 23: 2 of 3** (c81, c82). Groups 16–23: 9 of 24 (c58, c60, c62, c73, c74, c77, c78, c81, c82). Groups 22–23: 4 of 6.

- `PRESSURED_RETURN` never triggered in this group (Codex), so the result says nothing about it.
- Runs are not independent. c80 and c82 have the same first 1,542 duel ticks, and c78, c79, c80 and c82 share the first 875.
- Settings: [trial_settings.md](trial_settings.md).

### Group 24

`consistent_24` (hash `ca65b6f37246`) = group 23 + `EDGE_GUARD` (Part S) + `KITE_OWN_SUMMON` (Part T). Source is PR #37, `775fd0f`.

| Session | End | Model turns | Kills | Notes |
|---|---|---:|---:|---|
| `sig_c83` | dead (`00021072`, outside the tower) | 55 | 8 | Killed `2092` with a second foe within 400 for 233 of 291 ticks (176 → 34.9), then `2094` was on it at once: 34.9 → 1.1, no damage dealt. It carried no healing potions. |
| `sig_c84` | dead (`0001D0C8`, fell) | 184 | 18 | All 18 engaged attackers were dead, and it was at 176 health at `[142, 742, 4935]`. Then `travel` walked it into the shaft: model turn 172 fell to z 4,598, turn 174 tried another mapped route and fell again, and it died at z ~334 (Codex). Not a combat slide, as first written here. `EDGE_GUARD` and `SHAFT_GUARD` only act inside a duel. **Fixed in the working tree, not yet live-tested:** the ledge (z 4,935) has no mapped route, so `travel` walked straight at the door above. It now refuses a step across the open shaft (`no_safe_route`). She got onto the ledge when a forward power attack at radius 671–693 started a slide off the outside of the ring, and no later key can stop a slide. `RIM_GUARD` only covered z 4,150–4,400. In the working tree it now also covers the narrow bridge one storey up (z 5,120–5,400, 40–110°, radius 740) and refuses that lunge (unit test, not yet live). There is no known way back up from the ledge ([Codex's analysis](c84_ledge.md)). |
| `sig_c85` | **goal met**: gate closed, 176/176 HP | 168 | 21 | `tools.kvatch_audit`: PASS, 23/23, min HP 17.6. |

**Group 24: 1 of 3** (c85). Groups 16–24: 10 of 27. Groups 22–24: 5 of 9.

- `EDGE_GUARD` stopped 45 backsteps in c85's Keeper fight, for 19.4 health lost on those ticks. It never acted in c84's (Codex).
- `KITE_OWN_SUMMON` acted once, c85 on `20CB`: a win, but 122.9 health lost. The same foe had already timed out twice, so this is not comparable with the 76.0 average in Part T.
- `KITE_CARRY` acted for the first time in c85 (`kite.carried` 4).
- Two of the last six runs died by falling (c80, c84), not to a foe.

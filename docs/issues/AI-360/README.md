# AI-360 — Single-out framework: pull one, retreat, fight it alone

**AI Play / combat tactics (design).** Status: **OPEN — design, stage 1 next.**
Owner: Claude (duel side) with Codex (planner side). Parent: [AI-352](../AI-352/README.md).

## The idea (how a human plays it)

Keep enemies away from each other and fight them one at a time.

1. On reaching an area, know which enemies are there and which are **near each
   other**. Enemies far apart are effectively alone: fight them where they are.
   Enemies near each other will likely aggro together.
2. For a group: step in only far enough for the nearest one to notice. **As soon
   as one starts pursuing, leave**: back the way you came.
3. Keep retreating while more than one is following. Go back through the door
   you arrived by and keep going if needed. The pursuer follows; the others
   usually lose interest or fall behind.
4. Fight when exactly one is near and the rest are far. If another starts to
   close in mid-fight, retreat again.
5. If both keep following and there is no more room, fight at the best spot on
   the way: a door mouth or corridor, where only one can reach you.

## Why now (evidence)

- 21 of 25 deaths happened in multi-foe duels. The wins survived theirs at 10–66 HP ([AI-352](../AI-352/README.md)).
- Partners join mid-fight. Only 4 of 21 fatal partners were hostile within 1,200 at
  the start; the median join was tick 136. No duel under 200 ticks had a partner join.
- Trying to escape a 2v1 once it has formed rarely works. The trail retreat has
  no route on 66% of fatal 2v1 ticks, and relaxing its rules finds no safe
  routes (Codex replays, `scratchpad/health_35/draw/`).
- The winning door pulls (c36 `20C1`, c38 `20A9`) were exactly this pattern.
- c47: entered the Blood Feast upper ring by same-cell door `000C529F`
  (+1,268 z). Scamp `209B` pursued at once and Caitiff `209C` was idle 1,386
  off. The kite backed onto the ring instead of back through that door. The
  Caitiff woke, joined, and pinned us at the ledge. Cause: `_trail_back` and
  `_kite_route` only treat a **different-cell** entry as "entry". The
  teleport's z jump simply ends the trail (`step > 250`).

## What exists today (pieces to reuse)

| Piece | Does | Gap |
| --- | --- | --- |
| `KITE` (`duel.py`) | Back along our trail to clear ground, or to the entry door; takes the pursuer through (`_kite_cross` → `escape`) | Only for cross-cell entries; no same-cell doors; plan ends at the door |
| `escape()` | Walks to a door, activates, waits for the first follower, fights it | Already handles a same-cell teleport (`_teleported`) |
| `KITE_CHASED` | Crosses even if another alert foe is chasing | Off in groups 11/12 |
| `DOOR_HOLD` | Wait at the door mouth while foes are out in the hall | Bounded; only after an aborted pull |
| `DRAW` | Trail retreat mid-2v1 | Rarely has a route (above) |
| `LURE`, `FLARE_PULL` | Planner pulls (walk back or Flare shot) | Narrow, specific rooms |
| `engagement.census` | Foe roster with gaps/alert/connectivity | Not used as a running monitor during the fight |

## Framework

### 1. Awareness (pure, testable; module `singleout.py`)

Built every tick from the observation and session memory:

- **Roster.** Each known foe: position, floor, hostile/alert, `act`, `los`, HP,
  whether it is closing (distance trend over the last N ticks). States are
  `idle`, `noticed` (hostile, not closing), `pursuing` (closing on us, or in
  follow/attack) and `engaged` (within its reach).
- **Groups.** Foes within `GROUP_R` (start at 1,200, same floor or connected by
  a short walk) of each other. A foe with no group mate is `alone`.
- **Anchors.** Retreat points along the way we came, nearest first:
  - door mouths: cross-cell load doors, and **same-cell teleport doors**, recorded on every `activate` that teleports us (the door ref on this side plus the landing point);
  - corridor narrows;
  - cleared ground.
  Each anchor carries its walked distance and whether it is past a door.

### 2. Decision (state machine per area)

| State | Enter when | Action | Leave when |
| --- | --- | --- | --- |
| `SOLO` | Target is `alone` (no group mate within `GROUP_R`, nothing pursuing) | Normal duel in place | Another foe turns `pursuing` → `PULL` |
| `PROBE` | Target is in a group and nobody is aware | Advance along the route toward the target, at most `PROBE_MAX` past the last anchor; optionally Flare the nearest from range | First foe `pursuing` → `PULL` |
| `PULL` | At least one pursuing | Walk back to the nearest anchor (run while far, shield up and back-pedal when close) | One pursuer near and the others ≥ `SEP_R` → `FIGHT`; at a door anchor → `CROSS` |
| `CROSS` | At a door anchor with the pursuer within `CROSS_D` | `escape()` through, then wait for the first follower | One follower → `FIGHT`; two → `PULL` on this side (next anchor) |
| `FIGHT` | One pursuer within `FIGHT_R`, others ≥ `SEP_R` or not pursuing | Duel it | Another turns `pursuing` within `JOIN_R` while the lead is not nearly dead → `PULL`; lead dead → `RECOVER` |
| `HOLD` | Anchors exhausted, two still on us | Fight at the best anchor reached (door mouth or corridor), shield up, punish openings | — |
| `RECOVER` | Fight won | Heal or rest out of sight, then re-plan | — |

Starting values to tune: `GROUP_R` 1,200; `SEP_R` 1,500; `JOIN_R` 900;
`PROBE_MAX` 800; `CROSS_D` 500; retreat budget about 5,000 walked or 3 anchors.

### 3. Where it runs

- The model keeps choosing *whom* to fight (`attack <ref>`). The framework decides
  *where and when* inside the tactical duel. The model's summary gets the state
  (for example "pulling 209B back through the tower door; 209C idle 1,386 off").
- Stage 4 can expose a model-level action, `pull <ref>`, if the model should
  open a probe itself.

## Stages

1. **Awareness + replay.** `singleout.py` (roster, groups, anchors, same-cell
   door record), plus an offline replay over c06, c13–c48. Report per duel:
   the state it would pick at tick 0 and when a partner starts pursuing, and
   whether an anchor existed and how far. Acceptance: c47 shows `PULL` to the
   `000C529F` anchor at seq 9145; the winning door pulls (c36, c38) are
   classified `PULL`/`CROSS`.
2. **Same-cell door anchor in KITE** (smallest live change). Record teleport
   doors and let `_kite_route` end at them as "entry". `_kite_door` returns that
   door. Flag `VIBQA_DUEL_SAME_CELL_ENTRY`, default off. Unit tests from the c47
   trail. Then a live check from a node before the tower door.
3. **State machine in `duel.py`.** `SOLO` / `PULL` / `CROSS` / `FIGHT` /
   `HOLD` on top of the existing KITE, escape and DOOR_HOLD primitives. Flag
   `VIBQA_DUEL_SINGLE_OUT`, default off. Lab: pack mode can't model doors, so
   use campaign nodes just before multi-foe rooms (Blood Feast entry, Rending
   Halls entry, tower door).
4. **PROBE and the model-facing `pull`.**

## Rules for this work

- Every behaviour change is flag-gated and default off until a matched A/B.
  A batch is launched from the **full** trial definition ([AI-359](../AI-359/README.md)).
- One run is not a verdict; same-code runs are near-copies, so reps vary the node or seed.
- Controller decisions are judged from shim data (positions, `act`, `los`, HP), never from the model's account.

## Stage 2 — same-cell door as entry (in working tree, flag off)

- `navguide.note_door_hop` runs on every observation (`session.py`, after `note_trail`). After activating a DOOR (form 24) that moved us more than 500 within the same cell, it records `{cell, door, used, landing, from}`. `door` is the pair's other half, from the new `World.door_link`; for `000C529F` that is `000C6C2F`.
- `duel._kite_route`: when the trail back breaks at a jump and the last good point is within `DOOR_HOP_R` (200) of a recorded landing, the end is `entry`. That also holds when the trail runs out at the landing. `_kite_door` then returns the hop's door, so the existing `kite_door` → `_kite_cross` → `escape()` path takes the pursuer through. `escape()` already accepts a same-cell teleport.
- Flag `VIBQA_DUEL_SAME_CELL_ENTRY=1`, default off.
- Tests (`tests/test_duel_chase.py`): `test_the_kite_ends_at_a_same_cell_door_that_brought_us_in` (flag on and off, wrong cell, wrong landing) and `test_a_same_cell_door_teleport_is_remembered_with_its_other_half` (walk, load door, non-door and unpaired door are not hops). Full suite 3,182 passed; ruff clean.
- Replay on the real c47 data (trail and hops rebuilt from `turns.jsonl` with the ESM world): at seq 9145 and 9160 the kite now ends at `entry` with door `000C6C2F`. The old code backed onto the ring.
- Note: the c06 win also used this portal (t6032), so live behaviour there can change with the flag on.
- Next: a live check from a node before the Runed Portal, with the full trial definition.

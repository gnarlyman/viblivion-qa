# AI-358 — Repeated attacks on a Scamp below a ledge stall the Kvatch run

**AI Play / combat (duel controller and model feedback).** Build 323, group 12
(`consistent_12`), `sig_c48`. Status: **OPEN.**

## Evidence

`sig_c48` stopped `stalled` at model turn 66 (730.5 s) at full health (176 HP).
`kvatch_audit` confirmed 2 of 3 attackers dead. Scamp `FF002039` (base
`0002D802`) was still alive at 58.5 HP, so the goal could not complete.

The model issued `attack FF002039` eight times (turns 384, 876, 1070, 1142,
1218, 1290 and 1362, plus a `go_to` at 690). Every attack returned `stuck` with
no swing and no HP change.

| Attack | Duel ticks by kind | Foe height (`fdz`) | Distance |
| --- | --- | --- | --- |
| 384 | hold_ledge 138, close_in 90, kite 59, chase 37 | -159 → 23 | 536 |
| 876 | ambush 115, hold_ledge 61, chase 3 | -263 | 470 |
| 1070 | ambush 102, hold_ledge 72 | -263 | 442 |
| 1142–1362 | hold_ledge 22–54 each | -264 | 400–444 |

From turn 876 on, the Scamp stood 264 units below the player, out of sight
(`los 0`, `foe_sees_us: false`), and never moved. The cliff guard (`CLIFF_DROP`
150, `CLIFF_RUN` 1.5, `duel.py` ~2123) correctly refused to drop. It held the
ledge, waiting for the foe to climb, and ended `stuck`.

- [Ledge edge above the lava, t1258](c48_ledge.png)
- [Looking down from the ledge, t1324](c48_lookdown.png)

## Why it stalls

1. **No route down is tried.** In the cliff case `chase_route` is cleared, so
   the pathgrid is never asked for a walkable descent. This is the mirror of
   [AI-355](../AI-355/README.md), which handles a foe on a disconnected
   platform above.
2. **The model's feedback is too thin to act on.** The result carries
   `foe_dz -264` and `foe_sees_us false`, but no reason and no next step. The
   model's note at turn 1362 already guessed "the elevation gap may prevent
   melee contact", yet it attacked again.

## Pathgrid check (offline)

`c48_grid.py` loaded the Oblivion-plane graph (worldspace `0001D0BC`, 1,304
nodes) at turns 876 and 1362. Player `[1630, 876, 290]`, Scamp
`[1774, 1139, 26]`. The Scamp's spot maps to no grid part; `anchored_route` is
empty. `route()` returns only a straight drop of 266 off node
`[1774, 1036, 292]`. The nearest low nodes are 937+ away (`[905, 1489, 106]`).
So there was no walkable way down, and the right answer is a clear
"unreachable" result, not a descent.

## Change (in working tree, uncommitted)

`duel.py` stuck exit: when the cliff guard is holding and the foe is more
than `CLIFF_DROP` below and out of sight, the result now carries
`unreachable_below: true` and a hint: hit it with a ranged spell from the
edge, or find a walkable way down, or go on. The old hint for a foe with no
combat style is unchanged. Test
`test_a_foe_below_a_drop_out_of_sight_is_reported_unreachable` fails on the
old code for the styled (`strat 4`) case and passes with the change.

## Earlier proposal (superseded by the grid check)

- When the cliff guard holds and the foe is idle, below and out of sight,
  ask `_route_to` for a pathgrid route. Follow it only if every leg stays on
  the grid (no straight fallback across the drop).
- With no grounded route, end with `outcome: "below_unreachable"` and a hint:
  show yourself at the edge so it climbs or shoots, use a ranged option, or
  find the ramp with `survey`. Fight memory must not book the approach as a
  loss (same as AI-355).

Regression test: replay `sig_c48` turns 876–1362 observations through the
controller. Expect a route (if the grid links the two levels) or
`below_unreachable` within one attack, not seven.

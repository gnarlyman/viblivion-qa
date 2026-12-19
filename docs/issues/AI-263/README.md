# AI-263: AI play retreats in a loop from a pursuer that keeps pace

_Formerly H-459._

- **Domain:** Harness / QA Runner & Scripts / AI play combat
- **Status:** Fixed in harness (uncommitted); live check pending.
- **Session:** Haiku v17o `20261218_150216_772b`, `stop_reason: dead` (t34, `frames/t0303.png` onward).

## Problem

Following the AI-260/AI-261 field-practice leads, Haiku went outside Chorrol to practice Blade on
wildlife. It carried no healing potion; its own plan noted "no instant heal carried". A boar
engaged it. From t12 to t33 it chose `retreat` with `heal: true` 20 times. Boars keep pace, so the
boar stayed 110-250 units behind. Each self-heal returned about 6 HP and the boar's hits took
more. Health went 41 up to 65, then down to 43, 49, 27, 27 and 4. Haiku attacked twice. Once its
magicka ran out it could not heal, and it died with the boar at 82% health.

Nothing in the retreat result said the retreat was failing. Each step reported `retreated`,
`blocked` or `danger` on its own.

## Fix

- `PlaySession._watch_retreat` wraps `retreat` and `retreat_healing`. A chase is consecutive
  retreats from the same pursuer that is still within 400 units afterwards. From the third retreat,
  once health is more than 15 below the chase's best, the result carries `retreat_failing`. It
  gives `retreats_in_this_chase`, `best_hp_in_chase`, `hp_now` and a hint: running will not lose it,
  so fight with attack style `guarded` (block raised) or drink a potion, and retreat only toward a
  door, guard or water. On the v17o health sequence the flag fires at t27 (43 HP, best 65).
- `opportunities.field_leads` adds `before_you_go` when no emergency healing potion is carried:
  brew or loot one before seeking fights, because a heal spell fails once magicka runs out.

Tests: `tests/test_play_retreat_chase.py`; `before_you_go` in `tests/test_play_lesson_reserve.py`.

## Second death: the fight was never winnable (v17p)

Haiku v17p (`20261218_150939_638e`) was restarted from the save before v17o's death. At t74 it
walked about 3,800 units to a peaceful boar, the same `FF00118E`, and attacked it with style
`guarded`. The first exchange cost 76 of 140 HP and took 10% of the boar's health. The
`retreat_failing` hint fired, and at t97 Haiku followed it and fought guarded. That exchange
cost 54 to 19 HP. It died at t102 with the boar at 79%. No potion was carried.

Running could not save it and neither could fighting. The fight was lost at the first
exchange, and nothing said so.

- `PlaySession._watch_fight` wraps `attack`. It keeps a per-target ledger of HP you lost and
  the share of health the target lost (`hp`/`hp_base` from raw `nearby`). When finishing the
  fight at that rate would cost at least 80% of your remaining HP, the result carries
  `fight_odds` with `verdict: "losing"`. It says to break off toward a door, town gate, guards
  or deep water, and to practice on weaker creatures. The base is recorded in
  `session.too_strong`. On v17p's numbers this fires after the first exchange (t75, 64 HP left).
- `PlaySession._known_too_strong` refuses starting a fight with a non-hostile actor whose
  base already proved too strong in this session. Defending against a hostile is never refused.

Limit: `too_strong` lasts only one session. A restart from an earlier save meets the same
creature fresh, and the ledger has to call the first exchange again.

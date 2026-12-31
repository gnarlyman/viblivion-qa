# A trial under water ended at once, and her own spells did not count

**Domain:** AI Play / Harness. **Seen in:** `batch1_knight_203`, `_204`, `_205` (Urzara; three sessions, two of them ended as "stalled"; raw incident #378).

**What happened.** "Alteration Training": stay with Tooth-in-the-Sea for three hours. The script `ToothintheSeaScript` counts 360 seconds and fails when she is more than 600 units from him. He stands about 1,050 units below the surface, so going up for air fails the trial.

**Causes**
1. `listen {"endure": true}` is the action for such a trial and the planner chose it three times (204, turns 166, 169, 174). `skills.endure` gave up at once whenever she swam, with the wrong words "too hurt to bear any more".
2. `cast` took only spells that a quest gave her, or scrolls. Buoyancy, a spell of her own, was refused. Water Breathing worked, but the scroll of the same name was counted, was still there, and each cast was reported as `cast_unconfirmed` (10 of 10 in 203).

**Fix.** Under water `endure` lasts up to 400 seconds, renews what lets her breathe (`breath.ends`), and follows the person beside her when they move. `cast` takes a spell of her own that works on herself, and is confirmed by the magicka spent or the effect at work.

**Open**
- Going to somebody again and again while already beside them (AI-1107).
- The session is judged stalled while a trial runs.
- `follow` got stuck under water at 72987, -19175, -1015 (205, turns 8 and 11).

## 2026-12-31: merged (#414), lab
Lab `lab_trial2` (build 407): 20,325 frames under water with the breath spell renewed, "You have passed your test", "Quest completed: Alteration Training". Not yet seen in a career.

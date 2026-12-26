# AI-724: Standing still behind a plan that ends with small steps

**Type:** AI Play / Pace. **Status:** fixed in code and tests, not yet seen in a run. Found on 2026-12-26 in `rt_life_48`.

**Seen:** Mazgra stood still for 157 of her first 1,000 seconds, waiting for a plan. 67 of them came after plans that end with "travel, gather, brew".

**Cause:** the next plan is written while the last long step goes on (AI-664). That only counted when nothing but a look came after it. Gathering, brewing, searching and repairing are often over at once because there is nothing to do, and then there was no plan.

**Fix, for every character:** the next plan is also asked for when only such steps are left. It is told to plan what comes after them. They stay in front of the new steps until they are done, unless the new plan names them itself (`rt_play/pilot.py`).

**How often:** in 760 plans of the sessions from `rt_*_30` on, 49 were asked for with nothing left to do, 15 of them for this reason. Each wait took 12 seconds on average.

**Tests:** `tests/test_rt_play_life.py`.

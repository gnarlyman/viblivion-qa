**Classification:** Harness / AI Play Performance (`H-*`, residual regression after `H-531`). Not a `viblivion` game bug.

## Observed (`vanilla_new_knight_055`, Mograsha, Fort Strand)
In Fort Strand (`0x00015E3C` / `0x0003EBD3`, `mt=392..420`, e.g. `seq=20068..20075`), Python stalled `313–422 ms` (`gap_frames=20..26 >= kFlowGrace (6)`) between every consecutive 10-frame `walk_step` whenever passing within `ASIDE = 500` units of an unlooted container, dead body, or loose item while carrying 263 stacks (`426.4 / 440.0` weight). `vib_sdl2_shim.cpp` dropped `W + LShift` carry (`TurnDropCarry()`), causing stop-and-go one-step-at-a-time stuttering (`held_ms=422, 313, 344, 360, 360, 328, 375, 313`, instantly back to `16 ms` at `seq=20076`).

## Root Cause (3 interacting issues)
1. `src/vibqa/play/loot.py` (`_Pack.__init__`): builds `holdings.Pack(session)` (`InventoryModel.view` across all 263 stacks), `useful_ingredients(session)`, and `errands.short(session)` (~330 ms) unconditionally **before** checking `_can_hold_store(session)`.
2. `src/vibqa/play/wayside.py` (`SPOT_SKIP_MOVE = 45.0`): smaller than a single `56–115`u running step, causing 100% cache misses while sprinting.
3. `LOOK = 30` resonance (`wayside.py` + `trip.py`): the ~330 ms stall costs 20–26 gap frames on top of the 10-frame step (`30–36 >= 30`), immediately re-triggering the probe on the very next step.

## Approved Patch Spec
1. `src/vibqa/play/loot.py` (`_Pack.__init__`): cache `held` (`holdings.Pack`), `short`, `hammers`, `trained`, and `worn` inside `_can_hold_store(session)` under a cheap O(1) `fast_key` covering `(inventory_sig(session), bool(_pays(session)), round(room, 1), books_read, quest_sig, active_quests_sig, quest_moves, errand_sig, skills_sig, wear_sig, spare_sig, charge_sig, souls_sig, mem.relics_unfit, restricted_gear, dull_weapons, broken_items, id(apparel), id(magic), id(errands.short), id(preparation.useful_ingredients), id(holdings.Pack))` so warm `_Pack(session)` drops from ~330 ms to `< 0.2 ms`.
2. `src/vibqa/play/wayside.py`: raise `SPOT_SKIP_MOVE` from `45.0` to `160.0` (~2 sprint steps, `< BESIDE = 200.0`).
3. `tests/test_play_wayside_perf.py`: update `test_wayside_spot_geometric_prefilter_skips_or_scopes_loot_places` for `SPOT_SKIP_MOVE = 160.0` and add a 263-stack consecutive 80u sprint-step benchmark asserting `< 5.0 ms` per step.

# {ID} · Stands frozen with shield raised saying "retreating" during outdoor combat

**Class:** AI Play / combat + perf. **Fixed by #236 (`c847605c`).**

## Seen
`batch1_good_132` (Elara, Build #407, Battlehorn Castle, `mt=251`, `t1638..t1640`). Status stayed `"retreat"` while Elara held her shield up without moving or attacking, losing 126 HP (`270.1 -> 144.4`).

## Root causes
1. **Synchronous `10.8–20s` survey stall while shield block stayed latched (`keep_buttons=2`):** `vision.refresh_survey` called `vision.survey("Battlehorn Castle")` on every `_model_obs()` turn (`seq=4923`: `10.80s` single-process / `~19–20s` under 3-career load). Roughly 90% of that time ran inside `levers.barred` -> `_Floor.reached`, flood-filling Tamriel's `361,242`-node exterior pathgrid repeatedly while real-time frames kept flowing.
2. **Offer-vs-refusal split-brain:** `situation_v1/options.py` offered `pull_and_isolate` / `retreat` against a close Marauder Warlord at 22% HP, and `PlaySession._finish_instead` immediately refused it in 0 frames.

## Fix (#236, `c847605c`)
- `src/vibqa/play/levers.py`: iterative Tarjan SCC condensation on `_Floor` (`361,242 -> 763` Tamriel supernodes), early-stop `ways(..., stop_at=...)`, fast-path `needed()`, and `(start, end, bars)` caching in `known_shut()`.
- `src/vibqa/play/vision.py`: reuse cached `session.survey` in `refresh_survey` when in the same cell with live hostiles within `skills.HOSTILE_NEAR`.
- `src/vibqa/play/session.py`, `src/vibqa/rt_play/pilot.py`, `src/vibqa/play/situation_v1/options.py`: consolidated `PlaySession.in_world_refusal` (also filtering `_trapped_flight` and sibling refusals in `RtPilot._moves`, see `AI-834`) and omitted retreat/`pull_and_isolate` against close nearly-dead hostiles (`<= 300u`, `<= 25%` HP).

## Verification
- Battlehorn Castle `vision.survey` (under 3 live Build #407 games): `10.80s / 9.78s` -> `1.556s` cold / `0.303s` warm with unchanged `shut_off` verdicts.
- `ruff` clean, `554` pytest passed, `vibqa play replay-gate` `32/32 + 4/4` controls.

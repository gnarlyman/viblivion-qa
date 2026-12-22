# AI-353 — `wait_hour` refused to rest a wounded player at full magicka

- **Domain:** AI Play Issue / recovery (`src/vibqa/play/care.py` `_refill`).
- **Seen:** `sig_p1` (build 323, `kvatch_sigil`, gpt-6.2-sol situation-v1), turns t4035, t4092, t4127: `stop_reason: mp_full` at 27–38 / 176 HP. The model then crossed the Blood Feast / Rending Halls doors about 10 times instead of resting.
- **Cause:** `wait_hour` only waited when magicka was below its maximum. One hour of waiting restores health too, and the situation-v1 option `wait_hour_recharge` already promised that.
- **Fix:** `_refill` also waits when `hp < max_hp - 1`. The result now includes `hp_before` and `hp_after`. Test: `tests/test_play_bed.py::test_wait_hour_waits_for_health_when_magicka_is_full`.
- **Live check:** pending on the next Kvatch gate run.

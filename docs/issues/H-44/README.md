# ~~H-44: Retail Capture Speed (~40–50 fps) Capped by a Deliberate 16 ms Sleep per Frame~~

| Field | Value |
|---|---|
| **ID** | `H-44` |
| **Domain** | ~~Retail Oracle~~ |
| **Category / Title** | Retail Capture Speed (~40–50 fps) Capped by a Deliberate 16 ms Sleep per Frame |
| **Status** | **RESOLVED IN `viblivion-qa` (`harness/next-fixes`) — explained; opt-in fast mode, default unchanged** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

**Cause:** the oracle sets `OBLIVION_FRAME_MS=16` ([retail_oracle.py](../../../src/vibqa/runners/retail_oracle.py)), so the d3d9 stand-in sleeps 16 ms after every `Present` ([d3d9.cpp:1273-1275](../../../tools/retail_standins/d3d9.cpp#L1273-L1275)): a cap of about 1000/(16+work) ≈ 45–55 fps, which matches the observed 40–50 fps and the half-idle CPU (`R#2270`: 53% of one core over two threads). It is not the d3d9 call forwarding guessed earlier. The fixed clock does not use it (virtual time is 16,667 µs per frame regardless, [binkw32.cpp:42](../../../tools/retail_standins/binkw32.cpp#L42)); the sleep only gives Retail's loader threads real time per frame. **Measured without it** (`retail_frame_ms = 0`, all 63 confirmed scenarios, `R#2360..R#2422`): total capture wall time `1,918 s` vs `7,214 s` (**3.76x faster**); **54/63 identical** to the current goldens (frames, every screenshot, masked state). Of the 9 that differ, 8 are run-to-run variance (they differ as much between two 16 ms captures: `s_coast_fort` new 16 ms `R#2428` = 0 ms `R#2424`/`R#2371`, older golden `R#2242` is the outlier; `s_swamp_telepe` 6/8 shots differ even 16-vs-16, `R#2426`/`R#2146`; plus six scenarios that already varied in the `H-39` check). **One genuine effect:** `s_save_load_menus` is identical 16-vs-16 (`R#2425`/`R#2115`) and 0-vs-0 (`R#2423`/`R#2400`) but differs between the two (2/12 shots, 444 state lines), and viblivion `V#2359` matches the 16 ms captures better (headline `80.82%` vs `77.12%` against both). **Decision:** default stays 16 ms. New config `retail_frame_ms` (default 16) for fast exploratory captures; a non-default value is recorded in `capture_inputs`, so those goldens are never reused for normal comparisons (or the reverse), and the Performance page groups and tags them separately (`0 ms sleep`).

## Evidence & References

`config.py`, `retail_oracle.py`, `db.py`, `views/perf.js`; tests `test_golden_reuse_requires_current_script_and_standins`, `test_retail_frame_sleep_runs_are_a_separate_group`

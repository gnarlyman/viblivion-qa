# AI-647: Astra 6.3 as planner, and garbled names in its plans

**AI Play / Models** · fixed · 2026-12-25

The user asked for Astra 6.3 (`gpt-6.3-astra`, `codex-cli`, low effort) as the language model of all AI sessions. Decision 2 still picks the moves.

**What was in the way:** `rt-play` reached Codex by a simple route without a fixed reply format, without token counts and with the user's own Codex settings. It now uses `CodexCliDriver`, as `situation-v1` does.

**Garbled names:** in the first try, 3 of 6 plans had steps such as "survey containerarchetype=". The reply format made the model write every unused field after the name, so it could not end the step where it meant to and wrote on inside the name. Now each kind of step has a shape of its own (`minds.SHAPES`), and unused fields do not appear. In 12 further plans with 42 steps no name was garbled.

**Measured on recorded questions of `rt_shara_35`:**

| Planner | Seconds for a plan | Tokens out |
|---|---|---|
| Sonnet 5.6, low | median 7.8, most 17.3 | 790 to 1,200 |
| Astra 6.3, low | 10 to 16 | 250 to 380 |
| Astra 6.3, medium | 13 to 17 | 350 to 590 |

Because Astra is slower, the time a character stands still for a plan now follows the planner: 1.4 times what its last plans took, at least 12 and at most 20 seconds.

The start page offers Astra first. The subscription reports tokens but no price, so the cost shown for a session is only that of Decision 2.

Tests: `tests/test_play_codex_driver.py`, `tests/test_rt_play_life.py`.

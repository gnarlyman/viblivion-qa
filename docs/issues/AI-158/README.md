# AI-158 · Comparing work across several attribute goals

_Formerly H-352._

**Harness / QA Runner · fixed locally.** The guides included the Arena and the shopkeeper job, yet neither appeared in the job comparison. `L5_terra_60` already had an Arena entry and the preceding branch had a [verified match](../../reports/main_quest/arena_victory.png). The driver spent hundreds of decisions on interviews and observation with little training.

A plan comparison and quiet start or development review can now show existing jobs that might train minor skills across two or more open goals. Match unique titles in the saved journal and exclude completed or pending tasks. Include payment conditions and risks. Combat options require an observed instant healing potion for this passive suggestion. No assumption that a match is safe, available now or likely to grant the same gains. Explicit job lookup works with or without supplies.

The new job records exposed a second bug. Searching for A Rat Problem also returned the later shop assignment because its instructions mentioned the first title. Exact searches now stay scoped to that title even if it has been completed. The cross-reference and missing option tests in `test_play_jobs.py` failed first. Other controls cover ambiguity, pending entries, missing supplies and pressure on just one attribute.

`L5_terra_68` saw The Killing Field and Legacy Lost at the start. It first asked to compare plans, changed its own focus, and looked for an affordable lesson. The two suggestions can still crowd out another relevant activity. See [the lesson result](../AI-156/README.md).

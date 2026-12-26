# AI-722: A third of the planning tokens was not ours

**Type:** AI Play / Token use. **Status:** fixed and measured, not yet seen in a run.

**Seen:** a plan costs about 14,000 tokens. Our rules, the reply form and what she sees explain less than 10,000 of them.

**Cause:** the Codex CLI adds its own text to every call: its tools, how to work in a team of agents, skills, permissions and the folder. A call that only says "ok" cost 5,488 tokens. The planner uses none of it.

**Fix, for every character and both drivers (`codex-cli`):** the driver asks the CLI for its entry of the model (`codex debug models`), takes the tools out of it and passes it back with `model_catalog_json`. The other texts are switched off with their own settings. A CLI version that does not take the entry gets its usual call instead (`codex_driver.py`).

**Measured:** the call that says "ok" costs 1,564 tokens. The same plan of `rt_life_47` costs 10,021 instead of 13,947, with the same steps and in the same time.

**Tests:** `tests/test_play_codex_driver.py`.

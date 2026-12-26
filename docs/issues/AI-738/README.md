# AI-738: She set out for Chorrol again, right after Kvatch had promised

**Type:** AI Play / Goals, Planning. **Status:** fixed in code and tests, not yet seen in a run. Found on 2026-12-26 in `rt_shara_59`. Goes on from [AI-734](../AI-734/README.md).

**Seen:** Savlian Matius promised the soldiers of Kvatch for "Allies for Bruma". The next plan went to the Countess of Chorrol, who had promised hers long ago. The step to her was closed when Shara stood in Chorrol, after the trip and a wait until 10.

**Cause, two parts:**

- What the harness knows of a quest comes from the last save. When the quest had moved on since, it said nothing at all, not even who had promised before that save.
- The walkthrough's text for this stage names all six rulers, always.

**Fix, for every quest whose targets are each settled by a stage of their own, every character and both drivers:**

- A stage that is done stays done. So who is settled is known at any time.
- The journal and the walkthrough say it: "Nothing more is wanted of Arriana Valga, Millona Umbranox, …".

**Tests:** `tests/test_play_quest_targets.py`.

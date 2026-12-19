# AI-186 · Keep plans visible around distant contact triggers

_Formerly H-380._

**Harness / QA Runner · fixed locally.** In recovery `20261216_110615_51ee` from `L5_terra_104_t01227`, [The Killing Field completed](completed.png). At decision 38 the model saw the completion but did not receive its usual plan summary. Its [inherited plan](../AI-181/README.md) still included the quest. The pilot revised the plan on its own at 39.

Any possible hazard within the observation radius blocked the summary. At the inn, `0002EC63` was a player-contact trigger 293 units away. Separate a distant contact-only warning from an immediate hazard. Keep the warning and leave routing, damage detection and walking stops unchanged. The live crosshair, unknown geometry, scripted proximity tests, a recent hazard stop, injury, pursuit or combat still take priority.

Replayed the inherited goals and real view. Decision 38 now receives the completion reminder with the original warning. At [decision 43](close.png) the distance is 190, inside the existing 192-unit contact margin. Planning stays quiet. The red control in `test_play_agenda.py` returned an empty summary at 293. It also verifies replacing and clearing inherited goals does not mislabel their origin.

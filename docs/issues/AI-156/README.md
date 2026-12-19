# AI-156 · Comparing minor lessons within a supply budget

_Formerly H-350._

**Harness / QA Runner · fixed locally.** A local trainer was useful only after arriving. The pilot could spend most of a quest reward without seeing which lessons it could still afford. `consult opportunities lessons` checks one lesson at a time against the latest complete purse, saved ranks, chosen minor skills and a previous healing quote when short. If there is no known price it cannot guarantee a reserve. A loaded, living, non-hostile possible trainer takes precedence over a mapped location. A prior negative service observation excludes the lead. The dialogue must confirm actual service, remaining allowance and price.

Offline reconstruction using the QA copy of the world and the earned saves found Armorer and Block at 100 gold each and Security at 70 on a balance of 244 (`L5_terra_61_t00215`). A single Armorer lesson subsequently cost 100 on that lineage. `L5_terra_60_t01846` had 88 gold, a healing potion and one potential Acrobatics lesson at 70. This was a mapped private residence, not confirmed access. On resuming the latter in `L5_terra_65` the local Block lead took precedence. The new lesson comparison was available on demand. No purchase attributed to it.

Before the change the cross-location query was unavailable. `test_minor_lesson_budget_filters_unavailable_work_and_preserves_healing_reserve` checks limits including inaccessible offers and insufficient funds.

In `L5_terra_65` at decision 41, the pilot requested the new comparison. It saw two 50-gold alternatives at an 88-gold balance and kept working on its existing job. In `L5_terra_68` the comparison at 52 showed Block at 140 in a mapped guild basement and a projected balance of 98. The pilot went there and [confirmed the quote](block.png). `t00537` (`1aae57aac5be`) verified 98 gold, Block 15 instead of 14, one healing potion retained, and Athletics 33 instead of 32 since the start. The training screen read 0/5 immediately before the purchase.

# AI-202 · Find unlisted quest leads in the game's journal reference

_Formerly H-396._

**Harness / QA Runner, build 135.** A search for Leyawiin in `L5_terra_114` decision 3 found no listed work. In decision 48, an exact guide lookup for Leyawiin Recommendation could only surface the journal and recorded conversation. `L5_terra_112` repeatedly revisited Kurdan, while the Bravil jobs query had no local entries. The curated reference contained 13 jobs. The local game catalog had 343 titled quests.

In self-directed campaigns a local jobs lookup can now return two `possible_leads` per page when the reviewed listings have no local work. Look for introductions, requests and rumors in the opening stage, using the full region name. Skip known, pending, completed and ambiguous titles. An exact guide lookup with no chapter can expose up to two possible variants at the earliest later stage with text. No quest markers, named overrides or scripted decisions. Keep this reference distinct from saved history, checklist completion and judge input. Stage order is a heuristic. It cannot predict conditions or the next event, and first-person language may assume actions never taken.

Rechecking `L5_terra_113_t01332` and `t01947` surfaced Raid on Greyland and Mazoga the Orc. A broad initial match included guild orders and a house purchase. Filtering to potential introductions left no fresh lead on `L5_terra_112_t01435` in Bravil. The separate guide lookup for Caught in the Hunt showed a possible later request for retrieval while the actual journal still required the interview. Neither guide query changed progress.

Both new controls initially failed for absent reference data. Checks cover missing history, pending changes, incorrect saved ordinals, duplicate names, partial place names, unrelated purchases and orders, alternate branches, pagination and existing chapter precedence.

On `L5_terra_115` decisions 46 and 59 the driver received Alves's actual directions for Whom Gods Annoy and a separately labeled hypothetical continuation. The local jobs search reported no reviewed paid match but included possible introductions. The Count later offered the Mazoga assignment. The journal distinguished the assignment from a successful recruitment.

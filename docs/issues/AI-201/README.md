# AI-201 · Remember protective spell practice that became visible after a menu

_Formerly H-395._

**Harness / QA Runner, build 135.** In `L5_terra_111` at decision 14 Terra chose Protect. A [skill notice](notice.png) interrupted the first sample with unchanged magicka. The result `cast_unconfirmed` correctly avoided promising success. After dismissing the message and engaging the bowman, the [effect](active.png) was live in the raw sample at sequence 190, with spell `000A97A7`, code SHLD, magnitude 4 and 18.7167 seconds remaining. The encounter crossed an exterior cell boundary. Decision 17 ended with the [opponent dead](after.png).

From `L5_terra_107_t02806` through `L5_terra_111_t00235` Alteration rose 7 to 8 and Light Armor 24 to 25 while Block usage increased without a full rank. The 18-decision interval had zero major gains and lowest sampled HP of 76%. Previously replaying this interval for practice produced an empty Alteration history. At `L5_terra_113` decision 140 only the earlier book appeared.

Require the selected spell's new timed shield in a complete effect list within the same decision or the next two, before the next checkpoint. Verify actual gains between same-class, same-level saves. Keep observations about the entire interval separate from what caused the gain. A mixed interval no longer assigns decision or money totals to individual activities. No automatic recast. The compact review includes recent practical methods relevant to an unfinished minor skill and the risk of the last verified fight when relevant. It is available on resuming safely, at development review and when a lesson would breach the estimated budget.

The original recording now returns both guarding and protective casting. Controls include absent effects, mismatched or already active spells, late samples, crossing an interior boundary, a new checkpoint, unchanged saved skill progress and completed attribute goals. The focused practice, agenda, vision and opportunity suites passed 155 tests.

The first observation sent in `L5_terra_114` included three intervals of protective casting with three instances of progress and two saved rank gains. Guarding in combat appeared separately with progress in five of six intervals.

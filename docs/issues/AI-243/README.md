# AI-243 · Keep the driver's work priorities visible when searching for jobs

_Formerly H-438._

**Harness / QA Runner, build 135.** `L5_terra_137` put earning money and restocking first on its [planning turn](../AI-241/README.md). At decision 1 the local work list showed the just-postponed investigation, Legacy Lost and an Arena comparison. After checking spare goods the pilot returned to the investigation at decision 3.

Match lower-ranked short goals by exact title. Show the current first goal, relative rank and the driver's stated reason alongside the matching job or guide check. The reason is an estimate owned by the driver. Keep the order, journal and risk information. A first-page local work search with a lower-ranked listing and an active development focus may also show one mapped scouting option. Keep precise title requests focused.

The previous search failed the test in `tests/test_play_jobs.py`. Replayed the first search with the restored `L5_terra_135_t00812` prefix, its next plan, current observation and development focus. The match carried short rank 2 and the reason for deferral. The mapped alternative was Crumbling Mine, estimated 14,839 units to the entrance, 11 containers in the first cell and zero mapped spawns near entry. This gives no assurance of safety, permission, contents or payment. No game defect.

In `L5_terra_138`, from `136_t00470`, decision 2 received the relative rank on the guide check. The outside search at decision 10 returned both the reason and the mine, now 11,443 units away. The driver kept looking for a witness. The extra option reached the model without changing its immediate choice.

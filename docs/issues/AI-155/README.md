# AI-155 · Checking for a contract when planning a journey

_Formerly H-349._

**Harness / QA Runner · fixed locally.** `L5_terra_61` read the guide and saw the missing assignment at decision 82. By decision 90 it was planning a route to Desolate Mine. It checked destinations at 93 and set out at 95. The earned journal at `t01115` still lacked the contract. At 151 the pilot reconsidered, returned to town and accepted the job. `t01498` verified the assignment.

When the pilot names a destination in its note and considers a route or arrives, `opportunities.route_check` looks for one unambiguous matching job title, allowing a leading “The”. A saved journal with no entry can bring up the reference's starting advice again. This never prevents free exploration or claims a location requires a quest.

Replaying the two recorded planning observations returned the missing assignment in both. Before the change neither showed a new check. The `test_job_route_rechecks` control also exercises suppression for conflicting evidence. No evidence yet that a future pilot will act on the advice.

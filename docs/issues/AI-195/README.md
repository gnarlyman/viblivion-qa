# AI-195 · Audit the failed attempt behind an automatic recovery

_Formerly H-389._

**Harness / QA Comparator · fixed locally.** The original `work_review.json` for `20261216_110615_51ee` describes an assisted or operator-controlled attempt. The CLI actually recovered after `L5_terra_106` died. Both launched from `L5_terra_104_t01227` and shared its plan. Before the fix `play investigate --discover-only` rejected all continuations with recovery metadata.

For discovery and work reviews, walk the chain back to the first earned continuation. Read one predecessor's trace at a time. Independently check its launch, session, decisions, physical inputs, receipts, judge, failure evidence, cleanup and active time. Confirm the same build, executable, shim, driver, model, goal revision and walkthrough. Verify time order, remaining turns, wall and virtual time budgets, exact CLI checkpoint selection and the actual failure context visible to the next model. Refuse cycles and chains beyond the CLI limit of three retries. The prompt digest can change between separately audited development attempts. As in the original audit, metadata and logs can establish consistency but cannot authenticate the historical prompt file.

On build 135 the new read-only check of `51ee` reconciled 2,391 records and surfaced three door and four dialogue candidates under the original `NG_models_terra_01` origin. `20261216_110913_65fa` from `L5_terra_101` was still rejected because its goal directions changed between attempts. Unrelated pilot `L5_terra_109` yielded three doors and three dialogue candidates. No historical results were overwritten. This change grants no fresh-start credit, campaign pass or frozen validation status. An unverified failure context, including one needing an unreconstructed objective, still fails closed.

`test_play_recovery_audit.py` includes valid and invalid budget, option, branch, recovery evidence, depth and cycle controls. The targeted recovery, goal and work history suites passed 66 tests. The full suite passed 2,180 tests before further shop changes.

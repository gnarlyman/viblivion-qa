# AI-82 · Requested advice vanished between decisions

_Formerly H-275._

**Harness / QA Runner. Fixed locally.** In `L5_terra_10` on build 135, the driver requested the same guide passage on decisions 15 and 17 in Anvil Mages Guild, then on decisions 78 and 84 in the West Weald Inn. A different lookup between requests displaced the first answer. The driver receives a fresh prompt for each decision. Across the 96-decision trial, calls for repeated lookups with identical answers occupied about 48 seconds, including other types of query. The number of calls a reminder can prevent remains unverified.

[Reference memory](../../../src/vibqa/play/walkthrough.py) retains one requested passage under `walkthrough` for up to six more decisions without extending the expiry each time it is read. The [session](../../../src/vibqa/play/session.py) labels it `recent_request` with the original turn, and clears it on cell changes, new advice, a failed search, quest notifications or a live threat. It cannot advance an ordered tutorial or earn progress. [Controls](../../../tests/test_play_walkthrough.py) verify expiry, replacement, context changes and unchanged reference state.

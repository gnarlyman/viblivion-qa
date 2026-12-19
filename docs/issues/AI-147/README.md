# AI-147 · Job comparisons lacked prior costs

_Formerly H-341._

**Harness / QA Runner · fixed locally** in `play/work_history.py` and `opportunities.py`. Repeated level 2 trials chose a long investigation for its possible payout. The job listings lacked actual experience of the time and resources already spent on it.

The offline miner audits each continuation, parent, decision stream, judge and chain of physical saves. It groups consecutive journal changes to one unique title. Ambiguous updates break the interval. An observed completion notification is tracked separately from the last journal change. Ledger totals include other work between those endpoints. This evidence supplies neither a guaranteed result nor an estimate of the complete quest's duration.

The first [reference](../../../src/vibqa/play/walkthroughs/work_history.json) used build 135 pilots `L5_terra_14`, `_20`, `_28`, `_43`, `_47`, `_51` and `_53`. Nine intervals, one New Game origin. `_45` failed the source audit and is excluded. A script change alone cannot establish that the quest already had a journal entry. A simultaneous update to another quest splits the shopkeeper case. In particular a ten-decision closing stretch cannot be treated as a ten-decision contract. The reference keeps start and end node IDs and digests for rechecking.

In `_43`, `t00328` through `t02774` had 312 decisions, −13 gold and no rank gains. No completion. `_47` had a 350-decision interval with two Security gains including a detour through Crumbling Mine, which illustrates the attribution limit. `_20` had a 273-decision interval in a previously started A Rat Problem with +100 gold, six skill ranks and completion. `tests/test_play_work_history.py` exercises changed builds, classes, levels, unearned gains, malformed records, overlapping updates and the distinction between past experience and current progress.

The first retry `L5_terra_56` from `L5_terra_54_t00307` (`315fef488bc6`) saw the 312-decision interval at decision 3 and went to the guild to find Sabine. The source branch instead began the castle investigation. One comparison does not establish a causal effect.

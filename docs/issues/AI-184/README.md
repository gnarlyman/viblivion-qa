# AI-184 · Remember when an earlier cast spent the last scroll

_Formerly H-378._

**Harness / QA Runner · fixed locally.** A receipt for the previous action ([AI-180](../AI-180/README.md)) is transient. On build 135 `L5_terra_103` decision 64 [cast a scroll](cast.png) and consumed the last Beguile. At 83, [back in the inn](later.png), a search for Charm returned no inventory matches. The journal still described receiving the item. The pilot retraced its steps to look for it.

Replaying the delivered cast with complete inventory samples shows `000150B9` going from 1 to 0 at record 588, sequence 534. Replaying the later search now returns zero current matches plus the earlier debit. Spending a scroll does not establish a hit, an effect or a dialogue outcome.

Retain at most 24 item IDs from actual cast inputs and their adjacent observations on the loaded branch. Show at most three relevant scrolls by name, ID, effect or category, only if a complete current inventory still confirms absence. An item acquired again, a missing sample or a separate branch suppresses the warning. No plans, historical model answers or synthesized action summaries can create a debit.

`tests/test_play_spent.py` first failed on all four searches. It covers those searches and controls for missing input, discontinuous samples, incomplete inventory, non-scroll items, replenishment and a clean branch. Full suite with AI-183 passed 2,080 tests.

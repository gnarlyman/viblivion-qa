# AI-222 · Verify that reading in place leaves theft and bounty unchanged

_Formerly H-416._

**Harness / QA Comparator and Retail Oracle.** [Reading an owned book](../AI-220/README.md) should leave the book and the player's legal standing untouched. With the right skill gain and inventory, a fabricated increase to Items Stolen used to pass both the reading and omission comparisons.

Compare Items Stolen, Current Bounty and Largest Bounty in the two saves. Accept unchanged nonzero values. Missing or changed values fail the check. Both engines and every repetition must agree on the same starting values. Older skill-book captures lack those measurements. The Retail input fingerprint changes for that probe kind alone.

For each [Armorer](../AI-101/README.md) and [Alteration](../AI-173/README.md) trial, reopened the private run summary and the archived `probe_after.ess` and verified the script specification, seed hash and result hash. Recomputed the saved rank, reading credit and inventory check in memory. The archive remains unchanged.

| Private investigation | Retail | Build 135 | Build 151 |
| --- | --- | --- | --- |
| `035ea72ddb90442d9974ac332a0680a3` | 2 reads, 2 omissions | 2 reads, 2 omissions | 2 reads, 2 omissions |
| `682b10ed45e64794b8a75bf1a529e3d4` | 2 reads, 2 omissions | 2 reads, 2 omissions | 2 reads, 2 omissions |

All 24 passed the new checks. Each investigation had one consistent starting state. All three crime counters stayed zero. Incrementing each result counter separately in memory invalidated all 72 altered checks. Unit tests also reject a missing value and inconsistent starting bounties. These older replays verify the comparator. Only the separate build 135 control in AI-220 demonstrated a red pick. No Retail red-book assertion.

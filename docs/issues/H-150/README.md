# H-150: `s_wave4_traps_hinges_oblivion_shaders` Power-Attack Lunge Lands Two Ways on viblivion

| Field | Value |
|---|---|
| **ID** | `H-150` |
| **Domain** | Harness / QA Runner & Scripts (nondeterminism, H-131 family) |
| **Category / Title** | `s_wave4_traps_hinges_oblivion_shaders` Power-Attack Lunge Lands Two Ways on viblivion |
| **Status** | **OPEN** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

At script frame ~6625, after the W + power-attack lunge, the player goes either to x≈1833 (A, matches every Retail capture) or x≈1749–1755 (B, up to 87 u off). Both outcomes occur on every shim sha (e4549781: 4444 B / 4592 A; a7dd and 67d0 mixed) and on builds 53, 63 and 69. Headline A ≈ 92.2–92.6, B ≈ 88.9–89.3 whichever golden is used, so the H-141 rollout's −2.9 was the new runs landing B (7 of 7). Run inputs built from R3724 and R5521 are identical (checked, with today's code and `88028ee`). Next: `--thread-sched` A/B and an `fh` diff at the lunge.

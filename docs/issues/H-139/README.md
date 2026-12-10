# H-139: Retail's Console Output Isn't Captured, So Failed References on Retail Go Unnoticed

| Field | Value |
|---|---|
| **ID** | `H-139` |
| **Domain** | Harness / Retail Oracle / QA Comparator |
| **Category / Title** | Retail's Console Output Isn't Captured, So Failed References on Retail Go Unnoticed |
| **Status** | **OPEN** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

The Retail stand-ins capture no console text. Retail PC1.2.1 `Interface::PrintLine` is at `0x00579B60`; hooking it would change `standins_sha256` and invalidate all goldens. Alternative that works on both engines: compare each script's `ff` IDs with the base forms in the end saves (`saves/*.ess`). That caught silent shifts V#3296, V#3259 and R#3457, which had no console error. It could become a comparator check.

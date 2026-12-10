# H-132: Builds From the Same Source Aren't Byte-Identical

| Field | Value |
|---|---|
| **ID** | `H-132` |
| **Domain** | Harness / builder |
| **Category / Title** | Builds From the Same Source Aren't Byte-Identical |
| **Status** | **OPEN (low)** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Builds 60 and 63 are both `589d9b0` but differ in about 17.5k `.text` bytes; the PDB RVAs match. Only matters if a build-vs-build delta ever has to be traced to code layout.

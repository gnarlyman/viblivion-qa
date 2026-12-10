# ~~H-175: Retail `state.log` `cflags` Has a Heap-Dependent High Byte~~

| Field | Value |
|---|---|
| **ID** | `H-175` |
| **Domain** | Harness / QA Comparator (low) |
| **Category / Title** | Retail `state.log` `cflags` Has a Heap-Dependent High Byte |
| **Status** | ~~**NON-ISSUE — field never compared**~~ |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

The high byte of `cflags` differs between Retail runs with the same input (0x26… vs 0x05… at f1111). `state_diff.py` parses the field; check whether it is compared, and mask the high byte if so. **Checked (2026-12-08):** `state_diff.py` parses `cflags` into the frame record (lines 145, 537, 651) but no comparison reads `.cflags` anywhere in `src/`, so the heap-dependent byte cannot move a score. (`ess_diff.py`'s `cflags` is an unrelated save-record flags variable.) Mask it if it is ever compared.

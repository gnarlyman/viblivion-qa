# ~~H-40: Retail Oracle — Stand-In Rebuilds and Legacy Goldens Defeated the H-33 Freshness Check~~

| Field | Value |
|---|---|
| **ID** | `H-40` |
| **Domain** | ~~Harness / QA~~ |
| **Category / Title** | Retail Oracle — Stand-In Rebuilds and Legacy Goldens Defeated the H-33 Freshness Check |
| **Status** | **RESOLVED IN `viblivion-qa` (`harness/next-fixes`)** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Two gaps. (1) Stand-in builds were not reproducible: two builds of identical source gave four different DLL hashes, so any rebuild would make every golden stale. Added `/Brepro` to compile and link; rebuilds are now byte-identical. (2) Goldens from before `H-33` record no stand-ins and were accepted on start time and script mtime alone, so a stand-in change left them current: after the `H-39` rebuild a sweep reported `missing_retail=1` instead of `63`. Legacy goldens are now trusted only while the stand-ins equal the build recorded by every `H-33`-era capture (`R#1394..R#2036`). With the new DLLs: `0/63` latest goldens current, and the next sweep reported `missing_retail=62` (the 63rd was already recaptured).

## Evidence & References

`build_standins.py`, `retail_oracle.py`; `test_golden_reuse_requires_current_script_and_standins`

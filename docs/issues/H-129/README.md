# H-129: Release Build v0.0.4 (Build 58) Ships No PDB, So the Shim Runs Without the Retail Clock, Load Pause or Face Sampler

| Field | Value |
|---|---|
| **ID** | `H-129` |
| **Domain** | Harness / QA Runner |
| **Category / Title** | Release Build v0.0.4 (Build 58) Ships No PDB, So the Shim Runs Without the Retail Clock, Load Pause or Face Sampler |
| **Status** | **MITIGATED — build 63 = 589d9b0 from source with a PDB** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

`_resolve_pdb_rvas_for_exe` returns `{}` for the release exe (the zip has only `Oblivion64.exe`; the GitHub release has no PDB). The retail clock, load pause, face sampler and full-list `sHarnessShots` RVA are therefore all off (V#4131: `retail_clock_active` and `load_pause_active` false). Shots still land, because every confirmed `sHarnessShots` fits 255 characters (longest 157). Game code differs from build 53 only by #78 (`TES::~TES`, shutdown), so a 58 vs 53 sweep would measure harness configuration, not the merges. Fix: build `589d9b0` from source in a worktree (with a PDB) as the v0.0.4-equivalent reference. **Update:** build **63** `main-589d9b0-v0.0.4-src` was built from source with the same builder as build 53; all 10 PDB RVAs resolve. Full 66-scenario two-pass sweep on the clean harness: build 63 96.445 / 96.485 vs build 53 96.636 / 96.685. **No scenario moved by more than 1 pp in the same direction on both passes**, and 39 of 66 score identically. The mean gap comes from two one-off outliers on build 63 (H-131); without them it is about −0.05. The code delta is only #78 (shutdown). Build 53 had 2 crashes in 132 runs and build 63 none; that is chance (G-53 / G-33 signatures; #78 runs after the G-53 free, so it can't fix it).

# G-161 · Mid-play crash in `SimInterp::CaptureTick` (local perf build 333)

**Game candidate (`viblivion`) / Frame interpolation** · Open · local build only · found 2026-12-20 by dump triage

## Evidence

- Scratch runs V#13441-13468 (2026-12-19 17:59-18:21) from the PR #115 perf-hunt workers on scratch build 333
  `pr115-hotspots-opt-o2`. There were 11 dumps.
- Site: `SimInterp::CaptureTick` (SimInterp.h about 1617-1632), rva `0x1e46e7` and `0x1e0b3a`.
  One dump is in `ScopedPresentation` (SimInterp.h:1908). Stack: [`stack.txt`](stack.txt).
- Only a newer PDB survives. The function name is the same in all 11 dumps, but the line numbers are unsure (inferred).

## Next

Applies only if the perf changes from build 333 go into #115. Rebuild that commit and rerun one of V#13441-13468 to confirm.

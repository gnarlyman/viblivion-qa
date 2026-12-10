# ~~H-29 (`P2`): `AGENTS.md` Lacks Tooling / Throughput Guidance~~

| Field | Value |
|---|---|
| **ID** | `H-29` |
| **Domain** | ~~Harness / QA~~ |
| **Category / Title** | `AGENTS.md` Lacks Tooling / Throughput Guidance |
| **Status** | **RESOLVED IN `viblivion-qa`** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

`AGENTS.md` covers triage, repro and hygiene but says nothing about how to drive the harness efficiently: no `vibqa sweep --parallel-retail/--parallel-viblivion` sizing, `--resume`, `--scenarios`, `compare-builds --no-run`, cached Retail golden reuse, instance budget, or a rule against overlapping sweeps. Agents therefore issue serial one-off `run-viblivion` / `run-ab` calls (see `H-27` utilization)

## Evidence & References

[AGENTS.md](../../../AGENTS.md)

## Detailed Notes (Section D2 — Open Harness / QA / Oracle Items (`H-21`..`H-30`, Strictly in `viblivion-qa`))

- ~~**H-29 (`P2`): `AGENTS.md` Lacks Tooling / Throughput Guidance**~~ — **RESOLVED IN `viblivion-qa`**:
  - **Added `AGENTS.md` §3 "Running the Harness Efficiently":**
    - Batch through `sweep` instead of loops, and use `--resume`.
    - The benchmarked default widths, with a combined cap of `<= 12` viblivion instances.
    - One heavy batch at a time, checking `/api/batches` / `/api/active` first.
    - `compare-builds --no-run`, `serve --workers N` for queued work, and repeating runs before trusting small deltas (`H-31`).
    - Batch cleanup.
  - **Also added to §2:** every upstream PR must link the reproducing `viblivion-qa` scenario script (commit permalink).
  - **Original finding:** `AGENTS.md` covers triage, repro and hygiene but gives no direction on running the harness efficiently. Missing: when to use `vibqa sweep` (with `--scenarios`, `--resume`, `--parallel-*`) instead of serial `run-viblivion` / `run-ab` calls; reusing cached Retail goldens; `compare-builds --no-run`; the host's instance budget; and not launching overlapping sweeps (each sweep sizes its pools independently, so two sweeps double the load; see `H-28`). Fix: add a "Running the harness" section, with the safe width figures from `H-28` once they are measured.

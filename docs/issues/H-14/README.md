# ~~H-14 (`P2`): `--shim` Opt-In PDB Per-Frame Telemetry (`VIBQA_STATE_LOG` / `VIBQA_PDB_RVAS`)~~

| Field | Value |
|---|---|
| **ID** | `H-14` |
| **Domain** | ~~Harness / QA~~ |
| **Category / Title** | `--shim` Opt-In PDB Telemetry (`VIBQA_STATE_LOG` / `VIBQA_PDB_RVAS`) |
| **Status** | **RESOLVED IN `viblivion-qa`** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Added opt-in PDB telemetry (`VIBQA_STATE_LOG`/`VIBQA_PDB_RVAS`), Windows `dbghelp.dll` `_resolve_pdb_rvas_for_exe` (`4/4` RVAs `pPlayer`, `im`, `sky`, `get_form` on local `build\x64\Oblivion.exe`+`.pdb`; `{}` when `.pdb` absent on `<artifacts_root>\builds\release-v0.0.3\Oblivion64.exe`), and `parse_shim_state_jsonl` (`state_diff.py`, `orchestrator.py` v5)

## Evidence & References

[viblivion_runner.py:943-1050](../../../src/vibqa/runners/viblivion_runner.py#L943-L1050), [state_diff.py:415](../../../src/vibqa/compare/state_diff.py#L415), [orchestrator.py:38,83](../../../src/vibqa/compare/orchestrator.py#L38), [vib_sdl2_shim.cpp:1543-1573](../../../tools/vib_shim/vib_sdl2_shim.cpp#L1543-L1573)

## Detailed Notes (Section D — Resolved Harness / QA / Retail Oracle Items (`H-01`..`H-20`, Strictly in `viblivion-qa`))

- ~~**H-14 (`P2`): `--shim` Opt-In PDB Per-Frame Telemetry (`VIBQA_STATE_LOG` / `VIBQA_PDB_RVAS`)**~~ — **RESOLVED IN `viblivion-qa`**: Implemented opt-in PDB telemetry (`VIBQA_STATE_LOG`/`VIBQA_PDB_RVAS`) in [vib_sdl2_shim.cpp:1543-1573](../../../tools/vib_shim/vib_sdl2_shim.cpp#L1543-L1573), Windows `dbghelp.dll` `_resolve_pdb_rvas_for_exe` in [viblivion_runner.py:943-1050](../../../src/vibqa/runners/viblivion_runner.py#L943-L1050) (resolved `4/4` RVAs `pPlayer`, `im`, `sky`, `get_form` on local `build\x64\Oblivion.exe`+`.pdb`, returned `{}` when `.pdb` absent on `<artifacts_root>\builds\release-v0.0.3\Oblivion64.exe`), and `parse_shim_state_jsonl` in [state_diff.py:415](../../../src/vibqa/compare/state_diff.py#L415) + [orchestrator.py:38,83](../../../src/vibqa/compare/orchestrator.py#L38) (`COMPARE_REPORT_CACHE_VERSION = 5`).

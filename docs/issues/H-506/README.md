# H-506 — Sweeps cannot find older builds

- Harness / QA Runner & Scripts (build lookup)
- **Merged** [QA #28](https://github.com/gnarlyman/viblivion-qa/pull/28) (`efe8ade`).
- G-82 bisect · [101-build lookup test](../../../tests/test_default_build.py) passed

Sweeps look up the requested build by ID, including builds older than the latest 100.

During the G-82 bisect, `vibqa sweep --build-id N` reported “Build #N not found” outside the newest 100 builds. Commit `4736ed2` switched the sweep to `get_build_by_id`. The regression test creates 100 newer builds and checks that lookup succeeds before any game starts.

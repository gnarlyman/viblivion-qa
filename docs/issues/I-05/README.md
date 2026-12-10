# ~~I-05 (`P2`): `s_door_exit` (`V#249`) Player Movement Snagging Weye Bridge Pillar (**NON-ISSUE IN `viblivion` -> RECLASSIFIED TO HARNESS / QA `H-11`**)~~

| Field | Value |
|---|---|
| **ID** | `I-05` |
| **Domain** | ~~Needs Triage~~ -> **Harness / QA** |
| **Category / Title** | Scenario Non-Determinism (Aelwin Gate Greeting) |
| **Status** | **RECLASSIFIED -> `H-11` (RESOLVED)** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

`prid 00185fe1` + `disable` inside `s_door_exit.txt` -> `R#359`/`V#360` **`99.99%` state (`0` fails)**

## Evidence & References

[Triage `bef02d22`](conversation://bef02d22-1c95-4a70-9e8d-5056b31f7f65) -> `H-11`

## Detailed Notes (Section C — Triage Results (`I-01`..`I-05`: All `0` Engine Bugs — Crossed Out as `viblivion` Non-Issues))

### ~~I-05 (`P2`): `s_door_exit` (`V#249`) Player Movement Snagging Weye Bridge Pillar~~ (**NON-ISSUE IN `viblivion` -> RECLASSIFIED TO HARNESS / QA `H-11`**)
- **Domain & PR Overlap:** **Harness / QA Issue** — *Scenario Non-Determinism (Aelwin Greeting/Wander Collision & 1-Frame Anchor Sensitivity)*. Persists on `build_id = 11` (`V#316`: `71.26%`, `pc_pos Δ=688.39u`), reproducing identically across `b4`, `b8`, `b10`, `b11`; player movement, Havok collision, [Actor.cpp:9011-9045](https://github.com/new-coke/viblivion/blob/main/src/Oblivion/AI/Actor.cpp#L9011-L9045), and [HighProcess.cpp:9352](https://github.com/new-coke/viblivion/blob/main/src/Oblivion/AI/HighProcess.cpp#L9352) all match vanilla `1.2.0416`.
- **Root Cause (`file:line`):** `AelwinMerowaldRef` (`0x00185FE1`) wanders south across `PGRD 0x0018BC1D` Pt 4->5 in the Weye stone gate, enters `fAIMinGreetingDistance = 150.0f` ([Actor.cpp:16081-16099](https://github.com/new-coke/viblivion/blob/main/src/Oblivion/AI/Actor.cpp#L16081-L16099)), fires `HighProcess::CreateFollownoEscort` ([HighProcess.cpp:1916-1957](https://github.com/new-coke/viblivion/blob/main/src/Oblivion/AI/HighProcess.cpp#L1916-L1957)), and blocks the player inside the gate at `anc=114` (`V#249`, `V#316`) so the `-375` left turns clip the gate pillar (`V#40` passed within `0.68u` of Retail when Aelwin wandered left).
- **Visual Evidence:** [i05_s_door_exit_gate_snag.png](<local_artifact>).

---

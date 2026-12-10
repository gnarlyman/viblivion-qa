# ~~G-40: AI / Combat — Oblivion Plane Scamp Engages Only on Retail (`s_oblivion_plane`)~~

| Field | Value |
|---|---|
| **ID** | `G-40` |
| **Domain** | Game Issue (candidate) |
| **Category / Title** | AI / Combat — Oblivion Plane Scamp Engages Only on Retail (`s_oblivion_plane`) |
| **Status** | ~~**NON-ISSUE (game) — not a knockdown; RNG / thread-order engagement (G-43 / H-81 family); scenario pinned by H-85**~~ |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Worker w6: Retail R#598, R#2143, R#2396 all end at (69301, 53395) with combat 2; every viblivion run (V#2007, V#2080, V#2206, V#2689) ends at (69396, 53268) with combat 1. Tracks agree within 6 u until ~frame 2670; on Retail a Scamp closes in and the player is deflected and slides ~100 u. PR #74 may explain the slide, not the Scamp's approach. **Re-check (2026-12-08, worker abb9):** not deterministic on build 53. `V#2913` (build 53, old shim) engages like Retail: combat 2, end (69365, 53291), Scamp grappling at f2707. On viblivion the first Scamp is down by f2519 in 10 of 11 runs checked (8 older runs on builds 16/37, `V#3030`, `V#3248`); it is still standing on Retail (`R#2143`, `R#2396`; Retail is deterministic, so that is one sample). The 'companion' in the shots is the player in third person. **Suspected, unproven:** an early knockdown or fatigue on the attacking Scamp against a `tgm` player (G-34 family); no code path identified. Next step: a probe that spawns a Scamp beside a `tgm` player, with shots every 10 frames on both engines. The H-83 shim fix did not change the pattern (`V#3248` ≈ `V#3097`).

## Evidence & References

**Resolved (2026-12-08, worker ad13):** the 'downed Scamp' is a pre-placed corpse, `DEADCreatureHorsePaint` (ACRE `0000A3B5`, base `0018AD8A`, at (68954.7, 53739.2)), and it is present on both engines. In f2519 crops of `R#2143`, `R#3252`, `V#3248`, `V#3257` and `V#2913`, the Scamp stands in front of it or beside it. Nothing is knocked down. Probe `s_g40_scamp_state_probe` (golden `R#3268`): the leveled spawn `0004E61F` (`LL1DaedraLvl100` → `CreatureScampStunted`) reads the same on both engines at all three read points (editor spot, knocked state 0, not in combat, `GetDetected` 0), so the attacker is a different actor (not identified). Whether a Scamp engages varies on build 53: `V#3277` engages like Retail, `V#3282` does not, and with `--thread-sched` `V#3285` / `V#3289` repeat each other (fire only, no grapple). Suspected cause: `Random()` / thread order changes wander points and detection (`HighProcess::ComputeRandomPoint` `HighProcess.cpp:2745`, Retail `0x0062E5F0`; not compared, since nothing points to a defect). No `Oblivion64.exe` defect shown; G-34 does not apply. The probe also found H-87.

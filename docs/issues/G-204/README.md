# G-204: Crash on quit or reload when an actor's package pointed at something already deleted

| Field | Value |
| --- | --- |
| **ID** | `G-204` |
| **Found by** | Scenario `s_mod_b_creature_diversity`, 3 of 3 runs: `V#14252`, `V#14282`, `V#14422`, 2026-12-25 |
| **Domain** | Game Issue (`viblivion`) / Shutdown, AI packages |
| **Build** | 368, `e84740fb87b3390d28dff08ac8a088111b85ac37` |
| **Fix** | [gnarlyman/viblivion#85](https://github.com/gnarlyman/viblivion/pull/85) with #56 (the PR stays open until it goes upstream) |
| **Status** | **FIXED.** 11 of 11 clean runs on builds 369 to 377. All added lines of #85 are in the source of build 385 too, no run of the scenario there yet. |

Access violation (`0xC0000005`) at `Oblivion64.exe+0x1799b0`, after all shots and the save were done:

```text
TESObjectREFR::SetTargeted        TESObjectREFR.cpp:835
CombatController::ClearTargetList CombatController.cpp:2963
CombatController::~CombatController
Actor::EndInterruptPackage        Actor.cpp:8010
Actor::~Actor                     Actor.cpp:11108
```

**Cause:** while the game clears its data, an actor ends its package and restores the target saved with it. The target was deleted a moment before.

**More:** section 2.1 of `docs/reports/mod_parity_physics_and_native_conflicts_2026-12-25.md`.

**Dumps:** `F:\ViblivionQA\dumps\kept\vib_run_14252`, `vib_run_14282`, `vib_run_14422`

### Classification
- **Domain:** Game Issue — Vanilla engine bug (`AI/Combat/Physics`, `RAW_PTR_LIFETIME` / `TEARDOWN_ORDER`, `PB-012`)
- **PR Relation:** `OVERLAPS_OPEN_PR(fork#41)_STILL_PRESENT` (`fork#41` fixes `G-156` at `Actor.cpp:10555-10560` only, leaving `:10541-10542` unfixed)

### Root Cause
In `Actor::Resurrect` (`src/Oblivion/AI/Actor.cpp:10534-10545`), the `abGetupResurect` branch unconditionally executes `GetCharController()->SetPosition(GetLocationOnReference())` (`:10541`) and `pCurrentProcess->SetCharController(0)` (`:10542`) right before recreating Havok state via `InitHavok()` (`:10543`) and checking `if (pCurrentProcess)` (`:10544`). Because `Resurrect(..., false)` replaces `pCurrentProcess` with a fresh `HighProcess`/`MiddleHighProcess` whose `spCharController` is `0` (`MiddleHighProcess.cpp:5409`) until a later `UpdateHighList` frame calls `InitHavok()`, invoking `Resurrect(..., true)` (`resurrect 1`) while `spCharController == 0` dereferences null.

### Standalone Reproduction (`Oblivion64.exe`)
1. From any save or new game in `Oblivion64.exe` (no mods), open the console near any loaded NPC.
2. Run `prid <npc_refid>`, then `resurrect`, then `resurrect 1` before closing the console.
3. Observe immediate `0xC0000005` crash at `Actor.cpp:10541`.

### Recommended Fix
Null-guard `GetCharController()` at `Actor.cpp:10541` and `pCurrentProcess` at `Actor.cpp:10542` prior to `InitHavok()`.

- **Audit Unit / Packet:** `AU-1C-2-1` / `PKT-w71c2b-01` (`origin/main` @ `81c0ecd`, Wave 7 `Helium -> Neon -> Carbon`, Playbook `v1.5`)
- **Cross-Reference:** Distinct `abGetupResurect` null dereference (`Actor.cpp:10541-10542`); `ExtraPackage` UAF at `Actor.cpp:10555-10560` is already tracked in [`G-156`](../G-156/README.md) (`fork#41`).
- **Status:** **OPEN_REPRO_DEFERRED** — 2 attempts (`vib_run_4` hit unrelated `ParallaxShader.cpp:3305` on `player.moveto 00185FE1`; `vib_run_9` direct `prid 00185FE1; resurrect; resurrect 1` in Weye exited `0`); `OVERLAPS_OPEN_PR(fork#41)_STILL_PRESENT`.

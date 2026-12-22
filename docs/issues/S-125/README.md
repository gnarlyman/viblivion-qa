### Summary
`Actor::MovetoLow` (`src/Oblivion/AI/Actor.cpp:4561-4595`) assumes `this->pCurrentProcess` remains non-null across `MagicTarget::Dispel()` (`:4561`, which runs `ScriptEffect::Finish`) and `RunScript()` (`:4568`, which runs `Begin OnDeath`). If either script calls `Disable` on the actor, `TESObjectREFR::Disable` (`TESObjectREFR.cpp:6075-6090`) deletes `pCurrentProcess` and sets `pCurrentProcess = nullptr`, causing an immediate `0xC0000005` null dereference on return at `:4567` (`FinishDying`), `:4570` (`GetProcessLevel`), or `:4578` (`pCurrentProcess->pCurrentPackage`).

### Classification
- **Domain:** Game Issue (AI / Process Teardown Reentrancy — `PB-012`, `RAW_PTR_LIFETIME`, `TEARDOWN_ORDER`)
- **Severity:** HIGH

### Standalone Repro (`Oblivion64.exe`)
1. Load a minimal `.esp` placing a persistent NPC with a scripted spell/ability (`Begin ScriptEffectFinish` -> `Disable` -> `End`) or object script (`Begin OnDeath` -> `Disable` -> `End`).
2. Approach the NPC so it enters High process.
3. For `ScriptEffectFinish`, run `coc TestingHall` in console (or for `OnDeath`, run `<npcRef>.kill` followed immediately by `coc TestingHall` before unpausing console).
4. Observe `0xC0000005` in `Actor::MovetoLow` at `Actor.cpp:4578`.

### Fix & Ripple Scope
Re-check `pCurrentProcess` / `IsDisabled()` after synchronous script-dispatching calls in `Actor::MovetoLow` (`:4561-4595`) and sibling transitions `MovetoMiddleLow` (`:4671-4703`) and `MovetoMiddleHigh` (`:6250-6295`), ensuring disabled actors abort process creation cleanly.

- **Audit Unit / Packet:** `AU-1C-2-1` / `PKT-w71c2a-05` (`origin/main` @ `81c0ecd`, Wave 7 `Helium -> Neon -> Carbon`, Playbook `v1.5`)
- **PR Relation:** `NONE`

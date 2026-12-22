### Summary
In `Actor::UpdateTimedSystems` (`src/Oblivion/AI/Actor.cpp:4971-4979`), `UpdateMagic(fdelta)` ticks `ScriptEffect` callbacks (`ScriptEffectStart`/`Update`/`Finish`). If a script calls `Disable` on a live actor, `TESObjectREFR::Disable` deletes and nulls `this->pCurrentProcess` while `!IsDead(false)` remains `true`. Line 4979 then evaluates an inverted null guard:
```cpp
if ((pCurrentProcess->GetMoveMode() & 0x200) && pCurrentProcess && (pCurrentProcess->GetMoveMode() & 0xF))
```
dereferencing `pCurrentProcess->GetMoveMode()` *before* checking `pCurrentProcess`, causing a `0xC0000005` crash.

### Classification
- **Domain:** Game Issue (AI / Magic Script Reentrancy — `PB-012`, `RAW_PTR_LIFETIME`)
- **Severity:** HIGH

### Standalone Repro (`Oblivion64.exe`)
1. Load a minimal `.esp` defining a spell with `Begin ScriptEffectUpdate` -> `Disable` -> `End`.
2. Give the spell to the player (`player.addspell <FormID>`) and cast it on any live NPC.
3. Observe `0xC0000005` in `Actor::UpdateTimedSystems` at `Actor.cpp:4979`.

### Fix & Ripple Scope
Place the `pCurrentProcess != nullptr` check ahead of `pCurrentProcess->GetMoveMode()` at `Actor.cpp:4979`, and audit the remainder of `Actor::UpdateTimedSystems` (and its caller tick) so an actor disabled mid-`UpdateMagic`/`UpdateCombat` exits cleanly without further `pCurrentProcess` dereferences.

- **Audit Unit / Packet:** `AU-1C-2-1` / `PKT-w71c2a-07` (`origin/main` @ `81c0ecd`, Wave 7 `Helium -> Neon -> Carbon`, Playbook `v1.5`)
- **PR Relation:** `NONE`

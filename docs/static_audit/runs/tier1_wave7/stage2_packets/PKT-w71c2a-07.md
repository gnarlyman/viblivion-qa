## EVIDENCE_PACKET: PKT-w71c2a-07

### 1. Header & Dedup Metadata
- **Packet ID:** `PKT-w71c2a-07`
- **Source Lead(s):** `L-w7-1c2a-12`
- **Slice / Audit Unit:** `AU-1C-2a` / `AU-1C-2-1`
- **Primary Location:** `src/Oblivion/AI/Actor.cpp:4971-4979` (`Actor::UpdateTimedSystems`)
- **Bug Class & Severity:** `PB-012` (`HIGH`)
- **Invariant Axes:** `RAW_PTR_LIFETIME`
- **Dedup / Open PR Status:** `NONE` (distinct from `G-154..G-183` and `S-1..S-108`; untouched by `fork#16`, `fork#41`, `fork#43`, `#115`)

### 2. Defect Claim & Violated Invariant
`Actor::UpdateTimedSystems` (`Actor.cpp:4958-4980`) calls `UpdateMagic(fdelta)` at line `:4971`, checks `if (!IsDead(false))` at `:4972`, and then executes the reversed null check at line `:4979`:
`if ((pCurrentProcess->GetMoveMode() & 0x200) && pCurrentProcess && (pCurrentProcess->GetMoveMode() & 0xF))`
dereferencing `pCurrentProcess` **before** testing `&& pCurrentProcess`. `UpdateMagic(fdelta)` ticks active `MagicTarget` effects synchronously, invoking `ScriptEffect::Update` (`ScriptEffect.cpp:68`) and `ScriptEffect::Finish` (`ScriptEffect.cpp:52`). Any spell effect script executing `Disable` on a live actor calls `TESObjectREFR::Disable()` (`TESObjectREFR.cpp:6089`), which deletes `pCurrentProcess` and sets `pCurrentProcess = 0`. Control returns to `Actor::UpdateTimedSystems` while `!IsDead(false)` is still true, and line `:4979` immediately faults (`0xC0000005`) calling `((BaseProcess*)0)->GetMoveMode()`.

### 3. Verbatim Primary & Multi-Hop Code Slices (`var\audit_tree\`)
**Primary (`src/Oblivion/AI/Actor.cpp:4958-4981`):**
```cpp
void Actor::UpdateTimedSystems(float afClockTime)
{
    float fdelta = afClockTime - fLastUpdate;
    if (this->fLastUpdate > afClockTime || this->fLastUpdate < 0.0f)
    {
        fLastUpdate = afClockTime;
        fdelta = 0.0f;
        if (afClockTime > 0.0f && afClockTime < 0.3f)
        {
            fLastUpdate = 0.0f;
            fdelta = afClockTime;
        }
    }
    UpdateMagic(fdelta);
    if (!IsDead(false))
    {
        if (GetCombatController() && (!pPlayer->GetInChargen() || !pPlayer->IsSleepingorResting()))
        {
            UpdateCombat(fdelta);
            m_Extra.IncrementFriendHitTimer(this);
        }
        if ((pCurrentProcess->GetMoveMode() & 0x200) && pCurrentProcess && (pCurrentProcess->GetMoveMode() & 0xF))
        {
```

**Multi-Hop Callees:**
- `src/Oblivion/Magic/ScriptEffect.cpp:52-73`:
  ```cpp
  void ScriptEffect::Finish()
  {
      if (pScript)
      {
          if (!pSaveLoadGame->GetSaveGameLoading() || pSaveLoadGame->GetIniting())
              this->pScript->RunScriptEffectFinish(pTarget->GetTargetStatsObject(), pEffectLocals);
      }
      ...
  }
  void ScriptEffect::Update(float afSecondsElapsed)
  {
      if (pScript)
          this->pScript->RunScriptEffectUpdate(pTarget->GetTargetStatsObject(), pEffectLocals, afSecondsElapsed);
  }
  ```
- `src/TESShared/TESObjectREFR.cpp:6086-6089` (`TESObjectREFR::Disable`):
  ```cpp
            if (((MobileObject*)this)->GetCurrentAIProcess())
                delete ((MobileObject*)this)->GetCurrentAIProcess();
            ((MobileObject*)this)->pCurrentProcess = 0;
  ```

### 4. Defense-Counsel Counter-Evidence Check (`FP-001..FP-013`)
- **`FP-003` (Dead preprocessor branch):** Active unconditional code in `Oblivion64.exe`.
- **`FP-004` (Caller-enforced invariant):** Disproven. Although callers (`Actor::Process:4906`, `PlayerCharacter.cpp:1557, 5753`, `ProcessLists.cpp:3682`) enter `UpdateTimedSystems` with `pCurrentProcess != nullptr`, `UpdateMagic(fdelta)` at `:4971` synchronously runs `ScriptEffect::Update`/`Finish` on the actor, which can legitimately call `Disable` (nulling `pCurrentProcess`) right before `:4979`. Line `:4979`'s own `&& pCurrentProcess` proves the author intended to guard against null `pCurrentProcess` here and wrote the operands in the wrong order.
- **Honest scope pruning:** Stage-1's companion claim on `Actor::UpdateCombat` (`Actor.cpp:4494`) is currently guarded by `Actor.cpp:4470` (`if (... || GetTarget()->GetDisabled() || GetTarget()->GetDelete()) return;`), since all runtime `pCurrentProcess = 0` sites occur on `Disable()`/`Delete`/dtor. Only `Actor::UpdateTimedSystems:4979` is asserted here.

### 5. Minimal Stage-4 Runtime Repro Sketch
1. Launch `Oblivion64.exe` with a minimal `.esp` containing a targeted spell with a `ScriptEffect` (`Begin ScriptEffectUpdate; Disable; End` or `Begin ScriptEffectFinish; Disable; End` with 1 s duration).
2. Add the spell to the player (`player.addspell <XX000800>`) and cast it on any nearby live NPC.
3. On the next `Actor::Process` -> `Actor::UpdateTimedSystems` tick (`UpdateMagic` runs the script effect -> `Disable` nulls `pCurrentProcess`), observe deterministic `0xC0000005` null deref AV at `Actor.cpp:4979` (`pCurrentProcess->GetMoveMode()`).

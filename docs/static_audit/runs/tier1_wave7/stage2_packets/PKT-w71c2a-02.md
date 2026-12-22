## EVIDENCE_PACKET: PKT-w71c2a-02

### 1. Header & Dedup Metadata
- **Packet ID:** `PKT-w71c2a-02`
- **Source Lead(s):** `L-w7-1c2a-03`
- **Slice / Audit Unit:** `AU-1C-2a` / `AU-1C-2-1`
- **Primary Location:** `src/Oblivion/AI/Actor.cpp:6948-6951` and `src/Oblivion/AI/Actor.cpp:7026-7028` (`Actor::AttackHandling`)
- **Bug Class & Severity:** `PB-004` (`HIGH`)
- **Invariant Axes:** `BUFFER_ARITHMETIC`
- **Dedup / Open PR Status:** `NONE` (distinct from `G-166`/`S-93` which are in `MagicShaderHitEffect` and `InventoryChanges`; untouched by `fork#16`, `fork#41`, `fork#43`, `#115`)

### 2. Defect Claim & Violated Invariant
`Actor::AttackHandling` contains two deterministic memory-safety defects:
1. **Unbounded stack `sprintf` overflow (`Actor.cpp:6948-6950`):** When the player lands a sneak attack (`IsPc()`), `sprintf(buffer, "%s%d%s", sSuccessfulSneakAttackMain.uValue.str, (SInt32)sneakMult, sSuccessfulSneakAttackEnd.uValue.str)` writes two mod-editable GMST strings into a fixed 300-byte stack buffer `char buffer[300]` with no length bound. Any `.esp` GMST override or OBSE `SetGameSetting` whose combined output exceeds 299 bytes smashes the stack and trips `/GS` (`0xC0000409`).
2. **Format-string argument count & type mismatch (`Actor.cpp:7026-7028`):** When melee Reflect Damage triggers and `CombatController::GetShowVerboseMessages()` is enabled (toggled via console command `ToggleVerbose` / `TESScriptFunctions.cpp:6203`), `Interface::PrintLine("%.20s reflected %.1f points of %s damage to %.20s!", GetFullName(), ActorValue::GetActorValueName(ActorValue::HEALTH), target->GetFullName());` specifies **4** format conversions (`%.20s`, `%.1f`, `%s`, `%.20s`) but passes only **3** arguments (omitting `reflected`). The `const char*` `"Health"` is consumed as `%.1f`, `target->GetFullName()` is consumed as `%s`, and the 4th specifier `%.20s` reads an unpassed stack/register slot as a `const char*` pointer, triggering a `0xC0000005` AV.

### 3. Verbatim Primary & Multi-Hop Code Slices (`var\audit_tree\`)
**Primary Site 1 (`src/Oblivion/AI/Actor.cpp:6946-6953`):**
```cpp
            if (IsPc())
            {
                char buffer[300];
                sprintf(buffer, "%s%d%s", sSuccessfulSneakAttackMain.uValue.str, (SInt32)sneakMult,
                    sSuccessfulSneakAttackEnd.uValue.str);
                Interface::ShowText(buffer, 0, 1, -1.0f);
            }
```

**Primary Site 2 (`src/Oblivion/AI/Actor.cpp:7015-7030`):**
```cpp
    if (!arrow && target->GetActorValue(ActorValue::REFLECT_DAMAGE) > 0)
    {
#if OBLIVION_VERSION < OBLIVION_1_2_0214
        float reflectPercent = target->GetActorFloatValue(ActorValue::REFLECT_DAMAGE) / 100.0f;
#else
        float reflectPercent = target->GetActorFloatValue(ActorValue::REFLECT_DAMAGE) / 100.0;
#endif
        float reflected = reflectPercent * damage;
        if (reflected > 0.0f)
        {
            DoDamage(reflected, 0.0f, target);
            damage -= reflected;
            if (CombatController::GetShowVerboseMessages())
                Interface::PrintLine("%.20s reflected %.1f points of %s damage to %.20s!", GetFullName(), ActorValue::GetActorValueName(ActorValue::HEALTH),
                    target->GetFullName());
        }
    }
```

**Console Toggle Caller (`src/TESShared/TESScriptFunctions.cpp:6201-6206`):**
```cpp
bool Script::ToggleVerboseFunction(SCRIPT_FUNCTION_ARGS)
{
    CombatController::SetShowVerboseMessages(CombatController::GetShowVerboseMessages() ? false : true);
    Interface::PrintLine("Verbose messages %s", CombatController::GetShowVerboseMessages() ? "shown." : "hidden.");
    return true;
}
```

### 4. Defense-Counsel Counter-Evidence Check (`FP-001..FP-013`)
- **`FP-003` (Dead preprocessor branch):** Both sites compile unconditionally on `Oblivion64.exe`.
- **`FP-004` (Caller-enforced invariant):** Disproven for both sites. GMST `sSuccessfulSneakAttackMain` / `sSuccessfulSneakAttackEnd` are ordinary string GMSTs freely overridden by `.esp` plugins or OBSE `SetGameSetting` (same proven vector as `G-166` / `S-93`). `ToggleVerbose` is a live built-in console command directly flipping `CombatController::bShowVerboseMessages`.
- **Honest scope pruning:** Secondary Stage-1 notes regarding `target->pCurrentProcess` (`:6937`, `:7053`) and `GetAnimation()` (`:6962`) are not asserted as primary crashes because melee/arrow `AttackHandling` callers (`Actor.cpp:14893, 14910`, `ArrowProjectile.cpp:2173`) operate on active High-process 3D actors with live `pCurrentProcess` and `Animation`.

### 5. Minimal Stage-4 Runtime Repro Sketch
**Repro A (Stack overflow, `:6949`):**
1. Load `Oblivion64.exe` with a minimal `.esp` setting GMST `sSuccessfulSneakAttackMain` to a 320-byte ASCII string (or set via OBSE `SetGameSetting`).
2. Crouch behind any NPC (undetected) and land a melee or bow sneak attack.
3. Observe deterministic `/GS` stack buffer overrun (`0xC0000409`) in `Actor::AttackHandling`.

**Repro B (Format-string crash, `:7027`, vanilla zero-mod):**
1. In `Oblivion64.exe` from any save, open console and run `ToggleVerbose` (`tv` / `ToggleVerbose`).
2. Select a nearby NPC and give them Reflect Damage (`<ref>.modav ReflectDamage 50` or equip a vanilla Reflect Damage ring).
3. Strike the NPC with a melee weapon; observe `0xC0000005` AV inside `Interface::PrintLine` / `vsnprintf` reading the unpassed 4th `%.20s` pointer.

---

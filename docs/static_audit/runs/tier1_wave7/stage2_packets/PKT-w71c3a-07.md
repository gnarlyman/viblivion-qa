## EVIDENCE_PACKET: PKT-w71c3a-07

### (1) Header & Dedup Metadata
- **Packet ID:** `PKT-w71c3a-07`
- **Source Lead(s):** `L-w7-1c3a-08`
- **Rule / Axes / Severity:** `PB-004` | `BUFFER_ARITHMETIC`, `RAW_PTR_LIFETIME` | `HIGH`
- **Target Symbol & Exact `81c0ecd` Lines:** `PlayerCharacter::CleanOrphanedMagicModifiers` (`src/Oblivion/AI/PlayerCharacter.cpp:1910-1938`), callers `Actor::FinishInitLoadGame` (`src/Oblivion/AI/Actor.cpp:5866`) and `PlayerCharacter.cpp:8074`; `EffectItem::Load` (`src/TESShared/Magic/EffectItem.cpp:527-546`); `ShieldEffect::LoadGame` (`src/Oblivion/Magic/ShieldEffect.cpp:136-141`); `ActorValue::VALUE_NONE = -1` (`src/TESShared/ActorValue.h:140`)
- **Line Shifts vs Stage-1:** `1910-1938` (Stage-1 `1901-1930`).
- **Open PR / Dedup Status:** `NONE`.

### (2) Defect Claim & Violated Invariant
`PlayerCharacter::CleanOrphanedMagicModifiers` (`:1910-1938`) rebuilds `float RebuiltList[0x48]` on the stack from active recoverable `ValueModifierEffect`s, checking signed `SInt32 actorValue` ONLY against the upper bound (`if (actorValue < 0x48)`) with **no lower-bound check (`actorValue >= 0`)** at both `:1930` (`EffectItem::data.iActorValue`) and `:1936` (`ShieldEffect::GetAdditionalActorValue()`):
- `EffectItem::Load` (`EffectItem.cpp:534-545`) loads `EffectItemData` verbatim from an `.esp` `EFIT` chunk without validating `data.iActorValue >= 0` (and only overwrites `data.iActorValue` when `FIXED_ACTOR_VALUE` is set; non-fixed `ValueModifierEffect`s like Fortify/Drain Attribute/Skill preserve any negative 32-bit `iActorValue`, including `ActorValue::VALUE_NONE == -1` or arbitrary negative offsets like `-100`).
- Crucially, when `data.iActorValue == -1` (`ActorValue::VALUE_NONE`), `PlayerCharacter::MagicModActorValue` (`:1105`) and `AlterModifier` (`:721`) explicitly guard `if (aiWhich != ActorValue::VALUE_NONE)` so casting the spell succeeds cleanly—then on the next save-load (`Actor::FinishInitLoadGame:5866`) or fast-travel/teleport (`PlayerCharacter.cpp:8074`), `CleanOrphanedMagicModifiers` evaluates `-1 < 0x48` as **true** and executes `RebuiltList[-1] += peffect->GetMagnitude();` (out-of-bounds stack write below `RebuiltList`, or arbitrary negative stack corruption for larger negative `.esp` `iActorValue` or `.ess`-loaded `ShieldEffect::eAdditionalActorValue` at `ShieldEffect.cpp:140`).
- Sibling `PlayerCharacter::GetModifier` (`:3651`), `GetActorValue` (`:1319`), `GetActorFloatValue` (`:981`), `AlterModifier` (`:721`), `MagicModActorValue` (`:1105`), and `ScriptModActorValue` (`:1400`) also index `[0x48]` arrays without full `>= 0 && < 0x48` bounds checks.

### (3) Verbatim Primary & Multi-Hop Code Slices (`var\audit_tree\` @ `81c0ecd`)
```cpp
// src/Oblivion/AI/PlayerCharacter.cpp:1910-1939 (PlayerCharacter::CleanOrphanedMagicModifiers)
void PlayerCharacter::CleanOrphanedMagicModifiers()
{
    float RebuiltList[0x48];
    memset(RebuiltList, 0, sizeof(RebuiltList));
    for (BSSimpleList<ActiveEffect*>* plist = GetActiveEffectList();
         plist && plist->GetItem(); plist = plist->m_pkNext)
    {
        ActiveEffect* peffect = plist->GetItem();
        if (!dynamic_cast<ValueModifierEffect*>(peffect))
            continue;
        ShieldEffect* pshieldEffect;
        if ((peffect->GetEffectItem())->data.iEffectID == 'HSIF' || (peffect->GetEffectItem())->data.iEffectID == 'HSIL' || (peffect->GetEffectItem())->data.iEffectID == 'HSRF')
            pshieldEffect = (ShieldEffect*)peffect;
        else
            pshieldEffect = 0;
        if (peffect->GetSpellType() == MagicSystem::ABILITY)
            continue;
        if (!(peffect->GetEffectItem())->GetEffectSetting()->IsFlagSet(EffectSetting::RECOVER))
            continue;
        SInt32 actorValue = (peffect->GetEffectItem())->data.iActorValue;
        if (actorValue < 0x48)
            RebuiltList[actorValue] += peffect->GetMagnitude();
        if (pshieldEffect)
        {
            actorValue = pshieldEffect->GetAdditionalActorValue();
            if (actorValue < 0x48)
                RebuiltList[actorValue] += peffect->GetMagnitude();
        }
    }
    memcpy(MagicActorValueModifiers, RebuiltList, sizeof(RebuiltList));
}

// src/TESShared/Magic/EffectItem.cpp:533-546 (EffectItem::Load — raw unchecked iActorValue)
        memset(&data, 0, sizeof(data));
        apFile->GetChunkData(&data, sizeof(data));
        pEffectSetting = EffectSettingCollection::GetEffectSetting(GetEffectID());
        ...
        else
        {
            if (pEffectSetting->IsActorValueUsed() && pEffectSetting->IsFlagSet(EffectSetting::FIXED_ACTOR_VALUE))
                data.iActorValue = (ActorValue::Index)pEffectSetting->GetAssociatedItemID();

// src/Oblivion/Magic/ShieldEffect.cpp:136-141 (ShieldEffect::LoadGame — raw unchecked SInt32)
void ShieldEffect::LoadGame(Actor* apActor)
{
    ActiveEffect::LoadGame(apActor);
    if (pSaveLoadGame->GetCurrentVersion() >= 0x6E)
    pSaveLoadGame->LoadGameData(&eAdditionalActorValue, 4);
}

// src/TESShared/ActorValue.h:140
        VALUE_NONE = -1,
```

### (4) Defense-Counsel Counter-Evidence Check (`FP-001..FP-013`)
- None of `FP-001..FP-013` apply. `actorValue` is explicitly typed signed `SInt32` (`:1929`), so negative values pass `actorValue < 0x48`. `MagicModActorValue:1105` guards `!= VALUE_NONE` (`-1`), proving an active `ValueModifierEffect` with `iActorValue == -1` survives `Start()` and reaches `CleanOrphanedMagicModifiers()`.

### (5) Minimal Stage-4 Runtime Repro Sketch
1. Create a minimal `.esp` defining a Self-target Fortify Attribute (`FOAT`) spell (`duration = 60`, `magnitude = 10`) whose `EFIT.iActorValue` is `-1` (or `-4096` to immediately hit an unmapped stack guard page).
2. Load the `.esp` in `Oblivion64.exe`, cast the spell (`player.cast <spellID> player`), and trigger `CleanOrphanedMagicModifiers` via fast-travel or `save test_av` -> `load test_av`.
3. **Expected failure:** Out-of-bounds stack write to `RebuiltList[actorValue]` at `PlayerCharacter.cpp:1931` (`0xC0000005` write AV for large negative `iActorValue`, or corrupted local stack frame for `-1`).

---

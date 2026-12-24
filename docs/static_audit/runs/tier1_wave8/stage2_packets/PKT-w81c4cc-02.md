## EVIDENCE_PACKET: PKT-w81c4cc-02

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81c4cc-02`
- **Merged Stage-1 Leads:** `["w8_1c4_cc-L03"]`
- **Playbook Rule & Axes:** `PB-004`, `PB-005` (`BUFFER_ARITHMETIC`, `X64_PORT_ABI`)
- **Primary Location & Symbol:** `src/Oblivion/AI/CombatController.cpp:4614-4629` (`CombatController::CheckDiseaseTransfer`)
- **Impact Class:** `HEAP_STACK_OVERFLOW`
- **`pr_relation`:** `NONE` *(No open upstream or fork PR touches `CombatController.cpp`; resolves `RIP-399` GMST/verbose audit for `CombatController.cpp`.)*

### Block 2: Defect Claim & Violated Engine Invariant
Stack buffers formatted from plugin-controlled `FULL` names and `GMST` strings must enforce buffer bounds via `snprintf`/`_snprintf_s`. `CombatController::CheckDiseaseTransfer` (`CombatController.cpp:4624-4625`) uses unbounded `sprintf(szBuffer, "%s %s", sContractedDisease.uValue.str, pDiseaseMagic->pMagicItem->GetFullName())` into a fixed 256-byte stack buffer `char szBuffer[0x100]`. Neither `TESFullName::LoadFullNameChunk` nor GMST string loading caps lengths below 256 bytes, so any mod/localization where `strlen(sContractedDisease) + 1 + strlen(diseaseName) + 1 > 256` deterministically smashes the stack (`0xC0000409` `/GS` security cookie fault) during normal melee combat with a diseased creature or NPC.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

```cpp
// src/TESShared/MenuGamesettings.cpp:1486
SettingT<GameSettingCollection> sContractedDisease("sContractedDisease", "You have contracted");
```

```cpp
// src/Oblivion/AI/CombatController.cpp:4614-4629
void CombatController::CheckDiseaseTransfer(Actor* apTarget)
{
    if (pDiseaseMagic && apTarget && apTarget->IsPc())
    {
        float ftransferChance = MagicFormulas::CalcDiseaseTransferChance(apTarget->GetActorValue(ActorValue::RESIST_DISEASE));
        int idieRoll = Random() % 100;
        if (!(ftransferChance < idieRoll) && !((MagicTarget*)apTarget)->IsSpellTarget(pDiseaseMagic->pMagicItem)
            && apTarget->AddSpell(dynamic_cast<SpellItem*>(pDiseaseMagic->pMagicItem)) && apTarget->IsPc())
        {
            pPlayer->IncMiscStat(PlayerCharacter::MSL_DISEASES_CONTRACTED, 1);
            char szBuffer[0x100];
            sprintf(szBuffer, "%s %s", sContractedDisease.uValue.str, pDiseaseMagic->pMagicItem->GetFullName());
            Interface::ShowText(szBuffer, 0, 1, 3.0f);
        }
    }
}
```

```cpp
// src/Oblivion/AI/Actor.cpp:6890-6894 (Live melee hit caller)
    if (target->IsDead(false))
        return;
    if (!arrow && GetCombatController())
        GetCombatController()->CheckDiseaseTransfer(target);
```

```cpp
// src/TESShared/TESFullName.cpp:25-44 (Unbounded FULL subrecord load into BSStringT<char>)
void TESFullName::LoadFullNameChunk(TESFullName* apFullName, TESFile* apFile)
{
    CHUNK_ID chunk;
    if (apFile && apFullName && (chunk = apFile->GetTESChunk()) == 'LLUF')
    {
        if (apFile->GetChunkSize())
        {
            char* pMessage = (char*)_alloca(apFile->GetChunkSize());
            apFile->GetChunkData(pMessage, 0);
            apFullName->SetFullName(pMessage);
        }
        else
        {
            delete apFullName->cFullName.m_data;
            apFullName->cFullName.m_data = 0;
            apFullName->cFullName.m_bufLen = 0;
            apFullName->cFullName.m_dataLen = 0;
        }
    }
}
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Data Source | `TESFullName::LoadFullNameChunk` (`TESFullName.cpp:25-35`) & GMST `sContractedDisease` (`MenuGamesettings.cpp:1486`) | `NO` | Loads `FULL` string up to 64 KB (`UInt16` chunk / `BSStringT<char>`) with no `< 256` byte limit. |
| Caller | `Actor::AttackHandling` (`Actor.cpp:6892-6893`) | `NO` | Calls `GetCombatController()->CheckDiseaseTransfer(target)` on every live melee hit by a combatant. |
| Sink | `CombatController::CheckDiseaseTransfer` (`CombatController.cpp:4624-4625`) | `NO` | Unbounded `sprintf` writes `%s %s` into 256-byte `char szBuffer[0x100]` on stack. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** Load a minimal `.esp` plugin giving a disease `SpellItem` a 250-byte `FULL` name (or overriding GMST `sContractedDisease` to 250+ bytes) and assigning that disease to a hostile creature (e.g. a rat/wolf/zombie).
- **T1:** Start combat with the diseased creature; `CombatController` constructor calls `BuildMagicLists()` -> `AddMagicItem()` (`CombatController.cpp:6899-6904`), populating `pDiseaseMagic`.
- **T2:** Creature lands a melee hit on the player -> `Actor::AttackHandling` (`Actor.cpp:6893`) invokes `GetCombatController()->CheckDiseaseTransfer(pPlayer)`.
- **T3:** Disease roll succeeds; `CombatController::CheckDiseaseTransfer` (`:4624-4625`) runs `sprintf(szBuffer, "%s %s", ...)` writing `> 256` bytes past `char szBuffer[0x100]`, overwriting the x64 `/GS` stack security cookie and saved return frame -> **`0xC0000409` (`STATUS_STACK_BUFFER_OVERRUN`) crash** on function epilogue.

### Block 6: Sibling & Ripple-Surface Inventory
- **RIP-273 / RIP-399 Audit Closure for `CombatController.cpp`:** All 13 `Interface::PrintLine` calls in `CombatController.cpp` (`2004, 2827, 3094, 3212, 4433, 4463, 4699, 5789, 6419, 6799, 6816, 7772, 8433`) were audited verbatim: every one uses only `%s` / `%.20s` with matching `const char*` varargs and zero dropped float varargs or count/type mismatches (line `4699` has the `DrinkPotion` UAF tracked in `PKT-w81c4cc-01`). `Actor.cpp` lines 9001+ remain outside this slice.
- **Horizontal Siblings:** `G-166` (`MagicShaderHitEffect.cpp:290` `char path[260]`), `G-174` (`Main::DisplayDebugText`), `G-188` (`PrintActorInfo`), `S-93` (`InventoryChanges`), and `PKT-w81c4cc-05` (`CombatController::DisplayDebugText` / `DisplayMagicDebugText` `char[200]`).

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- Vanilla Oblivion's default `sContractedDisease` ("You have contracted", 19 bytes) plus vanilla disease names (< 30 bytes) stays well under 256 bytes, so triggering requires a mod/localization `.esp` (or OBSE `SetName`) supplying a long disease name or `sContractedDisease` GMST. Consistent with `G-166` (`MagicShaderHitEffect`), `S-93` (`InventoryChanges`), and `S-130`/`G-188`, plugin-controlled `FULL`/GMST strings overflowing fixed stack buffers on normal gameplay paths are confirmed stack-overflow defects.

---

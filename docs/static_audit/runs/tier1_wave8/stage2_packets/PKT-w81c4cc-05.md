## EVIDENCE_PACKET: PKT-w81c4cc-05

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81c4cc-05`
- **Merged Stage-1 Leads:** `["w8_1c4_cc-L07"]`
- **Playbook Rule & Axes:** `PB-005`, `PB-004` (`X64_PORT_ABI`, `BUFFER_ARITHMETIC`)
- **Primary Location & Symbol:** `src/Oblivion/AI/CombatController.cpp:2078-2101,2238-2290,2488-2505` (`CombatController::DisplayDebugText`, `CombatController::DisplayMagicDebugText`)
- **Impact Class:** `HEAP_STACK_OVERFLOW`
- **`pr_relation`:** `NONE` *(No open PR touches `CombatController.cpp`; distinct from `G-174`/`S-51` in `Main::DisplayDebugText` and `G-188`/`S-130` in `PrintActorInfo`.)*

### Block 2: Defect Claim & Violated Engine Invariant
Two distinct memory-safety / x64 ABI defects exist in the `sdt 6` + `tdt` combat debug display (`Main.cpp:2311-2313`):
1. **x64 ABI varargs mismatch (`PB-005`) at `CombatController.cpp:2285-2286`:** `MagicItem::GetCannotCastString` returns a 16-byte non-trivial `BSStringT<char>` **by value** (`char* m_data`, `UInt16 m_dataLen`, `UInt16 m_bufLen`, non-trivial `~BSStringT<char>()`). Passing it directly to variadic `sprintf(acText, "Selected Spell: %s Cannot Cast: %s", ..., pPlayer->GetSelectedSpell()->GetCannotCastString(...))` without `.String()` worked by accident on 32-bit x86 (where `m_data` sat at offset 0 on the stack), but on Windows x64 MSVC ABI structs > 8 bytes (and non-trivial structs) are passed via a **hidden pointer to a stack temporary** (`const BSStringT<char>*`). `sprintf` therefore interprets the stack address of the `BSStringT<char>` object itself as `const char*`, printing raw binary address/length bytes from the stack (and scanning past the struct if no NUL byte appears, potentially overflowing `acText[200]`).
2. **Unbounded `sprintf` stack buffer overflows (`PB-004`) into `char acBuffer[200]` and `char acText[200]`:** `DisplayMagicDebugText` (`:2094,:2099`) and `DisplayDebugText` (`:2281,:2285,:2498`) format mod-controlled spell/item/actor names into fixed 200-byte stack buffers without width clamps, deterministically smashing the stack (`0xC0000409`) whenever `sdt 6` + `tdt` is toggled with a `>= 180`-byte spell, item, or target actor name.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

```cpp
// src/TESShared/BSString.h:88-91,208-211 (Non-trivial 16-byte struct on x64)
    ~BSStringT<char>()
    {
        Set(0, 0);
    }
...
    char* m_data;       // 00. Name src: inferred
    UInt16 m_dataLen;   // 04. Name src: inferred
    UInt16 m_bufLen;    // 06. Name src: inferred
};
```

```cpp
// src/TESShared/Magic/MagicItem.cpp:135-153
BSStringT<char> MagicItem::GetCannotCastString(MagicItem::CannotCastReason aeReason)
{
    switch (aeReason)
    {
    case MagicItem::NOCAST_MAGICKA:
        return BSStringT<char>(sMagicCastInsufficientMagicka.String());
    case MagicItem::NOCAST_SKILLCHECK:
        return BSStringT<char>(sMagicCastInsufficientSkill.String());
    case MagicItem::NOCAST_POWERUSED:
        return BSStringT<char>(sMagicCastPowerUsed.String());
    case MagicItem::NOCAST_SILENCED:
        return BSStringT<char>(sMagicCastSilenced.String());
    case MagicItem::NOCAST_MULTIPLEBOUNDEFFECTS:
        return BSStringT<char>(sMagicCastMultipleBoundEffects.String());
    case MagicItem::NOCAST_RANGEDUNDERWATER:
        return BSStringT<char>(sMagicCastRangedUnderwater.String());
    default:
        return BSStringT<char>(sMagicCastOKText.String());
    }
}
```

```cpp
// src/Oblivion/Misc/Main.cpp:2311-2313 (Live caller via console `sdt 6` + `tdt`)
    case 6:
        CombatController::DisplayDebugText(Main::pDebugTextReference, iLine, &iYLeft, &iYRight);
        break;
```

```cpp
// src/Oblivion/AI/CombatController.cpp:2078-2101
void CombatController::DisplayMagicDebugText(CombatMagicItem* apItem, char* apLabel, bool abLeft, SInt32 aiLineHeight, SInt32* apY)
{
    SInt32 iY = *apY;
    char acBuffer[200];
    SInt32 iX;
    if (abLeft)
        iX = 10;
    else
        iX = 0x500 - iDebugTextLeftRightOffset.uValue.i;
    float fX = (float)iX;
    SInt32 iColor = abLeft ? 1 : 3;
    if (apItem && apItem->pMagicItem)
    {
        if (apItem->pEnchantedItem)
        {
            const char* pcType = MagicSystem::GetMagicTypeName((MagicSystem::SpellType)apItem->pMagicItem->GetSpellType());
            sprintf(acBuffer, "%s Magic: %s (%s)", apLabel, apItem->pEnchantedItem->GetFullName(), pcType);
        }
        else
        {
            const char* pcType = MagicSystem::GetMagicTypeName((MagicSystem::SpellType)apItem->pMagicItem->GetSpellType());
            sprintf(acBuffer, "%s Magic: %s (%s)", apLabel, apItem->pMagicItem->GetFullName(), pcType);
        }
        Interface::Print(acBuffer, fX, (float)iY, iColor, (UInt32)-1);
        iY += aiLineHeight;
    }
    *apY = iY;
}
```

```cpp
// src/Oblivion/AI/CombatController.cpp:2238-2291 & 2488-2504
void CombatController::DisplayDebugText(TESObjectREFR* apRef, SInt32 aiLineHeight, SInt32* apYLeft, SInt32* apYRight)
{
    SInt32 iY = *apYLeft;
    SInt32 iYRight = *apYRight;
    char acText[200];
...
        MagicItem::CannotCastReason uiReason = MagicItem::NOCAST_OK;
        if (pPlayer->GetSelectedSpell())
        {
            if (pPlayer->CheckCast((MagicItem*)pPlayer->GetSelectedSpell(), 0, &uiReason, false))
            {
                const char* pName = pPlayer->GetSelectedSpell()->GetFullName();
                sprintf(acText, "Selected Spell: %s (can cast)", pName);
            }
            else
            {
                sprintf(acText, "Selected Spell: %s Cannot Cast: %s", pPlayer->GetSelectedSpell()->GetFullName(),
                    pPlayer->GetSelectedSpell()->GetCannotCastString((MagicItem::CannotCastReason)uiReason));
            }
            Interface::Print(acText, (float)iDebugTextLeftRightOffset.uValue.i, (float)iY, 1, -1);
            iY += aiLineHeight;
        }
...
        if (pController->pTargetList->CountItems() >= 1)
        {
            Interface::Print("Current Targets", (float)iDebugTextLeftRightOffset.uValue.i, (float)iY, 1, -1);
            iY += aiLineHeight;
            for (BSSimpleList<CombatTarget*>* pTarget = pController->pTargetList; pTarget; pTarget = pTarget->m_pkNext)
            {
                if (pTarget->IsEmpty())
                    break;
                if (pTarget->m_item && pTarget->m_item->pTargetActor)
                {
                    sprintf(acText, "%s: %d", pTarget->m_item->pTargetActor->GetFullName(), pTarget->m_item->GetPriority());
                    Interface::Print(acText, (float)iDebugTextLeftRightOffset.uValue.i, (float)iY, 1, -1);
                    iY += aiLineHeight;
                }
            }
        }
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Entry | `Main::DisplayDebugText` (`Main.cpp:2311-2313`) | N/A | Dispatched every frame when console `sdt 6` + `tdt` is enabled. |
| Sink #1 (x64 ABI + Overflow) | `CombatController::DisplayDebugText` (`CombatController.cpp:2285-2286`) | `NO` | Passes 16-byte non-trivial `BSStringT<char>` by value to `sprintf("%s")` into `char acText[200]`. |
| Sink #2 (Overflow) | `CombatController::DisplayDebugText` (`:2281,2498`) | `NO` | Unbounded `sprintf` of spell full name / target actor full name into `char acText[200]`. |
| Sink #3 (Overflow) | `CombatController::DisplayMagicDebugText` (`:2094,2099`, called from `DisplayAttackerDebugText:8007-8037`) | `NO` | Unbounded `sprintf` of enchanted item / spell name into `char acBuffer[200]`. |
| Safe Sibling Contrast | `Actor.cpp:4387` & `MagicCaster.cpp:840-842` | `YES` | Properly call `.String()` on the `BSStringT<char>` returned by `GetCannotCastString`. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0 (x64 ABI corruption — zero mods required, any save):** Select any spell the player lacks magicka/skill to cast (or drain magicka via `player.setav magicka 0`), ensure debug reference is player (`prid 14`), then run console `sdt 6` followed by `tdt`.
- **T1:** `Main::DisplayDebugText` (`Main.cpp:2312`) invokes `CombatController::DisplayDebugText(pPlayer, ...)`. `pPlayer->CheckCast(...)` returns `false`, entering `CombatController.cpp:2285-2286`.
- **T2:** MSVC x64 passes `&temp_BSStringT` (pointer to the 16-byte stack object, not `temp.m_data`) as `%s` to `sprintf`, corrupting the printed string with raw stack/pointer bytes (and reading out of `temp_BSStringT` if no NUL byte is encountered).
- **T0'–T2' (Stack smash `0xC0000409` — zero `.esp` needed for actor name via `SetActorFullName`):** Set a combat target's name to 210 characters (via `SetActorFullName` or a modded spell name >= 180 chars), select the combatant in console (`prid <npc>`), and run `sdt 6` + `tdt`. `CombatController.cpp:2498` (or `:2281` / `:2094` / `:2099`) writes `> 200` bytes into `char acText[200]` / `acBuffer[200]` -> **deterministic `0xC0000409` `/GS` stack buffer overrun crash** (identical trigger pattern to confirmed `G-174` and `G-188`).

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `G-174` (`S-51`, `Main::DisplayDebugText` `char acText[200]` confirmed `0xC0000409` via `sdt 0`+`tdt`), `G-188` (`S-130`, `PrintActorInfo` `char acBuffer[200]` confirmed `0xC0000409` via `sdt 9`+`tdt` + `SetActorFullName`), `S-72` (`TESSaveLoadGame::DisplayDebugText`).
- **Sink Call-Site Siblings:** All other `GetCannotCastString` callers in `var/audit_tree` (`Actor.cpp:4387`, `MagicCaster.cpp:840`, `MagicPopupMenu.cpp:372`) call `.String()` and do NOT have the x64 varargs ABI bug. `CombatController::DisplayDebugText:2528` uses `%.20s` for ally names and is bounded.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- Requires the `sdt 6` + `tdt` console commands, exactly like confirmed `G-174` (`sdt 0`+`tdt`) and `G-188` (`sdt 9`+`tdt`).
- For the `BSStringT<char>` varargs bug at `:2285-2286`, note that on x64 Windows a canonical user-mode pointer has upper zero bytes (`0x00007FF...` or `0x000002...`), so `sprintf` usually stops after 5–6 garbage bytes of `m_data` rather than crashing by itself — making `:2285-2286` a deterministic x64 ABI display/stack-info-leak corruption bug, while `:2281`, `:2285` (long spell name), `:2498` (long target name via `SetActorFullName`), and `:2094,:2099` (`DisplayMagicDebugText`) are deterministic `0xC0000409` stack smash crashes.

---

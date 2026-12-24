## EVIDENCE_PACKET: PKT-w81c4hpb-06

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81c4hpb-06`
- **Merged Stage-1 Leads:** `["w8_1c4_hpb-L09"]`
- **Playbook Rule & Axes:** `PB-012` (`RAW_PTR_LIFETIME`)
- **Primary Location & Symbol:** `src/Oblivion/AI/HighProcess.cpp:9068-9072` (`HighProcess::ProcessUseItemAt`)
- **Impact Class:** `NULL_DEREF_CRASH`
- **`pr_relation`:** `NONE` *(Untouched by open PRs or tracked `G-*`/`S-*` issues. Note: Stage-1's second sub-claim on `pHeadRef` in `GetDistanceFromReference` at lines `8935,9014,9019,9101` is refuted by `TESObjectREFR.cpp:4269` `if (apRef)`.)*

### Block 2: Defect Claim & Violated Engine Invariant
In `HighProcess::ProcessUseItemAt` (`case POTYPE_AMMO`), lines `9068-9072` check whether the actor currently has a bow equipped by calling `GetCurrentWeapon(true)->pContainerObj` with no null check on `GetCurrentWeapon(true)`—even though the immediately following `if (!bHaveBow)` block (`9073-9093`) exists specifically to equip a bow when none is equipped, and sibling sites in the exact same function (`8939` and `9114`) explicitly guard `GetCurrentWeapon(true)`. `MiddleHighProcess::GetCurrentWeapon(true)` (`MiddleHighProcess.cpp:388-398`) returns `nullptr` whenever the actor has no worn weapon, causing a deterministic `0xC0000005` null dereference.

### Block 3: Verbatim Primary & Multi-Hop Code Slices
```cpp
// src/Oblivion/AI/MiddleHighProcess.cpp:388-398
ItemChange* MiddleHighProcess::GetCurrentWeapon(bool bworn)
{
    if (!bworn)
        return pWeapon;
    else
    {
        if (pWeapon && pWeapon->GetWorn(0))
            return pWeapon;
        return 0;
    }
}
```
```cpp
// src/Oblivion/AI/HighProcess.cpp:9065-9078 (buggy POTYPE_AMMO case)
        TESForm* bow = 0;
        ItemChange* pbow = 0;
        bool bHaveBow = false;
        if (GetCurrentWeapon(true)->pContainerObj && GetCurrentWeapon(true)->pContainerObj->GetFormType() == WEAP_ID)
        {
            bow = GetCurrentWeapon(true)->pContainerObj;
            bHaveBow = bow && ((TESObjectWEAP*)bow)->GetWeaponType() == WEAPON_MARKSMAN_BOW;
        }
        if (!bHaveBow)
        {
            pbow = apActor->GetBestWeapon(WEAPON_MARKSMAN_BOW);
            if (pbow)
                apActor->EquipObject(pbow->pContainerObj, 1, 0, 1, 0);
```
```cpp
// Contrast properly guarded sibling in same function: src/Oblivion/AI/HighProcess.cpp:8939-8940, 9113-9115
            if (GetCurrentWeapon(true) && GetCurrentWeapon(true)->pContainerObj && GetCurrentWeapon(true)->pContainerObj->GetFormType() == WEAP_ID
                && GetCurrentWeapon(true)->pContainerObj && ((TESObjectWEAP*)GetCurrentWeapon(true)->pContainerObj)->GetWeaponType() == WEAPON_MARKSMAN_BOW)
// ...
            ItemChange* held = apActor->GetCurrentAIProcess()->GetCurrentWeapon(true);
            if (!held || !held->pExtraObjectList)
                return false;
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Getter | `MiddleHighProcess::GetCurrentWeapon` (`MiddleHighProcess.cpp:388-398`) | Returns `0` | Returns `nullptr` when `!pWeapon || !pWeapon->GetWorn(0)`. |
| Crash Site | `HighProcess::ProcessUseItemAt` (`HighProcess.cpp:9068`) | `NO` | Dereferences `GetCurrentWeapon(true)->pContainerObj` unchecked inside `case POTYPE_AMMO`. |
| Caller | `HighProcess::Update` (`HighProcess.cpp:8144`) | `NO` | Dispatches `ProcessUseItemAt(apActor)` on procedure `30` without requiring an equipped weapon. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** An NPC in `HighProcess` runs a `UseItemAt` package targeting `POTYPE_AMMO` (e.g., archery practice package targeting arrows/bow at a target) without a weapon currently equipped (unarmed, disarmed, or weapon removed via script/console `removeallitems` / `unequipitem`).
- **T1:** `HighProcess::Update` (`HighProcess.cpp:8144`) calls `ProcessUseItemAt(apActor)`.
- **T2:** Execution enters `case POTYPE_AMMO:` (`9027`) and reaches line `9068`. `GetCurrentWeapon(true)` returns `nullptr`.
- **T3:** Line `9068` reads `((ItemChange*)0)->pContainerObj` -> immediate `0xC0000005` read AV.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `HighProcess.cpp:8939` (`POTYPE_WEAP`) and `HighProcess.cpp:9113-9114` (`POTYPE_AMMO` post-fire) both properly check `GetCurrentWeapon(true) != nullptr`; `HighProcess.cpp:8853` (`POTYPE_WEAP_RANGED`) also checks `if (GetCurrentWeapon(true))`. Only line `9068` omits the check.
- **Sink Call-Site Siblings:** None in `HighProcess.cpp:5713-11434`.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- Vanilla archery-practice NPCs usually spawn with an equipped bow via `InitDefaultWorn`, masking the bug in casual play unless the NPC is unarmed/disarmed or a mod assigns a `POTYPE_AMMO` `UseItemAt` package to an NPC carrying an unequipped bow in inventory (the exact case line `9075` `GetBestWeapon(WEAPON_MARKSMAN_BOW)` was written to handle).

---

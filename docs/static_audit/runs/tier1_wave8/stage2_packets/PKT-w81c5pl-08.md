## EVIDENCE_PACKET: PKT-w81c5pl-08

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81c5pl-08`
- **Merged Stage-1 Leads:** `["w8_1c5_pl-L14"]`
- **Playbook Rule & Axes:** `PB-004` (`BUFFER_ARITHMETIC`)
- **Primary Location & Symbol:** `src/Oblivion/AI/ProcessLists.cpp:906, 938, 946` (`ProcessLists::PrintLists`)
- **Impact Class:** `HEAP_STACK_OVERFLOW`
- **`pr_relation`:** `NONE` *(Sibling class to confirmed `G-174` (`S-51`) and `G-188` (`S-130`), distinct file/symbol/console command; not touched by PR `#115` or `fork#16`.)*

### Block 2: Defect Claim & Violated Engine Invariant
Formatting dynamic `TESFullName` strings into fixed-size stack buffers must bound output length (`snprintf` / width clamp). `ProcessLists::PrintLists(true)` declares `char acBuffer[300]` and executes unbounded `sprintf(acBuffer, "%s detects the player ", pActor->GetFullName())` at lines 938 and 946. Reachable directly via console command `ShowWhoDetectsPlayer` (`swdp`), any actor detecting or in combat with the player whose full name is `>= 280` bytes (via `.esp` `FULL` subrecord or OBSE `SetActorFullName`/`SetName`) overflows `acBuffer[300]` (`280 + 20 + 1 = 301 > 300`) and deterministically crashes with `/GS` stack cookie violation (`0xC0000409`).

### Block 3: Verbatim Primary & Multi-Hop Code Slices

```cpp
// src/Oblivion/AI/ProcessLists.cpp:904-953
void ProcessLists::PrintLists(bool bdetection)
{
    char acBuffer[300];
    for (SInt32 i = 0; i < 4; i++)
    {
        ReferenceProcessList* pList;
        if (i == 0)
            pList = GetReferenceProcessList(PROCESS_TYPE_HIGH);
        else if (i == 1)
            pList = GetReferenceProcessList(PROCESS_TYPE_MIDDLE_HIGH);
        else if (i == 2)
            pList = GetReferenceProcessList(PROCESS_TYPE_MIDDLE_LOW);
        else
            pList = GetReferenceProcessList(PROCESS_TYPE_LOW);
        BSSimpleList<MobileObject*>* pNode = pList->GetHead();
        while (pNode && pNode->m_item)
        {
            Actor* pActor = 0;
            if (pNode->m_item->IsActor())
                pActor = (Actor*)pNode->m_item;
            pNode = pNode->m_pkNext;
            if (!pActor)
                continue;
            if (bdetection)
            {
                if (pActor->GetCurrentAIProcess())
                {
                    TESPackage* pPackage = pActor->GetCurrentAIProcess()->pCurrentPackage;
                    bool bInCombat = pActor->IsInCombat(true);
                    if ((bInCombat && pActor->GetCombatController()
                        && pActor->GetCombatController()->IsActoraCombatTarget(pPlayer))
                        || (((bInCombat && pPackage && pPackage->GetPackType() == 0xD) || (!bInCombat && pActor->IsAlarmed()))
                        && (Actor*)pActor->GetCurrentAIProcess()->GetTarget() == pPlayer))
                    {
                        sprintf(acBuffer, "%s detects the player ", pActor->GetFullName());
                        Interface::PrintLine(acBuffer);
                        continue;
                    }
                }
                if (pActor->GetDetectionLevelValue(pPlayer) >= 3 && !pActor->IsDead(false)
                    && !pActor->GetDisabled() && !pActor->GetDelete())
                {
                    sprintf(acBuffer, "%s detects the player ", pActor->GetFullName());
                    Interface::PrintLine(acBuffer);
                }
            }
            else
                SendInitFlowMessage("%s %s% i", pActor->GetFormEditorID(), "is in List", i);
        }
    }
}
```

```cpp
// src/TESShared/TESScriptFunctions.cpp:4542-4547 & 12135
bool Script::ShowWhoDetectsPlayer(SCRIPT_FUNCTION_ARGS)
{
    g_processManager.PrintLists(true);
    Interface::PrintLine("Detection list printed");
    return true;
}

// TESScriptFunctions.cpp:12135
    { "ShowWhoDetectsPlayer", "SWDP", (SCRIPT_OUTPUT)(0x16C + CONSOLE_OP_SHIFT), " Show who detects the player", false, 0, 0, 0, &Script::ShowWhoDetectsPlayer, &ScriptCompiler::StandardCompile, 0, false, false },
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Console Entry | `Script::ShowWhoDetectsPlayer` (`TESScriptFunctions.cpp:4542-4547, 12135`) | `NO` | Directly callable via console `swdp` / `ShowWhoDetectsPlayer`. |
| Overflow Sink | `ProcessLists::PrintLists` (`ProcessLists.cpp:906, 938, 946`) | `NO` | Unbounded `sprintf` into `char acBuffer[300]` (`"%s detects the player "` = 20 chars + NUL). |
| Input Source | `.esp` `FULL` subrecord / `SetActorFullName` / OBSE `SetName` | `NO` | `TESFullName` stores arbitrary-length `BSStringT<char>` (already confirmed >200 bytes in `G-188`). |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** Load a minimal `.esp` defining an NPC with a 350-byte `FULL` name (or rename a nearby visible NPC via OBSE `SetName` / `SetActorFullName` to a 350-char string).
- **T1:** Stand in front of that NPC so `pActor->GetDetectionLevelValue(pPlayer) >= 3` (or start combat with them).
- **T2:** Run console command `swdp` (`ShowWhoDetectsPlayer`).
- **T3:** `ProcessLists::PrintLists(true)` executes `sprintf(acBuffer, "%s detects the player ", pActor->GetFullName())` (`ProcessLists.cpp:946` or `:938`), writing `371` bytes into `char acBuffer[300]`, overwriting the stack frame / security cookie -> deterministic `0xC0000409` `/GS` crash on function return.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** Identical unbounded `sprintf` stack overflows on `GetFullName()` already confirmed in `G-174` (`Main::DisplayDebugText`, `char[200]`) and `G-188` (`PrintActorInfo`, `char[200]`), plus `S-146` (`PlayerCharacter.cpp`).
- **Sink Call-Site Siblings:** `ProcessLists::PrintLists(false)` (`ProcessLists.cpp:950`) passes `%s` to `SendInitFlowMessage` (which uses a separate varargs formatter).

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- Requires either a modded `.esp` `FULL` name or OBSE `SetName` / `SetActorFullName` producing a `>= 280`-byte actor name AND invoking console command `swdp` (`ShowWhoDetectsPlayer`). Identical threat model and repro class to confirmed `G-174` and `G-188` (`MEDIUM`/`HIGH` severity).

---

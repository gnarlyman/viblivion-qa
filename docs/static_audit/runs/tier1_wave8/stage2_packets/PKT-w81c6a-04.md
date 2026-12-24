## EVIDENCE_PACKET: PKT-w81c6a-04

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81c6a-04`
- **Merged Stage-1 Leads:** `["w8_1c6_a-L07"]`
- **Playbook Rule & Axes:** `PB-004`, `PB-005` (`BUFFER_ARITHMETIC`)
- **Primary Location & Symbol:** `src/Oblivion/AI/Character.cpp:1183, 1553` (`Character::MurderAlarm`, `Character::PickpocketAlarm`, plus `AttackAlarm:1080,1090`, `MurderAlarm:1191,1200`, `TrespassAlarm:1276`, `StealHorseAlarm:1388`, `StealAlarm:1501`)
- **Impact Class:** `HEAP_STACK_OVERFLOW`
- **`pr_relation`:** `NONE` *(Distinct file/functions from `G-188`/`S-130` in `Actor.cpp` and `S-146` in `PlayerCharacter.cpp`.)*

### Block 2: Defect Claim & Violated Engine Invariant
Formatting arbitrary `TESFullName` strings (`GetFullName()`) into fixed-size stack buffers must use bounded formatting (`_snprintf` + NUL termination) and pass `"%s"` to printf-style sinks. Across six `Character` crime-alarm handlers in `src/Oblivion/AI/Character.cpp`, unbounded `sprintf` writes up to **three** arbitrary `GetFullName()` strings into `char[300]` (`0x12C`) stack buffers — most acutely `MurderAlarm:1183` and `PickpocketAlarm:1553` (which displays the buffer directly via `Interface::CreateMessageMenu`), plus 7 other `char[300]` `sprintf` calls (`:1080, 1090, 1191, 1200, 1276, 1388, 1501`). Long mod/script-supplied actor names (`SetActorFullName` or `.esp` `FULL`, already proven >200 chars in `G-188`) overflow the 300-byte stack buffer, triggering deterministic `/GS` `0xC0000409` termination; additionally, 8 sites pass the formatted buffer directly as the `apFormat` string to `SendProgramFlowMessage(string)` / `Interface::PrintLine(string)` (format-string hazard on `%s`/`%n` in names).

### Block 3: Verbatim Primary & Multi-Hop Code Slices

#### 1. `src/Oblivion/AI/Character.cpp:1076-1093` (`AttackAlarm`)
```cpp
        if (!pcrime->GetRefCount())
        {
            delete pcrime;
            char string[300];
            sprintf(string, "%s attacking %s no one cared", GetFullName(), apRef->GetFullName());
            Interface::PrintLine(string);
        }
        else
            g_processManager.AddtoGlobalCrimeList(pcrime);
    }
    else
    {
        delete pcrime;
        char string[300];
        sprintf(string, "%s got away with attacking %s", GetFullName(), apRef->GetFullName());
        Interface::PrintLine(string);
    }
```

#### 2. `src/Oblivion/AI/Character.cpp:1100-1105` & `1182-1203` (`MurderAlarm`)
```cpp
void Character::MurderAlarm(TESObjectREFR* apRef)
{
    char string[0x12C];
    char buffer2[0x12C];
```
```cpp
            sprintf(string, "%s been Murdered by %s and sent to  %s ", ptargactor->GetFullName(), GetFullName(), pactor->GetFullName());
            SendProgramFlowMessage(string);
        }
        pRefList->RemoveAll();
        delete pRefList;
        if (!pcrime->GetRefCount())
        {
            delete pcrime;
            sprintf(string, "%s  murdering %s no one cared", GetFullName(), apRef->GetFullName());
            Interface::PrintLine(string);
        }
        else
            g_processManager.AddtoGlobalCrimeList(pcrime);
    }
    else
    {
        delete pcrime;
        sprintf(buffer2, "%s got away with murdering %s", GetFullName(), apRef->GetFullName());
        Interface::PrintLine(buffer2);
    }
```

#### 3. `src/Oblivion/AI/Character.cpp:1275-1278` (`TrespassAlarm`), `1387-1390` (`StealHorseAlarm`), `1499-1505` (`StealAlarm`)
```cpp
        sprintf(string, "alarm Trespass sent to  %s ", pactor->GetFullName());
        Interface::PrintLine(string);
```
```cpp
        sprintf(string, "%s got away with stealing horse", GetFullName());
        Interface::PrintLine(string);
```
```cpp
        if (apObj)
            sprintf(string, "%s %s %s", GetFullName(), sGotAwayWithStealing.String(), apObj->GetObjectTypeName());
        else
            string[0] = 0;
        Interface::PrintLine(string);
```

#### 4. `src/Oblivion/AI/Character.cpp:1513-1516` & `1551-1556` (`PickpocketAlarm`)
```cpp
void Character::PickpocketAlarm(TESObjectREFR* apRef, TESBoundObject* apObj, SInt32 ainumb)
{
    char buffer[0x12C];
```
```cpp
    if (IsPartofEvilFaction() && !apRef->IsPartofEvilFaction())
    {
        sprintf(buffer, "%s  tried to pickpocket %s and %s did not care", pPlayer->GetFullName(), (pcrime->GetCrimeTarget())->GetFullName(), apRef->GetFullName());
        Interface::CreateMessageMenu(buffer, 0, 1, sOk.uValue.str, 0);
    }
```

#### 5. `src/Oblivion/Misc/SceneGraph.cpp:305-315` & `src/Oblivion/Interface/Interface.cpp:2015-2041` (Both active on Windows x64, and format-string sinks)
```cpp
#ifndef XENON // the Xbox build compiles these messages out
void SendProgramFlowMessage(const char* apFormat, ...)
{
    va_list args;
    va_start(args, apFormat);
    MessageHandler::VSend(M_PROGRAMFLOW, apFormat, args);
    va_end(args);
}
#endif
```
```cpp
void Interface::PrintLine(const char* apString, ...)
{
#ifdef VIBLIVION_OBSE
    if (OBSEHooks::QConsoleOutputSuppressed())  // OBSE's ToggleConsoleOutput
        return;
#endif
#ifdef VIBLIVION
    {
        va_list kArgs;
        va_start(kArgs, apString);
        FpsUnlock::HarnessConsoleLine(apString, kArgs);  // bHarnessConsoleLog: console output to Harness.log
        va_end(kArgs);
    }
#endif
#ifdef XENON
    // Xbox: console output is compiled out; the function is an empty stub.
#else
    if (InterfaceManager::Instance(false, true) && InterfaceManager::Instance(false, true)->GetCursor())
    {
        if (MenuConsole::Instance(true)->IsVisible() || CombatController::GetShowVerboseMessages() || Repro::bActive)
        {
            va_list args;
            va_start(args, apString);
            MenuConsole::Instance(true)->PrintLine(apString, args);
            va_end(args);
        }
    }
#endif
}
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Stack Overflow Sink (3 names) | `Character::MurderAlarm` (`Character.cpp:1183`) | `NO` | Unbounded `sprintf` of 3 `GetFullName()` strings + 31 chars into `char string[300]`. |
| Stack Overflow Sink (3 names) | `Character::PickpocketAlarm` (`Character.cpp:1553`) | `NO` | Unbounded `sprintf` of 3 `GetFullName()` strings + 44 chars into `char buffer[300]`, passed to `Interface::CreateMessageMenu`. |
| Stack Overflow Sinks (1–2 names) | `Character.cpp:1080, 1090, 1191, 1200, 1276, 1388, 1501` | `NO` | Unbounded `sprintf` of `GetFullName()` strings into `char[300]` stack buffers. |
| Format-String Sinks | `Character.cpp:1081, 1091, 1184, 1192, 1201, 1277, 1389, 1504` | `NO` | Passes `string` (containing actor names) as `apFormat` to variadic `SendProgramFlowMessage(string)` / `Interface::PrintLine(string)`. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..T3`)
- **T0:** Load a minimal `.esp` defining a playable-race NPC with a 200-character `FULL` name (or rename two NPCs/player via `SetActorFullName` / `SetName` in console/script, as proven in `G-188`, where 200+ char names are stored verbatim in `TESFullName`).
- **T1:** Attack or murder the NPC in view of a witness (or with no witnesses), invoking `Character::AttackAlarm` (`:1080, 1090`) or `Character::MurderAlarm` (`:1183, 1191, 1200`).
- **T2:** `sprintf(string, ...)` writes `>= 320` bytes into the 300-byte stack array `char string[0x12C]`, overwriting the MSVC `/GS` security cookie and saved return frame.
- **T3:** On function return, `__security_check_cookie` terminates `Oblivion64.exe` with `0xC0000409` (`STATUS_STACK_BUFFER_OVERRUN`). (Likewise in `PickpocketAlarm:1553` when an evil-faction thief fails to pickpocket a non-evil NPC whose name + player name exceeds 255 combined bytes.)

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:**
  - `HighProcess.cpp:9749-9751`: `char string[300]; sprintf(string, "%s wants to talk to  %s ", apActor->GetFullName(), ptalkactor->GetFullName()); Interface::PrintLine(string);` (same pattern in `w8_1c4_hpb`!).
  - `TESNPC.cpp:1387`: `sprintf(text, "%s %s", GetFullName(), ...)` (yield message).
  - `G-188` (`S-130`, `Actor.cpp` `char[200]` `sprintf` stack overflow — already runtime-confirmed `0xC0000409` via `SetActorFullName`).
  - `S-146` (`PlayerCharacter.cpp` `sprintf` stack overflows).
- **Sink Call-Site Siblings:** All 9 `sprintf` calls in `Character.cpp:1080, 1090, 1183, 1191, 1200, 1276, 1388, 1501, 1553` share the same root cause and should be fixed together with `_snprintf_s` / `"%s"`.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- Vanilla base-game NPC names are short (<40 bytes), so hitting >300 bytes requires either a mod `.esp` `FULL` subrecord, `SetActorFullName` (console/script — zero-mod standalone repro if `SetActorFullName` accepts a long `TESForm` name from an `.esp` or OBSE `SetName`), or a long player name. Note that `G-188` (`S-130`) already established that `SetActorFullName` + long `.esp` `FULL` names trigger `0xC0000409` in `Oblivion64.exe` (and `MurderAlarm:1183` / `PickpocketAlarm:1553` concatenate 3 full names, so even 95-byte names suffice!).
- Also note the secondary format-string issue (`PrintLine(string)` / `SendProgramFlowMessage(string)`) only triggers if an actor's name contains `%` specifiers and console/verbose/harness/program-flow logging is active.

---

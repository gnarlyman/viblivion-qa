## EVIDENCE_PACKET: PKT-w81c4hpb-10

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81c4hpb-10`
- **Merged Stage-1 Leads:** `["w8_1c4_hpb-L14"]`
- **Playbook Rule & Axes:** `PB-004` (`BUFFER_ARITHMETIC`)
- **Primary Location & Symbol:** `src/Oblivion/AI/HighProcess.cpp:10946-10949` (`HighProcess::RunDetection`), plus 6 console-selected sites (`8455`, `9523`, `9551`, `9750`, `9893`, `9935`)
- **Impact Class:** `HEAP_STACK_OVERFLOW`
- **`pr_relation`:** `NONE` *(Untouched by open PRs or tracked `G-*`/`S-*` issues; sibling class to confirmed `/GS` crashes `G-174` / `G-188`.)*

### Block 2: Defect Claim & Violated Engine Invariant
`TESFullName::SetFullName` (`TESFullName.h:43`) stores unbounded `BSStringT<char>` strings populated from plugin `.esp` `FULL` subrecords, `SetActorFullName` console/script commands (`TESScriptFunctions.cpp:7323`), or OBSE `SetName`. Seven `HighProcess.cpp` sites format one or two unrestricted `GetFullName()` strings plus static text into fixed 300-byte stack buffers (`char string[300]`) using unbounded `sprintf`. Critically, `HighProcess::RunDetection:10946-10949` runs **unconditionally in normal gameplay without console target selection** whenever any NPC speaks a detection comment (`DT_DETECTION`), deterministically smashing the stack (`0xC0000409` `/GS` security cookie fault) whenever the combined actor + target names exceed ~280 bytes.

### Block 3: Verbatim Primary & Multi-Hop Code Slices
```cpp
// src/TESShared/TESFullName.h:43 & src/TESShared/TESScriptFunctions.cpp:7323
void SetFullName(const char* apName) { this->cFullName.Set(apName, 0); }
// ...
pactor->GetActorBase(false)->SetFullName(pMessage);
```
```cpp
// src/Oblivion/AI/HighProcess.cpp:10942-10951 (RunDetection — NO console selection required!)
                    if (!apActor->IsAlarmed() && !apActor->IsFleeing(false) && !apActor->IsInCombat(true)
                        && pTopic && !pTopic->m_listQuestInfo.IsEmpty())
                    {
                        ProcessGreet(apActor, pTopic, 0, 0, 1);
                        char string[300];
                        sprintf(string, "%s sees %s at %d ", apActor->GetFullName(), pTarget->GetFullName(),
                            elevel);
                        Interface::PrintLine(string);
                        pTarget->pCurrentProcess->SetDetectionTimer(*fDetectionCommentTimer.GetFloatPtr());
                    }
```
```cpp
// src/Oblivion/AI/HighProcess.cpp:9519-9526, 9548-9553 (ProcessWanderOneHour)
        if (Interface::GetTargetREFR() == apActor)
        {
            char string[300];
            float* pObjectPos = ((float*)&pObject->GetLocationOnReference());
            sprintf(string, "%s is wandering to object %s at x %.02f and y %.02f", apActor->GetFullName(),
                pObject->GetFullName(), (double)pObjectPos[0], (double)pObject->GetLocationOnReference().y);
            Interface::PrintLine(string);
        }
// ...
    if (Interface::GetTargetREFR() == apActor)
    {
        char string[300];
        sprintf(string, "%s is wandering to point x %.02f and y %.02f", apActor->GetFullName(), (double)pointB.x, (double)pointB.y);
        Interface::PrintLine(string);
    }
```
```cpp
// src/Oblivion/AI/HighProcess.cpp:9747-9752, 9889-9896, 9932-9938 (ProcessWander) & 8453-8458 (Update)
                if (Interface::GetTargetREFR() == apActor)
                {
                    char string[300];
                    sprintf(string, "%s wants to talk to  %s ", apActor->GetFullName(), ptalkactor->GetFullName());
                    Interface::PrintLine(string);
                }
// ...
            if (Interface::GetTargetREFR() == apActor)
            {
                char string[300];
                float* pObjectPos = ((float*)&pObject->GetLocationOnReference());
                sprintf(string, "%s is wandering to object %s at x %.02f and y %.02f", apActor->GetFullName(),
                    pObject->GetFullName(), (double)pObjectPos[0], (double)pObject->GetLocationOnReference().y);
                Interface::PrintLine(string);
            }
// ...
            if (Interface::GetTargetREFR() == apActor)
            {
                char string[300];
                sprintf(string, "%s is wandering to point x %.02f and y %.02f", apActor->GetFullName(), (double)pointB.x,
                    (double)pointB.y);
                Interface::PrintLine(string);
            }
// ... line 8455:
                        sprintf(string, "%s is done with %s", apActor->GetFullName(), PackageTypeNames[pCurrentPackage->GetPackType()]);
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Input Source | `TESFullName::SetFullName` (`TESFullName.h:43`), `.esp` `FULL`, `SetActorFullName` (`TESScriptFunctions.cpp:7323`) | `NO` | Arbitrary-length `BSStringT<char>` (verified in `G-174` / `G-188`). |
| Unconditional Sink | `HighProcess::RunDetection` (`HighProcess.cpp:10946-10948`) | `NO` | `char string[300]` + `sprintf("%s sees %s at %d ")`; runs without console target selection. |
| Console-Selected Sinks | `HighProcess.cpp:8455, 9523, 9551, 9750, 9893, 9935` | `NO` | Six `char string[300]` `sprintf` calls when `Interface::GetTargetREFR() == apActor`; 4 format two full names + coordinates/prose. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** Load a plugin defining an NPC (or run console `SetActorFullName` / OBSE `SetName`) with a >= 160-char name on both an NPC and the player (or a single >= 290-char name on either).
- **T1 (Normal gameplay):** Sneak near the NPC until detection state changes and triggers a `DT_DETECTION` comment in `HighProcess::RunDetection` (`HighProcess.cpp:10942-10949`).
- **T2:** `sprintf(string, "%s sees %s at %d ", ...)` writes >300 bytes past `char string[300]`, overwriting the x64 `/GS` stack cookie and saved frame -> immediate `0xC0000409` (`STATUS_STACK_BUFFER_OVERRUN`) crash.
- **T3 (Console-selected alternate):** Select any wandering NPC with a >= 260-char name in console (`prid`); on its next wander step (`9893`/`9935`), `sprintf` overflows `char string[300]` -> `0xC0000409`.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** Same confirmed vulnerability class as `G-174` (`Main::DisplayDebugText`, `acText[200]`), `G-188` (`PrintActorInfo`, `acBuffer[200]`), `S-98` (`TESObjectREFR.cpp:7798`), and `S-146` (`PlayerCharacter.cpp`).
- **Sink Call-Site Siblings:** All 7 sites in `HighProcess.cpp:5713-11434` (`8455, 9523, 9551, 9750, 9893, 9935, 10947`) are enumerated here.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- `SetActorFullName` console argument parsing caps single script string args (typically 255/512 bytes), so a single console `SetActorFullName` of 160 chars on two actors (`apActor` + `pPlayer` -> 320+ bytes) or a `.esp` `FULL` subrecord of 320 bytes effortlessly exceeds 300 bytes in `RunDetection:10947` without needing any debug/console selection flags.

---

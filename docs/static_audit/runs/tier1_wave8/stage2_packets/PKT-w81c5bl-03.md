## EVIDENCE_PACKET: PKT-w81c5bl-03

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81c5bl-03`
- **Merged Stage-1 Leads:** `["w8_1c5_bl-L06"]`
- **Playbook Rule & Axes:** `PB-004` (`BUFFER_ARITHMETIC`)
- **Primary Location & Symbol:** `src/Oblivion/AI/LowProcess.cpp:3412, 3577-3590, 3662-3667` (`LowProcess::Update`)
- **Impact Class:** `HEAP_STACK_OVERFLOW`
- **pr_relation:** `NONE` *(Checked `open_prs.json` and `dedup_snapshot.md`; distinct from `S-116` (OOB `PackageTypeNames` read), `S-130`/`G-188` (`Actor.cpp` `PrintActorInfo`), `S-51`/`G-174` (`Main.cpp`), and `S-146` (`PlayerCharacter.cpp`).)*

### Block 2: Defect Claim & Violated Engine Invariant
`LowProcess::Update` allocates a fixed 300-byte stack buffer `char string[300]` (`LowProcess.cpp:3412`) and formats unbounded `apActor->GetFullName()` + `packageName` into it via unchecked `sprintf` at lines `3580`, `3588`, and `3665` whenever `Interface::GetTargetREFR() == apActor`. Because `TESObjectREFR::GetFullName()` (`TESObjectREFR.cpp:4525-4535`) returns an uncapped `TESFullName` string (settable to >280 bytes via `.esp` `FULL` subrecord, `SetActorFullName`, or OBSE `SetName`, as already proven in `G-188`), targeting such an actor in console deterministically overflows the stack frame and triggers `/GS` fast-fail (`0xC0000409`). Identical unbounded `char string[300]` `sprintf` overflows exist across `MiddleLowProcess`, `MiddleHighProcess`, and `HighProcess`.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

1. **Primary stack buffer & unbounded `sprintf` sites — `src/Oblivion/AI/LowProcess.cpp:3410-3414, 3577-3590, 3662-3667`:**
```cpp
void LowProcess::Update(MobileObject* apRef)
{
    char string[300];
    if (!apRef)
        return;
```
```cpp
            case 4:
                if (Interface::GetTargetREFR() == apActor)
                {
                    const char* packageName = PackageTypeNames[(SInt8)pCurrentPackage->GetPackType()];
                    sprintf(string, "%s is sleeping with %s", apActor->GetFullName(), packageName);
                    Interface::PrintLine(string);
                }
                break;
            case 5:
                if (Interface::GetTargetREFR() == apActor)
                {
                    const char* packageName = PackageTypeNames[(SInt8)pCurrentPackage->GetPackType()];
                    sprintf(string, "%s is eating with %s", apActor->GetFullName(), packageName);
                    Interface::PrintLine(string);
                }
                break;
```
```cpp
                if (Interface::GetTargetREFR() == apActor)
                {
                    const char* packageName = PackageTypeNames[(SInt8)pCurrentPackage->GetPackType()];
                    sprintf(string, "%s is done with %s", apActor->GetFullName(), packageName);
                    Interface::PrintLine(string);
                }
```

2. **Uncapped full name source — `src/TESShared/TESObjectREFR.cpp:4525-4536`:**
```cpp
const char* TESObjectREFR::GetFullName()
{
#ifdef XENON
    return TESFullName::GetFullName(data.pObjectReference);
#else
    TESForm* form = data.pObjectReference;
    TESFullName* pFullName = dynamic_cast<TESFullName*>(form);
    if (pFullName)
        return pFullName->GetFullName();
    return "";
#endif
}
```

3. **Horizontal siblings across AI process classes — `MiddleLowProcess.cpp:250, 393, 401, 463`, `MiddleHighProcess.cpp:5154-5155, 5293, 5337`, `HighProcess.cpp:7901, 8455, 9521-9524`:**
```cpp
// src/Oblivion/AI/MiddleLowProcess.cpp:248-250, 390-403, 460-465
void MiddleLowProcess::Update(MobileObject* apRef)
{
    char string[0x12C];
...
                    sprintf(string, "%s is sleeping with %s", apActor->GetFullName(), packageName);
                    sprintf(string, "%s is eating with %s", apActor->GetFullName(), packageName);
                    sprintf(string, "%s is done with %s", apActor->GetFullName(), packageName);

// src/Oblivion/AI/MiddleHighProcess.cpp:5154-5155, 5293, 5337
    char string[300];
    char stringBuffer[300];
...
                sprintf(string, "%s is sleeping ", apActor->GetFullName(), PackageTypeNames[(SInt8)this->pCurrentPackage->GetPackType()]);
                sprintf(stringBuffer, "%s is done with %s", apActor->GetFullName(), PackageTypeNames[(SInt8)pCurrentPackage->GetPackType()]);

// src/Oblivion/AI/HighProcess.cpp:7901, 8455, 9519-9526
    char string[300];
...
                        sprintf(string, "%s is done with %s", apActor->GetFullName(), PackageTypeNames[pCurrentPackage->GetPackType()]);
...
        if (Interface::GetTargetREFR() == apActor)
        {
            char string[300];
            float* pObjectPos = ((float*)&pObject->GetLocationOnReference());
            sprintf(string, "%s is wandering to object %s at x %.02f and y %.02f", apActor->GetFullName(),
                pObject->GetFullName(), (double)pObjectPos[0], (double)pObject->GetLocationOnReference().y);
            Interface::PrintLine(string);
        }
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Primary overflow sinks | `LowProcess::Update` (`LowProcess.cpp:3412, 3580, 3588, 3665`) | `NO` | Uses unbounded `sprintf` into `char string[300]` (`~255-260` byte headroom after format literal + `packageName`). |
| Input source | `TESObjectREFR::GetFullName` (`TESObjectREFR.cpp:4525-4536`) | `NO` | Returns arbitrary-length `BSStringT` from `TESFullName` (no cap in `.esp` `FULL`, `SetActorFullName`, or OBSE `SetName`). |
| Sibling overflow sinks | `MiddleLowProcess::Update` (`MiddleLowProcess.cpp:250,393,401,463`), `MiddleHighProcess::Update` (`MiddleHighProcess.cpp:5154-5155,5293,5337`), `HighProcess.cpp:7901,8455,9523,9551,9750,9893,9935,10947` | `NO` | All use `char string[300]` / `char stringBuffer[300]` with unbounded `sprintf` (plus `HighProcess.cpp:10946-10948` runs *without* even requiring `Interface::GetTargetREFR() == apActor`!). |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** A mod `.esp` defines an NPC with a 300-byte `FULL` name (or console/script executes `SetActorFullName` with a 300-char `TESForm` name, identical to `G-188`).
- **T1:** The player opens console and targets the NPC (`prid <refID>` -> `Interface::GetTargetREFR() == apActor`) while the NPC is in `LowProcess` (or `MiddleLowProcess` / `MiddleHighProcess` / `HighProcess`).
- **T2:** On the next AI tick when the NPC runs `PROCEDURE_SLEEP` (`case 4`), `PROCEDURE_EAT` (`case 5`), or completes a package (`PROCEDURE_DONE`, `0x2C`), `LowProcess::Update` executes `sprintf(string, "%s is sleeping/eating/done with %s", apActor->GetFullName(), packageName)`.
- **T3:** `sprintf` writes `> 320` bytes into 300-byte `char string[300]`, overwriting the stack canary and saved frame -> `/GS` `0xC0000409` crash on return.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings (all vulnerable):**
  - `src/Oblivion/AI/MiddleLowProcess.cpp:250, 393, 401, 463` (`char string[0x12C]`)
  - `src/Oblivion/AI/MiddleHighProcess.cpp:5154-5155, 5293, 5337` (`char string[300]`, `char stringBuffer[300]`)
  - `src/Oblivion/AI/HighProcess.cpp:7901, 8455, 9521-9524, 9550-9551, 9749-9750, 9891-9894, 9934-9936, 10946-10948` (`char string[300]`; note `:10947` does not even gate on `Interface::GetTargetREFR()`!)
- **Sink Call-Site Siblings:** Already tracked separately in `G-174` (`Main.cpp`), `G-188` (`Actor.cpp`), `S-146` (`PlayerCharacter.cpp`).

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- Requires a `>= 275`-byte actor name (via mod `.esp` `FULL`, `SetActorFullName`, or OBSE `SetName`) and console target selection (`Interface::GetTargetREFR() == apActor`) for `LowProcess::Update` (whereas sibling `HighProcess.cpp:10947` needs no console target). Note that `G-188` (`S-130`) already proved `SetActorFullName` triggers `/GS` `0xC0000409` on `Oblivion64.exe` `81c0ecd`.

---

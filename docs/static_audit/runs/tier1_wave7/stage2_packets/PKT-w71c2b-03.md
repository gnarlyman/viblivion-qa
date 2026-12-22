## EVIDENCE_PACKET: PKT-w71c2b-03

### (1) Header & Dedup Metadata
- **Packet ID:** `PKT-w71c2b-03`
- **Source Leads:** `L-w7-1c2b-06`, `L-w7-1c2b-07`, `L-w7-1c2b-08` (merged: sibling unbounded `sprintf`/`strcpy` stack buffer overflows in `src/Oblivion/AI/Actor.cpp`)
- **Primary File / Symbols:**
  - `src/Oblivion/AI/Actor.cpp:14164-14181` (`PrintActorInfo`, invoked via `sdt 9` at `Main.cpp:2318`)
  - `src/Oblivion/AI/Actor.cpp:14338-14340` (`Actor::Kill` essential knockdown notification)
  - `src/Oblivion/AI/Actor.cpp:14680-14692` (`Actor::SpeakSoundFunction`)
- **Rule / Axes:** `PB-004` (`BUFFER_ARITHMETIC`)
- **Severity:** `HIGH`
- **PR Relation:** `NONE`
- **Dedup Check:** Explicitly **distinct** from `G-174` / `S-51` (`Main::DisplayDebugText` `acText[200]` via `sdt 0`/`1` in `Main.cpp`), `S-93` (`InventoryChanges`), `S-98` (`TESObjectREFR`), and `S-103` (`TESObjectCELL`).

### (2) Defect Claim & Violated Invariant
- **Defect:** Three functions in `src/Oblivion/AI/Actor.cpp` write unbounded actor-name or sound-filename strings into fixed stack buffers via `sprintf`/`strcpy`, causing deterministic `/GS` stack buffer overrun crashes (`0xC0000409`):
  1. **`PrintActorInfo` (`Actor.cpp:14166, 14180`):** `char acBuffer[200]; sprintf(acBuffer, "ACTOR INFO: %s", apActor->GetFullName());` overflows `acBuffer[200]` whenever `strlen(apActor->GetFullName()) >= 188`. Reached via console `sdt 9` + `tdt` (`Main.cpp:2318`). Actor names up to ~480 bytes can be set directly in vanilla console via `SetActorFullName` (`TESScriptFunctions.cpp:7314-7325`, `char pMessage[0x200]`) or unboundedly via mod `.esp` `FULL` chunks (`TESFullName.cpp:28-32`).
  2. **`Actor::Kill` essential knockdown (`Actor.cpp:14338-14340`):** `char acBuffer[200]; sprintf(acBuffer, "%s %s", GetFullName(), sEssentialCharacterDown.uValue.str);` overflows `acBuffer[200]` whenever `strlen(GetFullName()) + 1 + strlen(sEssentialCharacterDown) >= 200` (with vanilla `"is unconscious."` = 15 bytes, any essential NPC name `>= 184` bytes). Reproducible in 3 pure-vanilla console commands (`SetActorFullName` + `kill` on an essential NPC).
  3. **`Actor::SpeakSoundFunction` (`Actor.cpp:14690-14691`):** `char wavFileName[512]; strcpy(wavFileName, apSoundFile);` overflows `wavFileName[512]` whenever `strlen(apSoundFile) >= 512`. Reached via: (a) modded creature combat `TESSound` `FNAM` (`TESSound::Load` `TESSound.cpp:179-184` reads arbitrary chunk length -> `CreatureSounds::PickCreatureSoundFile` `CreatureSounds.cpp:245` -> `SpeakCombatTopic` `CombatController.cpp:5406-5410`), and (b) compiled `SCDA` `SpeakSound` script bytecode (`Script::SpeakSoundFunction` `TESScriptFunctions.cpp:8680-8701` allocates `char input[0x400]` = 1024 bytes and passes it directly to `Actor::SpeakSoundFunction`).

### (3) Verbatim Primary & Multi-Hop Code Slices (`var\audit_tree\`)
```cpp
// src/Oblivion/AI/Actor.cpp:14164-14183 (PrintActorInfo)
void PrintActorInfo(Actor* apActor, SInt32 aiLineHeight, SInt32* apY, SInt32* apY2)
{
    char acBuffer[200];
    char acFormat[12];
    float fLeft = (float)iDebugTextLeftRightOffset.uValue.i;
    float fRight = (float)(0x500 - iDebugTextLeftRightOffset.uValue.i);
    SInt32 iY = *apY;
    SInt32 iY2 = *apY2;
    float fMid = (fRight - fLeft) * 0.5 + fLeft;
    if (!apActor || !apActor->IsActor())
    {
        Interface::Print("ACTOR INFO: Current ref is not an actor.", fLeft, (float)iY, 1, -1);
        iY += aiLineHeight;
    }
    else
    {
        sprintf(acBuffer, "ACTOR INFO: %s", apActor->GetFullName());
        Interface::Print(acBuffer, fLeft, (float)iY, 1, -1);
        iY += aiLineHeight;

// src/Oblivion/Misc/Main.cpp:2317-2319
    case 9:
        PrintActorInfo((Actor*)Main::pDebugTextReference, iLine, &iYLeft, &iYRight);
        break;
```
```cpp
// src/Oblivion/AI/Actor.cpp:14313-14341 (Actor::Kill essential path)
    if (bEssentialTakeNoDamage.uValue.b && GetEssential())
    {
        ...
        char acBuffer[200];
        sprintf(acBuffer, "%s %s", GetFullName(), sEssentialCharacterDown.uValue.str);
        Interface::ShowText(acBuffer, 0, 1, -1.0f);
    }

// src/TESShared/TESScriptFunctions.cpp:7314-7327 (SetActorFullName)
bool Script::SetActorFullNameFunction(SCRIPT_FUNCTION_ARGS)
{
    char pMessage[0x200];
    Actor* pactor = dynamic_cast<Actor*>(apRefObject);
    if (!ParseParameters(apParameters, apCompiledParams, auiOffset, apRefObject,
            apContainer, apScript, apScriptLocals, pMessage))
        return false;
    if (pactor)
    {
        pactor->GetActorBase(false)->SetFullName(pMessage);
        pactor->GetActorBase(false)->TESForm::AddChange(0x80);
    }
    return true;
}
```
```cpp
// src/Oblivion/AI/Actor.cpp:14680-14693 (Actor::SpeakSoundFunction)
float Actor::SpeakSoundFunction(const char* apSoundFile, TESGameSoundHandle*& apSoundHand, DIALOGUE_EMOTION aeEmotiontype, UInt32 aiEmotionValue, SInt32 aiStringLength, bool abSetEmotion, bool ab2D,
    bool abQueue, bool abLip)
{
    float fdelay = 0.0f;
    BSStringT<char> tempstring(apSoundFile);
    LipSynchAnim* panim = (LipSynchAnim*)pCurrentProcess->GetLipAnim();
#if OBLIVION_VERSION >= OBLIVION_1_2_0214
    if (!apSoundFile)
        return 0.0f;
#endif
    {
        char wavFileName[512];
        strcpy(wavFileName, apSoundFile);
```
```cpp
// src/TESShared/TESSound.cpp:179-185 (unbounded FNAM load)
        case 'MANF':
            {
                char* pmessage = (char*)_alloca(apFile->GetChunkSize());
                apFile->GetChunkData(pmessage, 0);
                SetSoundFile(pmessage);
            }
            break;

// src/Oblivion/AI/CombatController.cpp:5406-5411 (Creature sound -> SpeakSoundFunction)
        const char* pSound = pCreature->PickCreatureSoundFile((CREATURE_SOUND_TYPE)uiType);
        if (!pSound)
            return;
        BSStringT<char> kSound(pSound);
        apActor->SpeakSoundFunction(kSound.m_data, *appHandle, DE_NEUTRAL, 0, 0, 0, 0, 0, 0);

// src/TESShared/TESScriptFunctions.cpp:8678-8702 (Script::SpeakSoundFunction)
bool Script::SpeakSoundFunction(SCRIPT_FUNCTION_ARGS)
{
    char input[0x400];
    BSStringT<char> filename;
    ...
    filename.SPrintF("%s", input);
    TESGameSoundHandle* phandle;
    float fdelay = pactor->SpeakSoundFunction(filename.m_data, phandle, (DIALOGUE_EMOTION)iemotion, iemotionValue, 0, 0, 0, 0, 1);
```

### (4) Defense-Counsel Counter-Evidence Check (`FP-001..FP-013`)
- **`FP-003`:** All three functions are active on Windows x64.
- **`FP-004` / Scope Precision:**
  - In `Actor::SpeakSoundFunction`, `BSStringT<char> tempstring(apSoundFile)` (`:14683`) is **null-safe** (`BSStringT::Set` checks `if (!apString)` at `BSString.h:221`), `TESResponse` dialogue voice paths are capped to 260 bytes (`TESResponse.cpp:436`), and `TESScriptCompiler.cpp:569` caps uncompiled script lines at 511 bytes (and `OBSEHooks::ResolveStringArg` caps `$var` expansion at `< 256` bytes at `OBSE/GameAPI.cpp:336`). Thus the `SpeakSoundFunction` overflow is reachable strictly via modded `TESSound` `FNAM >= 512` bytes (`CombatController.cpp:5406-5410`) or compiled `SCDA` bytecode (`TESScriptFunctions.cpp:8680-8701`), NOT via dialogue `TESResponse` or `BSStringT(nullptr)`.
  - In `PrintActorInfo`, the `ActorValue::GetActorValueName` and `%.20s` inventory lines cannot exceed 200 bytes; only line `14180` (`GetFullName()`) overflows.
  - Both `PrintActorInfo` (`:14180`) and `Actor::Kill` (`:14339`) are 100% reachable with **zero mods** via `SetActorFullName`.

### (5) Minimal Stage-4 Runtime Repro Sketch
- **Flags / Fixture:** Standalone `Oblivion64.exe` (any save, `--guard-heap 0`, no `.esp`).
- **Steps (Repro A — `PrintActorInfo` `sdt 9`):**
  ```
  player.SetActorFullName "AAAA...<220 'A' chars>...AAAA"
  prid 14
  sdt 9
  tdt
  ```
  Close console / let 1 frame render.
- **Steps (Repro B — `Actor::Kill` essential knockdown):**
  ```
  player.moveto 00033907
  prid 00033907
  SetActorFullName "AAAA...<220 'A' chars>...AAAA"
  kill
  ```
  (Or any essential NPC such as Baurus `00033907` / Jauffre `00023999` / Martin `00033908`.)
- **Oracle:** Immediate `0xC0000409` (`STATUS_STACK_BUFFER_OVERRUN`) in both Repro A and Repro B. Fix: use `snprintf` (and enlarge buffers) in `PrintActorInfo`, `Actor::Kill`, and `Actor::SpeakSoundFunction`.

---

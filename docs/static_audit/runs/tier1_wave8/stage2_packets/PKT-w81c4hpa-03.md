## EVIDENCE_PACKET: PKT-w81c4hpa-03

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81c4hpa-03`
- **Merged Stage-1 Leads:** `["w8_1c4_hpa-L04"]`
- **Playbook Rule & Axes:** `PB-004`, `PB-012` (`BUFFER_ARITHMETIC`, `RAW_PTR_LIFETIME`)
- **Primary Location & Symbol:** `src/Oblivion/AI/HighProcess.cpp:4299-4462` (`HighProcess::ProcessGreet`)
- **Impact Class:** `HEAP_STACK_OVERFLOW` (`NULL_DEREF_CRASH`)
- **`pr_relation`:** `NONE` *(Untouched by PR `#115`/`fork#16`; distinct from `G-174` `Main::DisplayDebugText` and `G-188` `PrintActorInfo`/`Actor::Kill`/`SpeakSoundFunction`.)*

### Block 2: Defect Claim & Violated Engine Invariant
Fixed stack buffers formatted with user/mod-controlled actor names and dialogue response strings must be length-bounded (`_snprintf` + NUL termination), and actor process pointers must be verified non-null before virtual dispatch. In `HighProcess::ProcessGreet`, `char buffer[0x104]` (`260` bytes) is populated with unbounded `sprintf(buffer, "'%s' :%s", apActor->GetFullName(), pResponse->GetText().String())` (`4422`) whenever `bGeneralSubtitles` and `Interface::GetFullHelp()` (toggled by console `tfh`) are enabled, smashing the stack (`/GS` `0xC0000409`) whenever `strlen(name) + strlen(response) >= 256`. Separately, lines `4369` and `4402` execute `((Actor*)ptarget)->GetCurrentAIProcess()->SetLastGreeted(apActor)` without checking `ptarget->IsActor()` or `GetCurrentAIProcess() != nullptr` (unlike line `4458` in the same function).

### Block 3: Verbatim Primary & Multi-Hop Code Slices

1. **Primary defect (`src/Oblivion/AI/HighProcess.cpp:4299-4307, 4364-4372, 4399-4430, 4456-4461`):**
```cpp
void HighProcess::ProcessGreet(Actor* apActor, TESTopic* apGreetTopic, bool abForceSub, bool abStop, bool abQue)
{
    char buffer[0x104];
    bool blocalFlag = false;
    TESObjectREFR* ptarget = apActor->GetDialogueItemTarget();
    apActor->SetDialogueItemTarget(0);
    if (!ptarget)
        ptarget = (TESObjectREFR*)pDialogTarget;
```
```cpp
            this->pgreettopic = (DialogueItem*)pVoice;
            this->pDialogTarget = (Actor*)ptarget;
            if (!pVoice)
                return;
            if (ptarget && !ptarget->GetDisabled())
                ((Actor*)ptarget)->GetCurrentAIProcess()->SetLastGreeted(apActor);
            bGreetingFlag = 1;
```
```cpp
        if (!pVoice)
            return;
        if (ptarget && !ptarget->GetDisabled())
            ((Actor*)ptarget)->GetCurrentAIProcess()->SetLastGreeted(apActor);
        pVoice->FirstResponse();
        DialogueResponse* pResponse = pVoice->GetCurrentResponse();
        if (!pResponse)
            return;
        this->bStop = (UInt8)abStop;
        this->fSoundDelay = apActor->SpeakSoundFunction(pResponse->GetVoice().String(), this->pSoundHandle[0], pResponse->GetEmotion(),
                                     pResponse->GetEmotionValue(), pResponse->GetText().Length(), 1, 0, 0, 1);
        SetupSpecialIdle(apActor);
        if (this->fSoundDelay <= 0.0f)
            blocalFlag = true;
        else
        {
            if (this->bStop)
                EndMoveMessage(apActor);
            if (bGeneralSubtitles.uValue.b && pResponse->GetText().String()
                && (abForceSub || apActor->GetDistanceFromReference(pPlayer, false) <= *fAIMinGreetingDistance.GetFloatPtr() * 2.0f))
            {
                if (Interface::GetFullHelp())
                {
                    sprintf(buffer, "'%s' :%s", apActor->GetFullName(), pResponse->GetText().String());
                    Interface::ShowText(buffer, pSoundHandle[0], 0, -1.0f);
                }
                else
                    Interface::ShowText(pResponse->GetText().String(), pSoundHandle[0], 0, -1.0f);
            }
            this->bGreetingFlag = 1;
            if (ptarget)
                pPlayer->bGreetingPlayer = 1;
        }
```
```cpp
    TESObjectREFR* pHeadingTarget = apActor->GetHeadingTarget();
    if (pHeadingTarget && pHeadingTarget->IsActor() && ((Actor*)pHeadingTarget)->GetCurrentAIProcess())
        ((Actor*)pHeadingTarget)->GetCurrentAIProcess()->SetLastGreeted(0);
```

2. **Reachable callers (`src/TESShared/TESScriptFunctions.cpp:4627`, `8554-8565`, `8646-8659`):**
```cpp
Interface::PrintLine("Toggle Full Help %s", Interface::GetFullHelp() ? "shown." : "hidden.");
```
```cpp
    if (pactor && ptarget)
    {
        if (pactor->GetCurrentAIProcess())
        {
            pactor->GetCurrentAIProcess()->ClearScriptHeadTrackTarget();
            pactor->GetCurrentAIProcess()->SetActionHeadTrackTarget(ptarget);
            pactor->SetDialogueItemTarget(ptarget);
            pactor->GetCurrentAIProcess()->ProcessGreet(pactor, ptopic, bforcesub, 0, 0);
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Toggle | `ToggleFullHelp` (`tfh`, `TESScriptFunctions.cpp:4627`) | `N/A` | Standard console command enabling `Interface::GetFullHelp()`. |
| Caller | `Script::SayTo` (`TESScriptFunctions.cpp:8554-8565`) | `NO` | Checks `pactor->GetCurrentAIProcess()` but NOT `ptarget->GetCurrentAIProcess()`, passes `abForceSub` (`bforcesub=1`) and `abQue=0` straight into `ProcessGreet`. |
| Caller | `Script::Say` (`TESScriptFunctions.cpp:8646-8659`) | `NO` | Invokes `ProcessGreet` directly on any NPC/topic with `abForceSub`. |
| Caller | `HighProcess::Update` / `Character.cpp` (`~25` sites) | `NO` | Normal NPC ambient greetings (`HELLO`, combat barks, crime yells) reach `ProcessGreet` whenever an NPC speaks near `pPlayer`. |
| Sink 1 | `HighProcess::ProcessGreet` (`HighProcess.cpp:4301, 4422`) | `NO` | Unbounded `sprintf` into `char buffer[0x104]` (`260` B). |
| Sink 2 | `HighProcess::ProcessGreet` (`HighProcess.cpp:4369, 4402`) | `NO` | Virtual call `((Actor*)ptarget)->GetCurrentAIProcess()->SetLastGreeted(apActor)` (`BaseProcess.h:947`) with no `IsActor()` or `GetCurrentAIProcess() != nullptr` guard. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0 (Stack smash):** Enable General Subtitles (`bGeneralSubtitles = 1`, standard gameplay setting) and run console `tfh` (`ToggleFullHelp`), setting `Interface::GetFullHelp() == true`.
- **T1:** Give an NPC a long name (`>= 250` chars via `.esp` or OBSE `SetActorFullName`, as proven in `G-188`) or use a modded dialogue topic whose response text + actor name totals `>= 256` bytes.
- **T2:** Walk near the NPC (or invoke `<npc>.Say HELLO 1`) so `HighProcess::ProcessGreet` executes with `fSoundDelay > 0.0f` and enters `if (Interface::GetFullHelp())` (`HighProcess.cpp:4420`).
- **T3 (Fault):** `sprintf(buffer, "'%s' :%s", ...)` (`HighProcess.cpp:4422`) writes past `buffer[0x104]`, corrupting the `/GS` stack canary and terminating with `0xC0000409` (`STATUS_STACK_BUFFER_OVERRUN`) upon function return.
- **T0'–T3' (Null process):** Invoke `<npc>.SayTo <processless_actor> HELLO 1` (e.g., an unloaded/not-yet-processed actor or an actor whose `pCurrentProcess == nullptr` without `GetDisabled()` set); line `4402` performs a virtual call through null `GetCurrentAIProcess()` -> `0xC0000005`.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `G-166` (`MagicShaderHitEffect.cpp:290`), `G-174` (`Main::DisplayDebugText`), `G-187` (`TES::SaveWorld`), `G-188` (`PrintActorInfo`, `Actor::Kill`, `Actor::SpeakSoundFunction`), `S-146` (`PlayerCharacter.cpp` 7 `sprintf` sites) — same fixed `char[0x104]`/`char[200]` `sprintf` bug family.
- **Sink Call-Site Siblings:** `HighProcess::ProcessGreet` line `4458` already demonstrates the required guard (`if (pHeadingTarget && pHeadingTarget->IsActor() && ((Actor*)pHeadingTarget)->GetCurrentAIProcess())`), which lines `4368` and `4401` lack.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- **Counter-argument 1 (Vanilla response length):** Stock Construction Set caps `NAM1` response strings at 150 chars, so vanilla-only response + short vanilla NPC name (< 100 chars) stays under 260 bytes. However, modded `.esp` files, OBSE `SetActorFullName` / `SetResponseText`, and localized long subtitles easily exceed 255 bytes combined (identical threat model to confirmed `G-174` and `G-188`).
- **Counter-argument 2 (`tfh` requirement):** Reaching line `4422` requires `Interface::GetFullHelp()` (`tfh` console command, a standard user/modder debug command, identical to `sdt 0`/`sdt 9` in confirmed `G-174`/`G-188`).
- **Counter-argument 3 (Lines `4369`/`4402` null `GetCurrentAIProcess()`):** Normally enabled actors have a non-null `pCurrentProcess`, and `!ptarget->GetDisabled()` filters disabled actors; however, an actor whose `pCurrentProcess` is `nullptr` (e.g., fresh unloaded/unprocessed actor or `SayTo` passing a non-actor ref via OBSE/script or mid-load state) bypasses `!ptarget->GetDisabled()`.

---

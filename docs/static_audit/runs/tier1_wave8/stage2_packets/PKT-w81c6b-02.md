## EVIDENCE_PACKET: PKT-w81c6b-02

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81c6b-02`
- **Merged Stage-1 Leads:** `["w8_1c6_b-L11"]`
- **Playbook Rule & Axes:** `PB-001`, `PB-009` (`RAW_PTR_LIFETIME`, `TEARDOWN_ORDER`)
- **Primary Location & Symbol:** `src/Oblivion/AI/DialoguePackage.cpp:317-325` (`DialoguePackage::Speak`)
- **Impact Class:** `UAF_CRASH`
- **`pr_relation`:** `NONE` *(Not tracked in `G-154..G-189` or `S-1..S-151`; no open PR touches `DialoguePackage.cpp`.)*

### Block 2: Defect Claim & Violated Engine Invariant
An active `DialoguePackage` object (`this`) and its owned `Conversation* pConversation` must remain alive across every sub-call made by `DialoguePackage::Speak()`. At `DialoguePackage.cpp:320`, `Speak()` synchronously executes `pCurrentItem->RunResult()` (`DialogueItem.cpp:282-291` -> `TESTopicInfo::RunResult` at `TESTopicInfo.cpp:1086-1098` -> `Script::Run`), which can end or interrupt the NPC-to-NPC conversation (e.g., `evp` / `EvaluatePackage`, `StartCombat`, `Disable`, `Kill`, `MoveTo`) and synchronously invoke `Character::EndDialogue()` (`Character.cpp:1606-1704`) -> `delete pdpack;` (`:1703`) -> `~DialoguePackage()` -> `delete pConversation;` (`DialoguePackage.cpp:103`). Control then returns directly to `DialoguePackage.cpp:321-322` and unconditionally dereferences freed `this` and freed `pConversation` (`pConversation->NextItem(); pCurrentItem = ...`), causing deterministic `0xC0000005` UAF under `--guard-heap 1`.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

```cpp
// src/Oblivion/AI/DialoguePackage.cpp:99-104 (destructor deletes pConversation)
DialoguePackage::~DialoguePackage()
{
    if (this == pPlayer->pClosesConversation)
        pPlayer->pClosesConversation = 0;
    delete pConversation;
}
```

```cpp
// src/Oblivion/AI/DialoguePackage.cpp:287-339 (Speak calls RunResult then uses this & pConversation)
void DialoguePackage::Speak(bool abUseSound)
{
    if (!bWaitingforLipFile)
    {
        if (!pCurrentItem)
        {
            if (!pConversation)
            {
                pActor->SetActionComplete(1);
                pTargetActor->SetActionComplete(1);
                return;
            }
            pConversation->FirstItem();
            pCurrentItem = (DialogueItem*)((DialogueItem*)pConversation)->GetCurrentResponse();
            if (pCurrentItem)
            {
                pCurrentItem->FirstResponse();
                pCurrentResponse = pCurrentItem->GetCurrentResponse();
            }
            else
            {
                pActor->SetActionComplete(1);
                pTargetActor->SetActionComplete(1);
            }
        }
        else if (pCurrentResponse)
        {
            pCurrentItem->NextResponse();
            pCurrentResponse = pCurrentItem->GetCurrentResponse();
        }
        if (!pCurrentResponse)
        {
            if (pCurrentItem)
                pCurrentItem->RunResult();
            pConversation->NextItem();
            pCurrentItem = (DialogueItem*)((DialogueItem*)pConversation)->GetCurrentResponse();
        }
    }
    if (pCurrentItem)
    {
        if (!pCurrentResponse)
        {
            pCurrentItem->FirstResponse();
            pCurrentResponse = pCurrentItem->GetCurrentResponse();
            if (!pCurrentResponse)
                Warning("No responses found for conversation Topic Info (%08X).", ((TESForm*)pCurrentItem->GetInfo())->GetFormID());
            if (!pCurrentResponse)
                return;
        }
        Actor* pact = dynamic_cast<Actor*>(pCurrentItem->GetSpeaker());
```

```cpp
// src/Oblivion/Dialogue/DialogueItem.cpp:282-291 (synchronous result script dispatch)
void DialogueItem::RunResult()
{
    if (!pInfo)
        return;
    if (!this->pInfo->IsRunImmediately())
    {
        pInfo->AddTopicList();
        pInfo->RunResult(pSpeaker);
    }
}
```

```cpp
// src/TESShared/TESTopicInfo.cpp:1086-1098 (runs script inline)
void TESTopicInfo::RunResult(TESObjectREFR* apRef)
{
    if (!apRef)
        return;
    Script* apResultScript = GetResultScript();
    if (Script::GetProcessScripts() && apResultScript && apResultScript->GetHeader()->dataSize)
        apResultScript->Run(apRef, apRef->GetExtra()->GetScriptLocals(), 0, 1);
    if (!IsInfoRefusal())
    {
        bSaidOnce = 1;
        AddChange(CHANGE_TOPIC_SAIDONCE);
    }
}
```

```cpp
// src/Oblivion/AI/Character.cpp:1606-1623, 1700-1704 (immediate delete pdpack)
void Character::EndDialogue()
{
    if (!pCurrentProcess || pSaveLoadGame->GetLoading())
        return;
    TESPackage* package = this->pCurrentProcess->pCurrentPackage;
    if (!package || package->GetPackType() != 0x12)
    {
        TESObjectREFR* pdialogHeadTarget = pCurrentProcess->GetCurrentHeadTrackTarget(BaseProcess::HEAD_TRACK_TYPE_DIALOG);
        pCurrentProcess->ClearDialogHeadTrackTarget();
        pCurrentProcess->SetDefaultHeadTrackTarget(pdialogHeadTarget);
        fUpdateTargetTimer = 1.0f;
        return;
    }
    DialoguePackage* pdpack = dynamic_cast<DialoguePackage*>(package);
    if (!pdpack)
        return;
    if (pdpack->phandle)
        pdpack->DeleteSoundHandle();
// ... restores packages on pconact & ptaract ...
    if (pSaveLoadGame->GetLoading())
        pSaveLoadGame->DeleteForm(pdpack);
    else
        delete pdpack;
}
```

```cpp
// src/Oblivion/AI/HighProcess.cpp:2871-2874 & MiddleHighProcess.cpp:1215-1216 (unpinned callers)
    if (pdpack->phandle && ((TESGameSoundHandle*)pdpack->phandle)->IsPlaying())
        return;
    pdpack->Speak(1);
}
// MiddleHighProcess.cpp:1215
    pdpack->Speak(0);
}
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Caller 1 | `HighProcess::ProcessDialogue` (`HighProcess.cpp:2873`) | `NO` | Calls `pdpack->Speak(1)` directly on raw `DialoguePackage*` with no refcount/pin or deferred-delete guard. |
| Caller 2 | `MiddleHighProcess::ProcessDialogue` (`MiddleHighProcess.cpp:1215`) | `NO` | Calls `pdpack->Speak(0)` directly on raw `DialoguePackage*` with no lifetime pin. |
| Re-entrant Hook | `DialogueItem::RunResult` (`DialogueItem.cpp:282-291`) -> `TESTopicInfo::RunResult` (`TESTopicInfo.cpp:1086-1098`) | `NO` | Executes `apResultScript->Run(apRef, ...)` synchronously inline during `Speak()` whenever `!pInfo->IsRunImmediately()`. |
| Destructor Sink | `Actor::EndInterruptPackage` (`Actor.cpp:7958`) -> `Character::EndDialogue` (`Character.cpp:1703`) | `NO` (immediate `delete`) | Calls `delete pdpack;` immediately when `!pSaveLoadGame->GetLoading()`, running `~DialoguePackage()` -> `delete pConversation;` while `Speak()` is still on the call stack. |
| Fault Site | `DialoguePackage::Speak` (`DialoguePackage.cpp:321-322, 325, 395-396`) | `NO` | Reads `this->pConversation` from freed `this`, invokes `NextItem()` on freed `pConversation`, writes `this->pCurrentItem` into freed `this`, and dereferences `this->pActor`/`pTargetActor`. |
| Thread | Main Thread only | `N/A` | All AI package ticks and script execution occur on the Main Thread. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..T5`)
- **T0 (Setup):** Two NPCs engage in an NPC-to-NPC conversation (`Character::StartConversation`, `Character.cpp:938`) whose `TESTopicInfo` has a non-`RunImmediately` result script that calls `Disable`, `Kill`, `StartCombat player`, or `evp` (or any vanilla/mod quest conversation whose end-of-line result script triggers combat/disable/package-reeval on the speaker or target).
- **T1 (Final response completes):** On the AI tick after the line finishes playing, `HighProcess.cpp:2873` calls `pdpack->Speak(1)` (or `MiddleHighProcess.cpp:1215` calls `pdpack->Speak(0)`).
- **T2 (Synchronous result script):** `pCurrentItem->NextResponse()` exhausts the responses (`pCurrentResponse == nullptr`), entering `DialoguePackage.cpp:317-320` and calling `pCurrentItem->RunResult()` -> `TESTopicInfo::RunResult(pSpeaker)` -> `apResultScript->Run(...)`.
- **T3 (Re-entrant self-destruction):** The result script executes `Disable` / `Kill` / `StartCombat` / `evp` on `pSpeaker`, invoking `Actor::EndInterruptPackage()` (`Actor.cpp:7958`) -> `Character::EndDialogue()` (`Character.cpp:1703`) -> `delete pdpack;` -> `DialoguePackage::~DialoguePackage()` (`DialoguePackage.cpp:103`) -> `delete pConversation;`.
- **T4 (Freed memory unmapped):** Under `--guard-heap 1`, both `pdpack` (`this`) and `pConversation` slabs are immediately unmapped.
- **T5 (Crash):** `RunResult()` returns to `DialoguePackage.cpp:321`: `pConversation->NextItem()` reads `this->pConversation` from freed `this` and dereferences freed `pConversation` -> immediate `0xC0000005` UAF crash.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `MenuTopic::FillTopicList` / `DialogMenu.cpp:641,674` run `TESTopicInfo::RunResult` for player-NPC dialogue (not using `DialoguePackage`). `HighProcess.cpp:2248,4398,10025` call `pgreettopic->RunResult()` on `HighProcess::pgreettopic` (separate `DialogueItem*` owned by `HighProcess`).
- **Sink Call-Site Siblings:** `DialoguePackage::Speak` has only 2 callers (`HighProcess.cpp:2873` and `MiddleHighProcess.cpp:1215`); neither guards against `pdpack` destruction during `Speak()`.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- `DialogueItem::RunResult()` skips `pInfo->RunResult(pSpeaker)` when `pInfo->IsRunImmediately()` is true (`DialogueItem.cpp:286`). Thus only `TESTopicInfo` records WITHOUT the `Run Immediately` flag (the default for standard end-of-response result scripts in Oblivion/mods) trigger this path.
- Note that `pConversation` is also dereferenced at line 321 even if `pCurrentItem` was non-null only via a valid `pConversation`; so the crash requires `RunResult()` to actually destroy `pdpack` (e.g., via `StartCombat`, `Kill`, `Disable`, or `EvaluatePackage` inside the topic info's result script—a very common vanilla/mod quest scripting pattern for NPC-to-NPC ambush/cutscene conversations).

---

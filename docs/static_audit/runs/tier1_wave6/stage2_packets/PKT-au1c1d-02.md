## EVIDENCE_PACKET: PKT-au1c1d-02

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-au1c1d-02`
- **Merged Stage-1 Leads:** `["AU-1C-1d-L02"]`
- **Playbook Rule & Axes:** `PB-001` (`RAW_PTR_LIFETIME`, `TEARDOWN_ORDER`, `SAVELOAD_SYMMETRY`)
- **Primary Location & Symbol:** `src/Oblivion/Dialogue/MenuTopic.cpp:458-466` (`MenuTopicManager::FillTopicList`) & `src/TESShared/ExtraDataObjects.cpp:208-217` (`ExtraInfoGeneralTopic::~ExtraInfoGeneralTopic`)
- **Impact Class:** `UAF_CRASH` (Immediate Dangling `MenuTopic*` -> UAF & Double-Free)
- **`pr_relation`:** `OVERLAPS_OPEN_PR(#144)_STILL_PRESENT` *(PR `#144` touches `ExtraDataList.cpp`, not `MenuTopic.cpp` or `ExtraInfoGeneralTopic`. Note: Stage 1's narrow null-deref claim at `ExtraDataObjects.cpp:210` is `FP-004`, superseded by this caller-induced UAF/double-free discovered during Stage-2 closure.)*

### Block 2: Defect Claim & Violated Engine Invariant
`ExtraInfoGeneralTopic::pInfoGen` holds an owning raw `MenuTopic*` pointer that `MenuTopicManager::ClearTopicList` explicitly skips deleting (`if (!bGeneralTopic) delete ...`) so `~ExtraInfoGeneralTopic()` remains the sole owner. In `MenuTopicManager::FillTopicList`, when Rumors topic `0xD7` matches a non-`SayOnce` `TESTopicInfo` whose `MenuTopic` has no non-empty responses (`!pMenuTopic->FirstResponse()`, or is already in `lTopics`), line 462 stores `pMenuTopic` in `pSpeaker`'s `ExtraInfoGeneralTopic`, and **4 lines later** line 466 immediately executes `delete pMenuTopic` without clearing `ExtraInfoGeneralTopic`. Any subsequent dialogue reopen, `.ess` save, or actor teardown dereferences/writes/double-frees the freed `MenuTopic*`.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

```cpp
// src/TESShared/ExtraDataObjects.h:443-453
class ExtraInfoGeneralTopic : public BSExtraData
{
public:
    ExtraInfoGeneralTopic(MenuTopic* value);
    virtual ~ExtraInfoGeneralTopic();

    MenuTopic* pInfoGen;     // 0C. Name src: OR PDB
};
```

```cpp
// src/TESShared/ExtraDataObjects.cpp:208-217
ExtraInfoGeneralTopic::~ExtraInfoGeneralTopic()
{
    pInfoGen->bGeneralTopic = false;
    MenuTopic* owned = this->pInfoGen;
    if (owned)
    {
        owned->~MenuTopic();
        operator delete(owned);
    }
}
```

```cpp
// src/Oblivion/Dialogue/MenuTopic.cpp:48-59 & 92-98 & 223-227
MenuTopic::~MenuTopic()
{
    if (!bGeneralTopic)
    {
        BSSimpleList<DialogueResponse*>* pList = (BSSimpleList<DialogueResponse*>*)&lResponses;
        while (pList && !pList->IsEmpty())
        {
            delete pList->m_item;
            pList->RemoveHead();
        }
    }
}
// Inside MenuTopic::MenuTopic(...) (lines 92-98):
    if (apTopic->GetFormID() == 0xD7)
    {
        bGeneralTopic = true;
        bTopicIsChoice = 0;
    }
    else
        bGeneralTopic = false;
// MenuTopic::FirstResponse (lines 223-227):
bool MenuTopic::FirstResponse()
{
    pCurrentResponse = &lResponses;
    return pCurrentResponse && pCurrentResponse->m_item;
}
```

```cpp
// src/Oblivion/Dialogue/MenuTopic.cpp:434-468 (MenuTopicManager::FillTopicList)
        if (pTopic->GetFormID() == 0xD7 && !pactor->HasNoRumors())
        {
            MenuTopic* pGreeting = ((TESObjectREFR*)this->pSpeaker)->GetExtra()->GetInfoGeneralTopic((TESObjectREFR*)this->pSpeaker);
            if (pGreeting && !bGreeting)
            {
                if (pGreeting->FirstResponse() && !bGreeting && !this->lTopics.IsInList(pGreeting))
                    lTopics.Append(pGreeting);
                bGreeting = true;
            }
        }
        bool bDispositionFailure = false;
        TESTopicInfo* pInfo = pTopic->GetMatchingInfo(bDispositionFailure, (TESObjectREFR*)this->pSpeaker, pPlayer);
        if (!pInfo)
            continue;
        TESQuest* pQuest = pTopic->GetOwnerQuest(pInfo);
        bool bStore = false;
        bool bAdd = true;
        if (pTopic->GetFormID() == 0xD7)
        {
            if (!bGreeting && !pactor->HasNoRumors())
                bStore = true;
            else
                bAdd = false;
        }
        MenuTopic* pMenuTopic = 0;
        if (bAdd)
            pMenuTopic = new MenuTopic(pQuest, pTopic, pInfo, (TESObjectREFR*)this->pSpeaker, bDispositionFailure);
        if (bStore && !pMenuTopic->GetInfo()->IsSayOnce())
            ((TESObjectREFR*)this->pSpeaker)->GetExtra()->SetInfoGeneralTopic(pMenuTopic);
        if (bAdd && pMenuTopic->FirstResponse() && !lTopics.IsInList(pMenuTopic))
            lTopics.Append(pMenuTopic);
        else if (pMenuTopic)
            delete pMenuTopic;
    }
}
```

```cpp
// src/TESShared/ExtraDataList.cpp:697-703, 1167-1176 & 6148-6170
        case EXTRA_INFO_GENERAL_TOPIC:
        {
            ExtraInfoGeneralTopic* pinfoGeneralTopic = dynamic_cast<ExtraInfoGeneralTopic*>(work);
            if (pinfoGeneralTopic->pInfoGen)
                isize += pinfoGeneralTopic->pInfoGen->GetSaveSize();
            break;
        }
// SaveGame (lines 1167-1176):
        case EXTRA_INFO_GENERAL_TOPIC:
        {
            ExtraInfoGeneralTopic* pinfoGeneralTopic = dynamic_cast<ExtraInfoGeneralTopic*>(work);
            if (pinfoGeneralTopic->pInfoGen)
            {
                pSaveLoadGame->SaveGameData(&cextratype, 1);
                pinfoGeneralTopic->pInfoGen->SaveGame();
            }
            break;
        }
// SetInfoGeneralTopic & GetInfoGeneralTopic (lines 6148-6170):
void ExtraDataList::SetInfoGeneralTopic(MenuTopic* apItem)
{
    ExtraInfoGeneralTopic* pextra = (ExtraInfoGeneralTopic*)GetExtraData(EXTRA_INFO_GENERAL_TOPIC);
    if (!pextra)
        AddExtra(new ExtraInfoGeneralTopic(apItem));
    else
        pextra->pInfoGen = apItem;
}

MenuTopic* ExtraDataList::GetInfoGeneralTopic(TESObjectREFR* apSpeaker)
{
    MenuTopic* pItem = 0;
    ExtraInfoGeneralTopic* pextra = (ExtraInfoGeneralTopic*)GetExtraData(EXTRA_INFO_GENERAL_TOPIC);
    if (pextra)
    {
        pItem = pextra->pInfoGen;
        if (pItem && pItem->GetResponseListEmpty())
            pItem->FillResponseList(pItem->pQuest, pItem->pTopic, pItem->GetInfo(), apSpeaker);
    }
    return pItem;
}
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Writer + Immediate Free | `MenuTopicManager::FillTopicList` (`MenuTopic.cpp:461-466`) | `NO` | Stores `pMenuTopic` in `ExtraInfoGeneralTopic`, then `delete pMenuTopic` if `!pMenuTopic->FirstResponse()` without removing `EXTRA_INFO_GENERAL_TOPIC`. |
| Overwrite Leak | `ExtraDataList::SetInfoGeneralTopic` (`ExtraDataList.cpp:6148-6155`) | `NO` | Overwrites existing `pextra->pInfoGen = apItem` without freeing prior owned `MenuTopic*`. |
| Load Writer | `ExtraDataList::LoadGame` (`ExtraDataList.cpp:4734-4747`) | `YES` | Only calls `SetInfoGeneralTopic` when `pmenuTopic->GetInfo()` is non-null; otherwise deletes locally. |
| Save / Size Deref | `ExtraDataList::GetSaveSize` (`:701`), `SaveGame` (`:1173`) | `NO` | Calls `pInfoGen->GetSaveSize()` (`strlen(cTopicText.m_data)`) and `SaveGame()` on freed `MenuTopic*`. |
| Reopen Deref | `ExtraDataList::GetInfoGeneralTopic` (`:6166-6167`) | `NO` | Reads `pItem->GetResponseListEmpty()` and calls `FillResponseList` on freed `MenuTopic*`. |
| Teardown Double-Free | `~ExtraInfoGeneralTopic` (`ExtraDataObjects.cpp:208-217`) | `NO` | Writes `pInfoGen->bGeneralTopic = false` into freed memory, runs `~MenuTopic()`, and double-`operator delete`s `owned`. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..T5`)
- **T0:** A plugin (or quest state) provides a matching Rumors (`0x000000D7`) `TESTopicInfo` whose `SayOnce` flag is clear and whose response text is empty (`cResponseText.Length() == 0`), causing `MenuTopic::FillResponseList` (`MenuTopic.cpp:75`) to append zero `DialogueResponse*` entries (`lResponses` empty).
- **T1:** Player initiates dialogue with an NPC (`pSpeaker`) who does not yet have `EXTRA_INFO_GENERAL_TOPIC` and does not have `HasNoRumors()`.
- **T2:** `MenuTopicManager::FillTopicList` (`MenuTopic.cpp:451-462`) sets `bStore = true`, `bAdd = true`, allocates `pMenuTopic = new MenuTopic(...)` (with `lResponses` empty and `bGeneralTopic = true`), and attaches it to `pSpeaker` via `SetInfoGeneralTopic(pMenuTopic)`.
- **T3:** Line 463 evaluates `pMenuTopic->FirstResponse()`, which returns `false` because `lResponses.m_item == 0`. Control falls into lines 465-466 (`else if (pMenuTopic) delete pMenuTopic;`), freeing `pMenuTopic` while `pSpeaker->m_Extra` retains `ExtraInfoGeneralTopic::pInfoGen == pMenuTopic`.
- **T4:** Under `--guard-heap 1`, the page backing `pMenuTopic` is unmapped immediately.
- **T5:** Player closes dialogue and executes `save` (or talks to `pSpeaker` again, or loads a save triggering `Revert` -> `RemoveExtra(EXTRA_INFO_GENERAL_TOPIC)`): `ExtraDataList::GetSaveSize` (`:701`), `GetInfoGeneralTopic` (`:6166`), or `~ExtraInfoGeneralTopic` (`ExtraDataObjects.cpp:210`) immediately faults with `0xC0000005`.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:**
  - `ExtraDataObjects.cpp:210` (`pInfoGen->bGeneralTopic = false` before `if (owned)`): Proven `FP-004` for nullptr (both callers pass non-null `new MenuTopic`), but **actively amplifies** the UAF into an immediate write-after-free + double-free when `MenuTopic.cpp:466` frees `pInfoGen`.
  - `MenuTopicManager::ClearTopicList` (`MenuTopic.cpp:261-262`): Correctly skips `delete` when `bGeneralTopic == true`, confirming `ExtraInfoGeneralTopic` is meant to be the sole owner—making line 466's unconditional `delete pMenuTopic` an explicit ownership bug.
  - `MenuTopicManager::Initialize` (`MenuTopic.cpp:346-347`): Only handles greeting topic, never calls `SetInfoGeneralTopic`.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
1. **Vanilla `Oblivion.esm` Rumor `INFO`s:** In unmodded `Oblivion.esm`, most Rumors (`0xD7`) `INFO` entries have non-empty response text, so `FirstResponse()` normally returns `true` (meaning a minimal `.esp` with an empty-response Rumors `INFO` is the cleanest deterministic Stage-4 repro, unless a vanilla Rumors `INFO` with empty text exists).
2. **Duplicate `0xD7` in `pPlayer->GetTopicList()`:** Even with non-empty response text, `bGreeting` is set to `true` only on line 441 (when `GetInfoGeneralTopic` already existed); if `0xD7` ever appears twice in `apList` on a fresh NPC, the second iteration sees `bGreeting == false` and `bStore == true`, allocates a new `pMenuTopic`, overwrites `pextra->pInfoGen` (leaking the first), and if somehow already in `lTopics` would delete it (unlikely since pointer differs). Empty-response Rumor `INFO` is the direct, deterministic trigger.

---

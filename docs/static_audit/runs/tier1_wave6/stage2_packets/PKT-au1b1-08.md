## EVIDENCE_PACKET: PKT-au1b1-08

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-au1b1-08`
- **Merged Stage-1 Leads:** `["AU-1B-1-L09", "AU-1B-1-L10"]`
- **Playbook Rule & Axes:** `PB-009` (`ITERATOR_INVALIDATION`, `RAW_PTR_LIFETIME`)
- **Primary Location & Symbol:** `src/TESShared/InventoryChanges.cpp:7381-7512` (`InventoryChanges::RemoveNonStolenItems`, `InventoryChanges::RemoveStolenItems`)
- **Impact Class:** `UAF_CRASH` (freed `BSSimpleList<ExtraDataList*>` node `plistextra` UAF + freed `ItemChange* pInventoryItem` UAF after `RemoveItem`)
- **`pr_relation`:** `NONE` *(Neither PR `#144` nor PR `#155` touches `RemoveNonStolenItems` or `RemoveStolenItems`; no duplicate in `G-154..G-175` or `S-1..S-56`.)*

### Block 2: Defect Claim & Violated Engine Invariant
Loops walking `pInventoryItem->pExtraObjectList` must not dereference `plistextra->m_pkNext` or `pInventoryItem->pExtraObjectList` after invoking `RemoveItem()` without re-validating that both `pInventoryItem` and `plistextra` survived. In `InventoryChanges::RemoveNonStolenItems` (`7381-7435`, invoked on every jail release from `PlayerCharacter.cpp:7793`), the owned-stack branch (`7407-7412`) computes `inumber = GetAmountNonDefaultExtra() + GetAmountDefaultExtra()` (which counts *nodes*, not summed stack counts, and mutates `pExtraObjectList` by deleting count-only nodes) and calls `RemoveItem(..., pInventoryItem->iNumber - inumber, apExtra = 0, ...)`, then falls through to `plistextra = plistextra->m_pkNext` (`7429`) without resetting `plistextra`. When `RemoveItem` removes the head node (`BSSimpleList::Remove` -> `RemoveHead()` copies `m_pkNext->m_item` into the head and executes `delete m_pkNext`), `plistextra` pointing at the second node (`m_pkNext`) is **freed**, causing an immediate UAF read at line `7429`. Separately, in both `RemoveNonStolenItems` (`7416-7426`, `bReset` branch) and its sibling `RemoveStolenItems` (`7472-7500`, `bMore` branch), when `uiStacks / uiCount > 1` they assume `RemoveItem` cannot free `pInventoryItem` and immediately read `pInventoryItem->pExtraObjectList` (`7426`, `7496`) without re-fetching `pInventoryItem` via `GetObjectInList` — violating `RemoveItem:6813`, which deletes `pitem` whenever `!pitem->iNumber && !iBase` regardless of whether `pExtraObjectList` still has nodes.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

```cpp
// src/TESShared/InventoryChanges.cpp:7381-7435 (RemoveNonStolenItems)
void InventoryChanges::RemoveNonStolenItems(TESObjectREFR* apRef, TESObjectREFR* apNewContainer)
{
    BSSimpleList<ItemChange*>* pListInv = this->pListofChanges;
    while (pListInv && !pListInv->IsEmpty())
    {
        bool bflag = false;
        ItemChange* pInventoryItem = pListInv->m_item;
        if (!pInventoryItem || pInventoryItem->iNumber <= 0)
        {
            pListInv = pListInv->m_pkNext;
            continue;
        }
        BSSimpleList<ExtraDataList*>* plistextra = pInventoryItem->pExtraObjectList;
        TESBoundObject* pObj = pInventoryItem->pContainerObj;
        if (!plistextra || !plistextra->m_item)
        {
            this->RemoveItem(apRef, pObj, 0, pInventoryItem->iNumber, 0, 0, apNewContainer, 0, 0, 1, 0);
            pListInv = this->pListofChanges;
            continue;
        }
        while (plistextra)
        {
            ExtraDataList* pextra = plistextra->m_item;
            if (!pextra)
                break;
            bool bReset = false;
            if (pextra->GetOwner() && pextra->GetOwner() != apNewContainer->GetObjectReference())
            {
                SInt32 inumber = pInventoryItem->GetAmountNonDefaultExtra() + pInventoryItem->GetAmountDefaultExtra();
                if (inumber > 0)
                    this->RemoveItem(apRef, pObj, 0, pInventoryItem->iNumber - inumber, 0, 0, apNewContainer, 0, 0, 1, 0);
            }
            else
            {
            UInt32 uiStacks = pInventoryItem->pExtraObjectList->ItemsInList();
            if (uiStacks <= 1) bflag = true;
            else bReset = true;
            this->RemoveItem(apRef, pObj, 0, pextra->GetCount(), pextra, 0, apNewContainer, 0, 0, 1, 0);
            }
            if (bflag)
            {
                pListInv = this->pListofChanges;
                plistextra = 0;
            }
            else if (bReset)
                plistextra = pInventoryItem->pExtraObjectList;
            else
            {
                plistextra = plistextra->m_pkNext;
                if (!plistextra)
                    pListInv = pListInv->m_pkNext;
            }
        }
    }
}
```

```cpp
// src/TESShared/InventoryChanges.cpp:7441-7512 (RemoveStolenItems)
void InventoryChanges::RemoveStolenItems(TESObjectREFR* apRef, TESObjectREFR* apStolenContainer, TESForm* apOwner)
{
    TESForm* pFilter = apOwner;
    BSSimpleList<ItemChange*>* pListInv = pListofChanges;
    while (pListInv)
    {
        BSSimpleList<ItemChange*>* pnext = pListInv->m_pkNext;
        if (pListInv->IsEmpty())
            return;
        ItemChange* pInventoryItem = pListInv->GetItem();
        bool bOnly = false;
        bool bflag = false;
        if (pInventoryItem && pInventoryItem->iNumber > 0 && !pInventoryItem->pContainerObj->GetQuestObject())
        {
            TESBoundObject* pObj = pInventoryItem->pContainerObj;
            BSSimpleList<ExtraDataList*>* plistextra = pInventoryItem->pExtraObjectList;
            if (plistextra && plistextra->GetItem())
            {
                do
                {
                    ExtraDataList* pextra = plistextra->GetItem();
                    if (!pextra)
                        break;
                    BSSimpleList<ExtraDataList*>* plistextranext = plistextra->m_pkNext;
                    bool bMore = false;
                    if ((!pFilter || pFilter == pextra->GetOwner()) && pextra->GetOwner()
                        && pextra->GetOwner() != (TESForm*)apRef)
                    {
                        UInt32 uiCount = pInventoryItem->pExtraObjectList->ItemsInList();
                        if (uiCount <= 1)
                            bOnly = true;
                        else
                            bMore = true;
                        if (pFilter)
                        {
                            BSStringT<char> pstring;
                            SInt32 iCount = pextra->GetCount();
                            const char* pszRemove = sRemoveItemfromInventory.String();
                            if (iCount > 1)
                                pstring.SPrintF("%i %s%s %s", iCount, TESFullName::GetFullName(pObj), sPlural.String(), pszRemove);
                            else
                                pstring.SPrintF("%s %s", TESFullName::GetFullName(pObj), pszRemove);
                            char icon[260];
                            sprintf(icon, "%s\\%s", "Icons", TESTexture::GetTextureName(pObj, pPlayer));
                            Interface::ShowNotify(pstring.m_data, 2.0f, (const char*)icon, (const char*)pPlayer->GetPickUpSoundName(pObj, 0, 0));
                        }
                        RemoveItem(apRef, pObj, 0, pextra->GetCount(), pextra, 0, apStolenContainer, 0, 0, 1, 0);
                        pListInv = this->pListofChanges;
                        if (bOnly)
                        {
                            bflag = true;  // the list changed: start over from its head
                            break;
                        }
                        if (bMore)
                        {
                            plistextra = pInventoryItem->pExtraObjectList;
                            if (!plistextra)
                            {
                                bflag = true;
                                break;
                            }
                            continue;
                        }
                    }
                    plistextra = plistextranext == plistextra->m_pkNext ? plistextranext : pInventoryItem->pExtraObjectList;
                } while (plistextra);
            }
            if (!bflag)
                pListInv = pnext == pListInv->m_pkNext ? pnext : pListofChanges;
        }
        else
            pListInv = pnext == pListInv->m_pkNext ? pnext : pListofChanges;
    }
}
```

```cpp
// src/TESShared/InventoryChanges.cpp:436-456 (GetAmountNonDefaultExtra mutates pExtraObjectList)
SInt32 ItemChange::GetAmountNonDefaultExtra()
{
    SInt32 icount = 0;
    BSSimpleList<ExtraDataList*>* pkFirst = pExtraObjectList;
    while (pkFirst && pkFirst->GetItem())
    {
        ExtraDataList* pExtra = pkFirst->m_item;
        if (!pExtra->IsExtraDefaultforContainer(false))
            icount++;
        pkFirst = pkFirst->m_pkNext;
        if (pExtra->ItemsInList() == 1 && pExtra->GetCount() > 1)
        {
            pExtra->RemoveCount();
            this->pExtraObjectList->Remove(pExtra);
            delete pExtra;
            pkFirst = pExtraObjectList;
            icount = 0;
        }
    }
    return icount;
}
```

```cpp
// src/TESShared/InventoryChanges.cpp:6578-6630 & 6810-6823 (RemoveItem unlinks head & deletes pitem)
            // Then the extra data lists, one stack at a time.
            if (ainumber > 0 && pitem->pExtraObjectList && !pitem->pExtraObjectList->IsEmpty())
            {
                BSSimpleList<ExtraDataList*>* pListIter = pitem->pExtraObjectList;
                while (pListIter->m_item && ainumber > 0)
                {
                    ...
                        SInt32 iorgCount = pExtraList->GetCount();
                        bool bWhole = false;
                        if (iorgCount <= ainumber && !pExtraList->GetLeveledItem())
                        {
                            pitem->iNumber -= iorgCount;
                            ainumber -= iorgCount;
                            pnewitem->iNumber += iorgCount;
                            pitem->pExtraObjectList->Remove(pExtraList);
                            pTaken = pExtraList;
                            bWhole = true;
                            ...
    pitem = GetObjectInList(apObject, true, 0);
    if (pitem)
    {
        if (!bdonotdelete && !plevelextra
            && ((!pitem->iNumber && !iBase)
                || (pitem->pExtraObjectList && pitem->pExtraObjectList->IsEmpty() && !pitem->iNumber)))
        {
            Tile* pstat = (Tile*)Tile::GetMenuByClass(Interface::eContainerMenu);
            ContainerMenu* pmenu = pstat ? (ContainerMenu*)pstat->GetMenu() : 0;
            if (!pmenu || !pmenu->bIsBarter)
                pitem->DeleteAllExtra();
            pListofChanges->Remove(pitem);
            delete pitem;
        }
```

```cpp
// src/Oblivion/AI/ModifierList.cpp:854-876 & src/TESShared/BSSimpleList.inl:113-124 (Remove -> RemoveHead deletes m_pkNext)
template <class T>
void BSSimpleList<T>::Remove(T item)
{
    if (!item)
        return;
    if (!m_pkNext && !m_item)
        return;
    BSSimpleList<T>* node = this;
    BSSimpleList<T>* prev = this;
    for (; node; node = node->m_pkNext)
    {
        if (node->m_item == item)
        {
            if (node == this)
                RemoveHead();
            else
            {
                prev->m_pkNext = node->m_pkNext;
                delete node;
            }
            return;
        }
        prev = node;
    }
}

template <class T> inline
void BSSimpleList<T>::RemoveHead()
{
    if (m_pkNext)
    {
        BSSimpleList<T>* pkNext = m_pkNext;
        m_pkNext = pkNext->m_pkNext;
        m_item = pkNext->m_item;
        delete pkNext;
    }
    else
        m_item = 0;
}
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Sink 1 (Freed `plistextra` UAF) | `InventoryChanges::RemoveNonStolenItems` (`InventoryChanges.cpp:7407-7412,7429`) | `NO` | Calls `RemoveItem(..., iNumber - inumber, apExtra=0)` which calls `pExtraObjectList->Remove(head)` -> `RemoveHead()` deleting `m_pkNext` (which `plistextra` points to on Iter 2), then reads `plistextra->m_pkNext` (`7429`). |
| Sink 2 (Freed `pInventoryItem` UAF) | `InventoryChanges::RemoveNonStolenItems` (`7416-7426`) & `InventoryChanges::RemoveStolenItems` (`7472-7500`) | `NO` | After `RemoveItem`, reads `pInventoryItem->pExtraObjectList` without re-fetching `pInventoryItem = GetObjectInList(pObj, true, 0)`, even though `RemoveItem:6813` deletes `pitem` whenever `!pitem->iNumber && !iBase`. |
| Callers (Main Thread) | `PlayerCharacter.cpp:7793` (`RemoveNonStolenItems` on jail release); `PlayerCharacter.cpp:6726` & `HighProcess.cpp:2931` (`RemoveStolenItems` on arrest / guard seizure) | `NO` | Standard core gameplay paths (jail arrest, guard fine payment, jail release). |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0 (Sink 1 — `RemoveNonStolenItems` freed `plistextra` UAF):** Player steals 3 stacks of 2 of the same stackable item `X` (e.g., 2 lockpicks/arrows/apples from NPC A, 2 from NPC B, 2 from NPC C -> 3 `ExtraDataList` nodes `[N0(ownerA, count=2), N1(ownerB, count=2), N2(ownerC, count=2)]`, `iNumber = 6`, each held as default-for-container extra so `iHeld == 6` and `iAvailable == 0`), gets arrested and sent to jail (items move to `PlayerCharacter::pPrisonContainer`, `iBase == 0`), and serves jail time.
- **T1:** On jail release, `PlayerCharacter.cpp:7793` calls `pPrisonContainer->GetContainerChanges()->RemoveNonStolenItems(pPrisonContainer, pPlayer)`.
- **T2 (Iter 1, `plistextra = N0`):** `pextra->GetOwner()` is `ownerA != pPlayer`. `inumber = GetAmountNonDefaultExtra() + GetAmountDefaultExtra() = 3`. Line `7411` calls `RemoveItem(..., ainumber = 6 - 3 = 3, apExtra = 0, ...)`. Inside `RemoveItem` (`6578-6630`): `N0` (count 2 <= 3) is removed via `Remove(N0->m_item)` -> `RemoveHead()` copies `N1->m_item` into `N0`, sets `N0->m_pkNext = N2`, and **`delete N1`** (`iNumber` becomes `4`, `ainumber` becomes `1`); next iteration reduces `N0` (`ownerB`) from count 2 to count 1 (`iNumber` becomes `3`, `ainumber = 0`). Back in `RemoveNonStolenItems`, line `7429` executes `plistextra = N0->m_pkNext`, advancing `plistextra` to **`N2`**.
- **T3 (Iter 2, `plistextra = N2`):** `pextra->GetOwner()` is `ownerC != pPlayer`. `inumber = 2` (nodes `N0` and `N2`). `pInventoryItem->iNumber - inumber = 3 - 2 = 1`. Line `7411` calls `RemoveItem(..., ainumber = 1, apExtra = 0, ...)`. Inside `RemoveItem`, the head node `N0` (`ownerB`, count `1 <= 1`) is removed via `Remove(N0->m_item)` -> `RemoveHead()` copies `N2->m_item` into `N0`, sets `N0->m_pkNext = 0`, and **`delete N2`**!
- **T4:** Back in `RemoveNonStolenItems`, `bflag` and `bReset` are `false`. Line `7429` executes `plistextra = plistextra->m_pkNext;` — reading `m_pkNext` from **freed `N2`** -> immediate deterministic `0xC0000005` UAF under `--guard-heap 1`!
- **T5 (Sink 2 — `bReset` / `bMore` freed `pInventoryItem` UAF):** Whenever an `ItemChange` in `pPrisonContainer` or `pPlayer` (`iBase == 0`) has `uiStacks >= 2` (e.g., one target stack with `GetCount() == pInventoryItem->iNumber` alongside a second extra list, or a worn stolen stack whose unequip + recursive `RemoveItem` drops `iNumber` to `0`), `RemoveItem` hits line `6813` (`!pitem->iNumber && !iBase`) and executes `delete pitem;`. Line `7426` (`RemoveNonStolenItems`) or `7496` (`RemoveStolenItems`) then reads `pInventoryItem->pExtraObjectList` from freed memory -> `0xC0000005` under `--guard-heap 1`.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `InventoryChanges::RemoveAllItems` Loop 2 (`2272`) correctly re-fetches `pitem = GetObjectInList(pObj, true, 0); if (!pitem) break;` after every `RemoveItem`, whereas `RemoveNonStolenItems` (`7426,7429`), `RemoveStolenItems` (`7496`), and `RemoveAllItems` Loop 1 (`2187`) omit it.
- **Sink Call-Site Siblings:** Notice also that in `RemoveNonStolenItems` (`7409-7411`), subtracting node count `inumber` from item count `iNumber` and calling `RemoveItem(..., apExtra = 0)` erroneously hands stolen items back to the player in addition to causing the UAF!

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- **Exact `IsExtraDefaultforContainer(false)` predicate for Sink 1:** In `RemoveItem` (`6518-6528`), `iAvailable = pitem->iNumber - pitem->GetExtraTotalDefaultCount()`. For `RemoveItem(..., apExtra=0)` to enter the `pExtraObjectList` loop (`6578`) and call `RemoveHead()`, `iAvailable` must be `< ainumber` (i.e., `GetExtraTotalDefaultCount() > inumber`). `GetExtraTotalDefaultCount()` sums counts of stacks where `IsExtraDefaultforContainer(false)` is `true` (stacks carrying container-default extras). Stage-3 should note that if `EXTRA_OWNERSHIP` alone evaluates `IsExtraDefaultforContainer(false) == false`, then `iAvailable == iNumber` and `RemoveItem` subtracts from loose `iNumber` without unlinking `pExtraObjectList` — UNLESS the stolen stacks also carry a default-for-container extra (or `EXTRA_OWNERSHIP` itself is counted by `IsExtraDefaultforContainer(false)`). Wait: even if `iAvailable` handled `RemoveItem` on Iter 1 (`iNumber` dropped from 6 to 3), `GetAmountNonDefaultExtra` deletes count-only stacks, AND Sink 2 (`!pitem->iNumber && !iBase` deleting `pInventoryItem` while `uiStacks >= 2`) does not depend on `IsExtraDefaultforContainer` at all!

---

## EVIDENCE_PACKET: PKT-au1b1-10

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-au1b1-10`
- **Merged Stage-1 Leads:** `["AU-1B-1-L14"]`
- **Playbook Rule & Axes:** `PB-004` (`BUFFER_ARITHMETIC`, `MOD_LIMITS`)
- **Primary Location & Symbol:** `src/TESShared/InventoryChanges.cpp:5299-5300, 7483-7484` (`InventoryChanges::SetQuickKeyItem`, `InventoryChanges::RemoveStolenItems`)
- **Impact Class:** `HEAP_STACK_OVERFLOW` (stack buffer overflow in `char icon[260]` and `char message[0x104]`)
- **`pr_relation`:** `NONE` *(Neither PR `#144` nor PR `#155` touches these functions; distinct from `S-14`/`G-166` (`MagicShaderHitEffect`), `S-43` (`ModelLoader`), `S-51`/`G-174` (`Main::DisplayDebugText`), and `S-52` (`Main.cpp`).)*

### Block 2: Defect Claim & Violated Engine Invariant
Formatting mod-supplied plugin strings (`TESTexture::TextureName` from `.esp` `ICON` subrecords and `GMST` string settings like `sQuickKeyCantEquipBound`) into fixed-size stack buffers must bound output length via `snprintf`/`_snprintf_s` or `BSStringT::SPrintF`. `TESTexture::LoadTextureChunk()` (`TESTexture.cpp:145-157`) loads arbitrary-length `ICON` strings (up to 65,535 bytes) into `BSStringT<char>` without length clamping (and using unchecked `_alloca(apFile->GetChunkSize())`). Both `InventoryChanges::RemoveStolenItems` (`7483-7484`: `sprintf(icon, "%s\\%s", "Icons", TESTexture::GetTextureName(pObj, pPlayer))` into `char icon[260]`) and `InventoryChanges::SetQuickKeyItem` (`5299-5300`: `sprintf(message, "%s", sQuickKeyCantEquipBound.uValue.str)` into `char message[0x104]`) perform unbounded `sprintf` copies, overflowing the stack (`0xC0000409` `/GS` stack-cookie fast-fail or return-address corruption) whenever a mod item's `ICON` path is `>= 254` bytes or a localization/mod `GMST` string `sQuickKeyCantEquipBound` is `>= 260` bytes.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

```cpp
// src/TESShared/InventoryChanges.cpp:5293-5303 (SetQuickKeyItem)
void InventoryChanges::SetQuickKeyItem(TESBoundObject* apObject, ExtraDataList* apextra, SInt32 aikey)
{
    ItemChange* pitem = GetObjectInList(apObject, true, 0);
    GetOriginalContainer();
    if (apextra && apextra->GetLeveledCreature())
    {
        char message[0x104] = { 0 };
        sprintf(message, "%s", sQuickKeyCantEquipBound.uValue.str);
        Interface::ShowNotify(message, 2.0f, 0, 0);
        return;
    }
```

```cpp
// src/TESShared/InventoryChanges.cpp:7475-7486 (RemoveStolenItems)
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
```

```cpp
// src/TESShared/TESTexture.cpp:71-80 & 145-157 (Unclamped ICON load; never returns nullptr)
const char* TESTexture::GetTextureName(TESForm* apObj, TESObjectREFR* apRef)
{
    TESTexture* ptexture = dynamic_cast<TESTexture*>(apObj);
    const char* piconFilename;
    if (!ptexture)
        piconFilename = TESBipedModelForm::GetIcon(apObj, apRef);
    else
        return ptexture->TextureName.c_str();
    return piconFilename ? piconFilename : "";
}

void TESTexture::LoadTextureChunk(TESTexture* apTexture, TESFile* apFile)
{
    if (apFile && apTexture)
    {
        if (apFile->GetChunkSize())
        {
            char* pmessage = (char*)_alloca(apFile->GetChunkSize());
            apFile->GetChunkData(pmessage, 0);
            apTexture->SetTextureName(pmessage);
        }
        else
            apTexture->TextureName.Free();
    }
}
```

```cpp
// src/TESShared/BSString.h:98
    const char* c_str() const { return m_data != 0 ? m_data : ""; }
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Sink 1 | `InventoryChanges::RemoveStolenItems` (`InventoryChanges.cpp:7483-7484`) | `NO` | `sprintf(icon, "%s\\%s", "Icons", ...)` overflows `char icon[260]` when `strlen(GetTextureName(...)) >= 254`. |
| Sink 2 | `InventoryChanges::SetQuickKeyItem` (`InventoryChanges.cpp:5299-5300`) | `NO` | `sprintf(message, "%s", sQuickKeyCantEquipBound.uValue.str)` overflows `char message[0x104]` when `strlen >= 260`. |
| Input Source | `TESTexture::LoadTextureChunk` (`TESTexture.cpp:145-157`) | `NO` | Loads arbitrary-length `ICON` subrecords from `.esp` into `BSStringT<char>` with no `MAX_PATH` clamp (and uses `_alloca(GetChunkSize())` without NUL-termination check). |
| Caller (Sink 1) | `HighProcess.cpp:2931` (`RemoveStolenItems(pPlayer, pcont, pOwner)` with non-null `pOwner`!) | `NO` | Triggered when an owner/guard confiscates stolen items from the player (passing non-null `pFilter = pOwner`). |
| Caller (Sink 2) | `QuickKeysMenu` -> `SetQuickKeyItem` | `NO` | Triggered when player attempts to assign a bound item to a quick key. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0 (Sink 1):** A minimal `.esp` defines a stealable item (`TESObjectMISC`/`TESObjectWEAP`/`TESObjectCLOT`) whose `ICON` subrecord is `>= 254` characters long (e.g., 300 `'a'` bytes + `".dds\0"`), loaded cleanly into `TESTexture::TextureName` by `LoadTextureChunk` (`TESTexture.cpp:150-153`).
- **T1:** Player steals the item from an NPC and is caught / has stolen items confiscated by that owner (`HighProcess.cpp:2931` calls `RemoveStolenItems(pPlayer, pcont, pOwner)` with `pFilter = pOwner != nullptr`).
- **T2:** `InventoryChanges.cpp:7484` executes `sprintf(icon, "%s\\%s", "Icons", TESTexture::GetTextureName(pObj, pPlayer))` writing `311` bytes into `char icon[260]` -> stack buffer overflow (`0xC0000409` `/GS` security cookie crash).
- **T3 (Sink 2):** A minimal `.esp` (or localization plugin) overrides GMST `sQuickKeyCantEquipBound` to a `>= 260`-byte string. Player casts Bound Dagger/Sword and attempts to bind it to a quick key -> `SetQuickKeyItem` (`5300`) overflows `char message[0x104]` on the stack (`0xC0000409`).

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings (Identical `sprintf(icon, ...)` pattern in other units!):**
  - `src/TESShared/TESContainer.cpp:685`: `sprintf(icon, "%s\\%s", "Icons", TESTexture::GetTextureName(plast->pObj, (Actor*)pPlayer));`
  - `src/TESShared/TESScriptFunctions.cpp:9367`: `sprintf(icon, "%s\\%s", "Icons", TESTexture::GetTextureName(pItem, pPlayer));`
  - *(Safe exemplar: `src/TESShared/BipedAnim.cpp:1431` uses `fullIconPath.SPrintF(...)` on `BSStringT<char>` — though note `BipedAnim.cpp:1431` has an extra unused `pPlayer` argument and passes `false` for `apRef`!)*
- **Sink Call-Site Siblings:** `TESTexture::LoadTextureChunk` (`TESTexture.cpp:151`) also uses unchecked `_alloca(apFile->GetChunkSize())` without checking NUL termination (same bug class as `S-14`/`G-166`).

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- **Explicitly Excluded Stage-1 Sub-Claim:** Stage-1 also suspected `TESTexture::GetTextureName` might return `nullptr` into `sprintf`. Stage-2 disproved this: `TESTexture::GetTextureName` (`TESTexture.cpp:71-80`) returns either `ptexture->TextureName.c_str()` (which `BSString.h:98` guards as `m_data != 0 ? m_data : ""`) or `piconFilename ? piconFilename : ""`, so it is never `nullptr`.
- **Mod-supplied input requirement:** Vanilla `Oblivion.esm` icon paths and `sQuickKeyCantEquipBound` (`"Cannot quick key bound item."`) are short; triggering the overflow requires a mod `.esp` with a long `ICON` path (`>= 254` B) or long `GMST` string (`>= 260` B) — matching the same mod-`.esp` threat model as `S-14`/`G-166` (`MagicShaderHitEffect` `char path[260]` overflow) and `S-51`/`G-174`.

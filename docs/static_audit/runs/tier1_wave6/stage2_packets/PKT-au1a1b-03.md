## EVIDENCE_PACKET: PKT-au1a1b-03

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-au1a1b-03`
- **Merged Stage-1 Leads:** `["AU-1A-1b-L03"]`
- **Playbook Rule & Axes:** `PB-004` (`BUFFER_ARITHMETIC`, `SAVELOAD_SYMMETRY`, `RENDER_RESOURCE`)
- **Primary Location & Symbol:** `src/TESShared/TESSaveLoadGame.cpp:6104-6210` (`TESSaveLoadGame::ReadSaveGameData`), `src/Oblivion/Interface/Menus/LoadMenu.cpp:105-146` (`LoadgameMenu::UpdatePictureText`), `src/Oblivion/Interface/Menus/SaveMenu.cpp:800-827` (`SaveMenu::UpdatePictureText`), `src/Oblivion/Misc/Main.cpp:3989-4045` (`TakeSaveGameScreenShot`)
- **Impact Class:** `HEAP_STACK_OVERFLOW` / `NULL_DEREF_CRASH`
- **`pr_relation`:** `OVERLAPS_OPEN_PR(#144)_STILL_PRESENT` *(PR `#144` fixes `ReadSaveGameData` in `TESSaveLoadGame.cpp` — bounds-checked reads, `rows = max(width, height)`, NUL validation, and null check on `NiSourceTexture::Create()` — but does NOT fix the `LoadMenu.cpp:145` / `SaveMenu.cpp:826` `sprintf(TempString[0x12C], ...)` stack overflow or `TakeSaveGameScreenShot` portrait OOB read in `Main.cpp:4005-4039`.)*

### Block 2: Defect Claim & Violated Engine Invariant
Save-header deserialization and menu preview formatting must never overflow pixel buffers, stack string buffers, or dereference null textures. On `origin/main`, `ReadSaveGameData` has four defects: (1) allocates `new NiPixelData(iwidth, iwidth, ...)` instead of `(iwidth, iheight, ...)` and reads `iheight * iwidth * 3` unchecked bytes into it (overflowing whenever `iheight > iwidth` — including legitimate portrait-aspect saves from `TakeSaveGameScreenShot` — or on any corrupt/large header dimensions); (2) copies `UInt8 clength` bytes into `apPlayerName`/`apLocationName` without NUL-termination or `clength == 0` initialization of `apPlayerName`; (3) unconditionally calls `ptexture->IncRefCount()` when `NiSourceTexture::Create()` can return `0`. Furthermore (still present even with PR `#144` applied), `LoadgameMenu::UpdatePictureText:145` and `SaveMenu::UpdatePictureText:826` format up to `255 + 255 + ~50` bytes (`pPlayername`, `pLocationname`, `pLevel`, `pDay`, `pFileDate`) via unbounded `sprintf` into a 300-byte `char TempString[0x12C]` stack buffer.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

```cpp
// src/TESShared/TESSaveLoadGame.cpp:6104-6210 (ReadSaveGameData)
NiTexture* TESSaveLoadGame::ReadSaveGameData(BSFile* apFile, UInt32 aiSize, UInt32* apSaveGameNumber, char* apPlayerName,
    UInt16* apLevel, char* apLocationName, float* apGameDate, _SYSTEMTIME* apFileDate,
    UInt32* apTotalPlayingTime, SInt32* apScreenShotHeight)
{
    UInt8* ptempBuffer = (UInt8*)CreateBuffer(aiSize);
    ReadFile(apFile, ptempBuffer, aiSize);

    UInt8 ucVersion = pSaveLoadGame->m_cCurrentVersion;
    if (ucVersion >= 0x38)
    {
        UInt32 isavegameNumber;
        LoadGameData(&isavegameNumber, 4);
        if (apSaveGameNumber)
            *apSaveGameNumber = isavegameNumber;
    }
    if (pSaveLoadGame->m_cCurrentVersion < 0x38 && apSaveGameNumber)
        *apSaveGameNumber = 0;

    UInt8 clength;
    LoadGameData(&clength, 1);
    if (apPlayerName)
        LoadGameData(apPlayerName, clength);
    else
        AdvanceBuffer(clength);

    UInt16 ilevel = 0;
    if (pSaveLoadGame->m_cCurrentVersion >= 0x34)
    {
        LoadGameData(&ilevel, 2);
    }
    if (apLevel)
        *apLevel = (UInt16)ilevel;

    LoadGameData(&clength, 1);
    if (apLocationName)
    {
        if (clength)
        {
            LoadGameData(apLocationName, clength);
        }
        else
        {
            strcpy(apLocationName, sMenuDisplayUnknownLocationString.uValue.str);
        }
    }
    else if (clength)
    {
        AdvanceBuffer(clength);
    }

    float fgameDate;
    LoadGameData(&fgameDate, 4);
    if (apGameDate)
        *apGameDate = fgameDate;

    UInt32 itotalPlayingTime = 0;
    if (pSaveLoadGame->m_cCurrentVersion >= 0x1D)
    {
        LoadGameData(&itotalPlayingTime, 4);
    }
    if (apTotalPlayingTime)
        *apTotalPlayingTime = itotalPlayingTime;

    _SYSTEMTIME localTime;
    memset(&localTime, 0, sizeof(localTime));
    if (pSaveLoadGame->m_cCurrentVersion >= 0x38)
    {
        LoadGameData(&localTime, sizeof(localTime));
    }
    if (pSaveLoadGame->m_cCurrentVersion < 0x38)
        localTime = apFile->GetLastSaveTime();
    if (apFileDate)
        *apFileDate = localTime;

    UInt32 iscreenshotSize;
    LoadGameData(&iscreenshotSize, 4);
    NiTexture* ptexture = 0;
    if (iscreenshotSize)
    {
        if (apScreenShotHeight)
        {
            SInt32 iwidth;
            LoadGameData(&iwidth, 4);
            SInt32 iheight;
            LoadGameData(&iheight, 4);
            *apScreenShotHeight = iheight;
            if (pSaveLoadGame->m_cCurrentVersion < 0x2E)
                AdvanceBuffer(0x24);
            NiPixelFormat pixelFormat(NiPixelFormat::RGB24);
            NiPixelData* ppixelData = new NiPixelData(iwidth, iwidth, pixelFormat, 1, 1);
            UInt32 uiSize = iheight * iwidth * 3;
            LoadGameData(ppixelData->GetPixels(), uiSize);
            NiTexture::FormatPrefs prefs;
            prefs.m_ePixelLayout = NiTexture::FormatPrefs::TRUE_COLOR_32;
            prefs.m_eMipMapped = NiTexture::FormatPrefs::NO;
            prefs.m_eAlphaFmt = NiTexture::FormatPrefs::NONE;
            ptexture = NiSourceTexture::Create(ppixelData, prefs);
            ptexture->IncRefCount();
        }
        else
        {
            AdvanceBuffer(iscreenshotSize);
        }
    }
    DestroyBuffer(ptempBuffer);
    return ptexture;
}
```

```cpp
// src/Gamebryo2.0/CORELIBS/NiMain/NiSourceTexture.cpp:395-412 (nullability of Create)
NiSourceTexture* NiSourceTexture::Create(NiPixelData* pkPixelData, FormatPrefs& kPrefs)
{
    NiSourceTexture* pkTexture = new NiSourceTexture;
    assert(pkTexture);

    pkTexture->m_kFormatPrefs = kPrefs;
    pkTexture->m_spSrcPixelData = pkPixelData;

    if (ms_bPreload && !pkTexture->CreateRendererData())
    {
        delete pkTexture;
        return 0;
    }
    else
    {
        return pkTexture;
    }
}
```

```cpp
// src/Oblivion/Interface/Menus/LoadMenu.cpp:104-149 (LoadgameMenu::UpdatePictureText; SaveMenu.cpp:800-828 is identical)
void LoadgameMenu::UpdatePictureText(SInt32 iNumb)
{
    char TempString[0x12C];
    char pPlayername[0x12C];
    char pLocationname[0x12C];
    char pLevel[0x12C];
    char pDay[0x12C];
    char pFileDate[0x12C];
    SInt32 iscreenShotHeight;
...
    BSFile* pFile = plist->m_item;
    NiTexture* ptexture = pSaveLoadGame->GetSaveGameData(pFile, 0, pPlayername, pLocationname, pLevel, pDay, pFileDate, 0, &iscreenShotHeight, false);
    sprintf(TempString, "%s\n%s\n%s\n%s\n%s", pPlayername, pLocationname, pLevel, pDay, pFileDate);
    this->pLoadText->Set(Tile::eString, TempString);
```

```cpp
// src/Oblivion/Misc/Main.cpp:3989-4041 (TakeSaveGameScreenShot — portrait aspect writes iheight > iwidth and overreads kRect.pBits)
NiPixelData* TakeSaveGameScreenShot(UInt32* apHeight, UInt32* apWidth)
{
...
    NiPointer<BSRenderedTexture> spTarget = BSRenderedTexture::Create(*apWidth, *apHeight, kPrefs, 1, 0);
...
    float fRatio = (float)Renderer::GetScreenHeight() / Renderer::GetScreenWidth();
    SInt32 uiWidth = (SInt32)((SInt32)*apWidth * fRatio);
...
    if (pDevice->CreateOffscreenPlainSurface(*apWidth, *apHeight, kDesc.Format, D3DPOOL_SYSTEMMEM, &pSurface, 0))
...
    pSurface->LockRect(&kRect, 0, D3DLOCK_NOSYSLOCK);
    *apWidth = uiWidth;
    NiPixelData* pData = new NiPixelData(*apHeight, *apWidth, NiPixelFormat::RGB24, 1, 1);
    UInt8* pDst = pData->GetPixels();
    UInt8* pBits = (UInt8*)kRect.pBits;
    for (SInt32 i = 0; i < (SInt32)(*apHeight * *apWidth * 4); i += 4)
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Caller (UI) | `LoadgameMenu::UpdatePictureText` (`LoadMenu.cpp:144-146`) | `NO` | Passes uninitialized `char[0x12C]` buffers to `GetSaveGameData`, then unbounded `sprintf` into `TempString[0x12C]` (300 B). Still unfixed in PR `#144`. |
| Caller (UI) | `SaveMenu::UpdatePictureText` (`SaveMenu.cpp:825-827`) | `NO` | Identical uninitialized buffers and `TempString[0x12C]` `sprintf` overflow. Still unfixed in PR `#144`. |
| Caller (Load) | `TESSaveLoadGame::LoadGame` (`TESSaveLoadGame.cpp:1375`) | `NO` | Passes `m_SavedPlayerData.pPlayerName` (`char[260]`) with `apScreenShotHeight == 0`. |
| Producer | `TakeSaveGameScreenShot` (`Main.cpp:3989-4041`) | `NO` | On portrait resolutions (`ScreenHeight > ScreenWidth`), produces `uiShotHeight > 256` (`iheight > iwidth`) and reads past 256x256 `kRect.pBits`. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- `T0` (Screenshot overflow): Run `Oblivion64.exe` in a portrait window (e.g. `720x1280`, `fRatio = 1.77`) and save, OR place a `.ess` with `iwidth = 256, iheight = 300` in `Saves\`.
- `T1`: Open Load/Save menu (`LoadgameMenu::UpdatePictureText:144` -> `GetSaveGameData` -> `ReadSaveGameData`).
- `T2`: `ReadSaveGameData:6193` allocates `new NiPixelData(256, 256, RGB24)` (`196,608` bytes), then `6194-6195` copies `256 * 300 * 3 = 230,400` bytes into `ppixelData->GetPixels()` -> `33,792`-byte heap buffer overflow (`0xC0000005` under `--guard-heap 1`).
- `T3` (`TempString[0x12C]` overflow — present even with PR `#144`): A save with a 150-char player name and 150-char location name (each valid `< 255` bytes) returns valid strings from `GetSaveGameData`; `LoadMenu.cpp:145` / `SaveMenu.cpp:826` executes `sprintf(TempString, "%s\n%s\n%s\n%s\n%s", ...)` writing `> 340` bytes into `char TempString[300]`, smashing the stack (`/GS` `0xC0000409` or AV).

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `LoadMenu.cpp:145` and `SaveMenu.cpp:826` are identical twins (`char TempString[0x12C]`).
- **Sink Call-Site Siblings:** `TakeSaveGameScreenShot` (`Main.cpp:4005-4039`) overreads `kRect.pBits` on portrait resolutions and writes `uiShotHeight > uiShotWidth` into the `.ess` header. Note also `TESSaveLoadGame::GetSaveGameData:3037` passes `apFile` (not `pNewFile`) to `ReadSaveGameData` (identical on PC, though PR `#144` fixes it to `pNewFile`).

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- On standard landscape displays (`16:9` / `4:3`), `TakeSaveGameScreenShot` outputs `iheight < iwidth` (`144 < 256`), which is why vanilla Gamebryo's square `NiPixelData(iwidth, iwidth)` went unnoticed — portrait displays or modified `.ess` headers trigger the heap overflow immediately.
- PR `#144` completely resolves the `ReadSaveGameData` defects, so Stage-3 should verify whether to track `LoadMenu`/`SaveMenu` `TempString[0x12C]` + `ReadSaveGameData` as one `OVERLAPS_OPEN_PR(#144)_STILL_PRESENT` finding (which stays valid even after `#144` merges).

---

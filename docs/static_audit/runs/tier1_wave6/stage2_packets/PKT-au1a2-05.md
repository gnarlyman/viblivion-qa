## EVIDENCE_PACKET: PKT-au1a2-05

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-au1a2-05`
- **Merged Stage-1 Leads:** `["AU-1A-2-L07", "AU-1A-2-L08"]`
- **Playbook Rule & Axes:** `PB-004` (`BUFFER_ARITHMETIC`)
- **Primary Location & Symbol:** `src/TESShared/TESFile.cpp:362-363, 519-521, 700-725, 1110-1129` (`MastersChanged`, `IsFileVersionTooHigh`, `OpenTES`, `CloseTES`) & `src/TESShared/TESDataHandler.cpp:712, 922-925, 1009-1010, 3716-3746, 4216-4261` (`ConstructObjectList`, `BuildFileList`, `CheckModels`, `CheckIcons`)
- **Impact Class:** `HEAP_STACK_OVERFLOW`
- **`pr_relation`:** `OVERLAPS_OPEN_PR(#71, #147, #148)_STILL_PRESENT` *(PRs `#71`, `#147`, `#148` edit `TESFile::MastersChanged`, `TESFile::OpenTES`, `TESDataHandler::BuildFileList`, and `TESDataHandler::ConstructObjectList`, leaving every `char[0x104]` / `MAX_PATH` unbounded `sprintf`/`lstrcpyA`/`lstrcatA` intact. Distinct from `S-52`, which covers `Main.cpp`.)*

### Block 2: Defect Claim & Violated Engine Invariant
Multiple `TESFile` and `TESDataHandler` routines format or concatenate untrusted plugin-file strings (`MAST` names, model paths, texture/icon paths, editor IDs) and valid NTFS filenames (up to 255 chars) with fixed prefixes/suffixes into fixed `char[0x104]` (`260`-byte `MAX_PATH`) stack buffers using unbounded `sprintf`, `lstrcpyA`, and `lstrcatA`, causing deterministic `/GS` stack buffer overflows (`0xC0000409`):
1. `TESFile::MastersChanged` (`:521`): `sprintf(message, "%s", pMNList->GetItem())` overflows `message[260]` on any `.esp` `MAST` subrecord `>= 260` bytes (unconstrained by filesystem limits).
2. `TESFile::IsFileVersionTooHigh` (`:363`): 49-byte message + `m_Filename` overflows `ptempstr[260]` for valid NTFS filenames `>= 211` chars.
3. `TESDataHandler::ConstructObjectList` (`:712`): `"Loading Files %d%% (%s)"` (20–22 bytes) + `file->GetFilename()` overflows unused `message[260]` for valid NTFS filenames `>= 239` chars.
4. `TESFile::OpenTES` (`:1110-1129`), `TESFile::CloseTES` (`:700-725`), `TESDataHandler::BuildFileList` (`:1009-1010`): `Data\` (5 bytes) + 255-char NTFS filename = 261 bytes (overflows `char[260]` by 1 byte, or up to 5 bytes when appending `".tes"`). Also `OpenTES(mode, lock)` (`:1274`) passes `m_Path, m_Filename` to `OpenTES`, executing overlapping self-copies in `lstrcpyA`.
5. `TESDataHandler::CheckModels` (`:3716-3746`) & `CheckIcons` (`:4216, 4242, 4261`) (reachable via console `TestAllCells` / `tac 1`): `_splitpath` fills `afile[0x200]` then `sprintf(fname, "x%s", afile)` copies up to 513 bytes into `fname[260]`; `sprintf(ucMessage, ...)` concatenates model + label + editorID into 260 bytes; `CheckIcons` formats default path + arbitrary `.esp` icon/texture string into `message[260]`.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

`src/TESShared/TESFile.cpp:354-366` (`IsFileVersionTooHigh`):
```cpp
bool TESFile::IsFileVersionTooHigh()
{
    bool result = false;
    if (fileHeaderInfo.fVersion > 1.0f)
    {
        result = true;
        bool saved = MessageHandler::QDisableWarningMessageBox();
        MessageHandler::SetDisableWarningMessageBox(false);
        char ptempstr[0x104];
        sprintf(ptempstr, "File %s is a higher version than this EXE can load.", m_Filename);
        Warning(ptempstr);
        MessageHandler::SetDisableWarningMessageBox(saved);
    }
    return result;
}
```

`src/TESShared/TESFile.cpp:512-523` (`MastersChanged`):
```cpp
bool TESFile::MastersChanged()
{
    BSSimpleList<char*>* pMNList = &listMasters;
    BSSimpleList<_ULARGE_INTEGER*>* pMDList = &listMastersData;
    bool filechanged = false;
    while (pMNList && pMNList->GetItem() && pMDList && pMDList->GetItem())
    {
        char message[MAX_PATH];
        WIN32_FIND_DATAA fdata;
        sprintf(message, "%s", pMNList->GetItem());
        _ULARGE_INTEGER* plargeint = pMDList->GetItem();
```

`src/TESShared/TESFile.cpp:1106-1135` (`OpenTES`):
```cpp
bool TESFile::OpenTES(const char* ppath, const char* pfilename, NiFile::OpenMode accessmode, bool lock)
{
    if (!ppath || !pfilename)
        return false;
    if (lock)
        accessmode = (NiFile::OpenMode)1;
    char szFilename[0x104];
    lstrcpyA(szFilename, ppath);
    lstrcpyA(this->m_Path, ppath);
    lstrcatA(szFilename, pfilename);
    lstrcpyA(this->m_Filename, pfilename);
```

`src/TESShared/TESDataHandler.cpp:621, 708-714` (`ConstructObjectList`):
```cpp
    char message[0x104];
...
        SInt32 ipercent = (SInt32)((float)++iFormsLoaded / (float)iTotalForms * 100.0f);
        if (ipercent != lastPercent)
        {
            lastPercent = ipercent;
            sprintf(message, "Loading Files %d%% (%s)", ipercent, file->GetFilename());
            Interface::LoadingPercent(Interface::eLoadingTESDataHandler, (float)ipercent);
        }
```

`src/TESShared/TESDataHandler.cpp:1005-1012` (`BuildFileList`):
```cpp
    while (pCheck && pCheck->GetItem())
    {
        TESFile* pfile = pCheck->m_item;
        lstrcpyA(acSearch, pfile->m_Path);
        lstrcatA(acSearch, pfile->GetFilename());
        HANDLE hFind = FindFirstFileA(acSearch, &kFind);
```

`src/TESShared/TESDataHandler.cpp:3712-3746` (`CheckModels`):
```cpp
                if (pmodel->cModel.Length())
                {
                    char fname[0x104];
                    if (iType == 0xC)
                        sprintf(fname, "Trees\\%s", pmodel->GetModel());
                    else
                        sprintf(fname, "Meshes\\%s", pmodel->GetModel());
                    if (!FileFinder::Locate(fname, 0, 0, (UInt32)-1))
                    {
                        if (bFileGoneMessage.uValue.b)
                        {
                            char adrive[3];
                            char adir[0x104];
                            char afile[0x200];
                            char aext[0x100];
                            _splitpath(pmodel->GetModel(), adrive, adir, afile, aext);
                            sprintf(fname, "x%s", afile);
                            strcpy(afile, fname);
                            sprintf(fname, "Meshes\\%s", adir);
                            strcpy(adir, fname);
                            _makepath(fname, adrive, adir, afile, aext);
...
                    char ucMessage[0x104];
                    sprintf(ucMessage, "Loading \"%s\" for %s \"%s\".", pmodel->GetModel(), objectLabel[iType],
                        pboundObj->GetFormEditorID());
```

`src/TESShared/TESDataHandler.cpp:4215-4217` (`CheckIcons`):
```cpp
            char message[0x104];
            sprintf(message, "%s%s", picon->GetDefaultPath(), picon->GetTextureName());
```

`src/TESShared/TES.cpp:4325-4331` (reachable console entry `TestAllCells`):
```cpp
            Warning("\r\n\r\n**************** Base Object Models ****************");
            pDataHandler->CheckModels(false);
            Warning("\r\n\r\n**************** Base Object Icons/Textures ****************");
            pDataHandler->CheckIcons();
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Startup compile | `CompileFiles -> MastersChanged` (`TESDataHandler.cpp:1128`) | `NO` | Called on every non-master checked `.esp`; overflows on `MAST >= 260` bytes |
| Startup compile | `CompileFiles -> IsFileVersionTooHigh` (`TESDataHandler.cpp:1096`) | `NO` | Overflows on valid NTFS filename `>= 211` chars with `fVersion > 1.0f` |
| Startup compile | `CompileFiles -> ConstructObjectList` (`TESDataHandler.cpp:712`) | `NO` | Overflows unused `message[260]` on valid NTFS filename `>= 239` chars |
| Startup scan | `BuildFileList -> OpenTES` (`TESDataHandler.cpp:964,1010`) | `NO` | Overflows `char[260]` on `Data\` + 255-char NTFS filename |
| Console `tac 1` | `TES::TestAllCells -> CheckModels / CheckIcons` (`TES.cpp:4328-4330`) | `NO` | Overflows `char[260]` on `.esp` model/icon/texture paths `>= 253` chars |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0 (Filename trigger — 100% valid `.esp`):** Copy any valid minimal `.esp` to `Data\<245 'a' chars>.esp` (249-char filename, well within NTFS's 255-char filename limit) and enable it in `Plugins.txt`.
- **T1:** Launch `Oblivion64.exe`. `Main.cpp:3259` -> `CompileFiles` -> `ConstructObjectList` (`TESDataHandler.cpp:712`).
- **T2:** `sprintf(message, "Loading Files %d%% (%s)", ipercent, file->GetFilename())` writes `20 + 249 + 1 = 270` bytes into `char message[260]`, corrupting the stack cookie -> deterministic `0xC0000409` (`STATUS_STACK_BUFFER_OVERRUN`) crash at startup.
- **T3 (`MAST` trigger):** Or load an `.esp` with a 300-byte `MAST` + `DATA` subrecord (with a matching dummy master or prior check): `TESFile::MastersChanged()` (`TESFile.cpp:521`) executes `sprintf(message, "%s", ...)` writing 301 bytes into `char message[260]` -> `0xC0000409`.
- **T4 (`TestAllCells` trigger):** Or load an `.esp` adding a `MISC` form with a 265-char `MODL` or `ICON` string, enter game, run console `tac 1` -> `CheckModels`/`CheckIcons` overflows `char[260]` -> `0xC0000409`.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `S-52` covers `MAX_PATH` overflows in `Main.cpp` (`Main::Swap`, `WinMain`, `Main::LoadPluginsFromFile`). `TESFile::CloseTES` (`TESFile.cpp:700-725`) has the identical `lstrcpyA`/`lstrcatA` `".tes"` pattern (only hit when `m_pLockedFile != nullptr`).
- **PR Overlap Check:** PR `#147` and `#148` modify lines immediately surrounding `TESFile::MastersChanged` (`:521`), `TESFile::OpenTES` (`:1115`), and `TESDataHandler::BuildFileList` (`:925, 1010`), and PR `#71` modifies `ConstructObjectList` (`:651`) and `OpenTES` (`:1112`), without fixing any of the `char[0x104]` overflows.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- Note for the `MAST` trigger in `MastersChanged()`: `CompileFiles` (`:1102`) checks `if (!psearch)` before reaching `MastersChanged` (`:1128`), so to hit `MastersChanged` on a `>= 260`-byte `MAST` without aborting early, the `MAST` file must exist (not possible on Windows `MAX_PATH` unless long paths enabled). However, the **239-char NTFS plugin filename** in `ConstructObjectList:712`, **211-char filename** in `IsFileVersionTooHigh:363`, **255-char filename** in `OpenTES:1113`/`BuildFileList:1010`, and **260-char `.esp` model/icon path** in `CheckModels:3718`/`CheckIcons:4216` all trigger cleanly on stock Windows without long-path registry settings!

---

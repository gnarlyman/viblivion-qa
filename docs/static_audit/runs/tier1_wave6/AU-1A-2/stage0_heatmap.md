# Stage-0 Heatmap: `AU-1A-2`

- **Title:** TESDataHandler & TESFile plugin loading / mod limits
- **Invariant Axes:** MOD_LIMITS, BUFFER_ARITHMETIC, SAVELOAD_SYMMETRY, RAW_PTR_LIFETIME
- **Source Files (4):** `src/TESShared/TESDataHandler.cpp`, `src/TESShared/TESDataHandler.h`, `src/TESShared/TESFile.cpp`, `src/TESShared/TESFile.h`
- **Raw-Pointer Anchors (`[P0-RAW-PTR-ANCHOR]`):** 0 of 1 raw fields
- **Heuristic Findings:** 15

## Overlapping Open PRs
- `new-coke/viblivion#71`: Expanded plugin limit
- `new-coke/viblivion#147`: [Fix] Port: mod folder overlay and listings on Windows
- `new-coke/viblivion#148`: [Feature] Loadorder.ini and Archives.ini at startup

## Active-Line Heuristic Hits
- **`UNCHECKED_READBUF_SIZE`** `src/TESShared/TESDataHandler.cpp:712` — Stream/string write into buffer (message); verify length clamp. | `sprintf(message, "Loading Files %d%% (%s)", ipercent, file->GetFilename());`
- **`UNCHECKED_READBUF_SIZE`** `src/TESShared/TESDataHandler.cpp:3716` — Stream/string write into buffer (fname); verify length clamp. | `sprintf(fname, "Trees\\%s", pmodel->GetModel());`
- **`UNCHECKED_READBUF_SIZE`** `src/TESShared/TESDataHandler.cpp:3718` — Stream/string write into buffer (fname); verify length clamp. | `sprintf(fname, "Meshes\\%s", pmodel->GetModel());`
- **`FIXED_ARRAY_255_256`** `src/TESShared/TESDataHandler.cpp:3726` — Fixed 255/256-slot array; check mod/slot index bounds. | `char aext[0x100];`
- **`UNCHECKED_READBUF_SIZE`** `src/TESShared/TESDataHandler.cpp:3728` — Stream/string write into buffer (fname); verify length clamp. | `sprintf(fname, "x%s", afile);`
- **`UNCHECKED_READBUF_SIZE`** `src/TESShared/TESDataHandler.cpp:3729` — Stream/string write into buffer (fname); verify length clamp. | `strcpy(afile, fname);`
- **`UNCHECKED_READBUF_SIZE`** `src/TESShared/TESDataHandler.cpp:3730` — Stream/string write into buffer (fname); verify length clamp. | `sprintf(fname, "Meshes\\%s", adir);`
- **`UNCHECKED_READBUF_SIZE`** `src/TESShared/TESDataHandler.cpp:3731` — Stream/string write into buffer (fname); verify length clamp. | `strcpy(adir, fname);`
- **`UNCHECKED_READBUF_SIZE`** `src/TESShared/TESDataHandler.cpp:3746` — Stream/string write into buffer (ucMessage); verify length clamp. | `sprintf(ucMessage, "Loading \"%s\" for %s \"%s\".", pmodel->GetModel(), objectLabel[iType],`
- **`UNCHECKED_READBUF_SIZE`** `src/TESShared/TESDataHandler.cpp:4216` — Stream/string write into buffer (message); verify length clamp. | `sprintf(message, "%s%s", picon->GetDefaultPath(), picon->GetTextureName());`
- **`UNCHECKED_READBUF_SIZE`** `src/TESShared/TESDataHandler.cpp:4242` — Stream/string write into buffer (message); verify length clamp. | `sprintf(message, "%s%s", ptexture->GetDefaultPath(), ptexture->GetTextureName());`
- **`UNCHECKED_READBUF_SIZE`** `src/TESShared/TESDataHandler.cpp:4244` — Stream/string write into buffer (message); verify length clamp. | `sprintf(message, "%s\\Landscape\\%s", ptexture->GetDefaultPath(), ptexture->GetTextureName());`
- **`UNCHECKED_READBUF_SIZE`** `src/TESShared/TESDataHandler.cpp:4261` — Stream/string write into buffer (message); verify length clamp. | `sprintf(message, "%s%s", pbiped->GetIconDefaultPath(), piconFilename);`
- **`UNCHECKED_READBUF_SIZE`** `src/TESShared/TESFile.cpp:363` — Stream/string write into buffer (ptempstr); verify length clamp. | `sprintf(ptempstr, "File %s is a higher version than this EXE can load.", m_Filename);`
- **`UNCHECKED_READBUF_SIZE`** `src/TESShared/TESFile.cpp:521` — Stream/string write into buffer (message); verify length clamp. | `sprintf(message, "%s", pMNList->GetItem());`


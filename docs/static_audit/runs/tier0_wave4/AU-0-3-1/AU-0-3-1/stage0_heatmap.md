# Stage-0 Heatmap: `AU-0-3-1`

- **Title:** Memory heap/pool allocators & Main/static teardown order (part 1/3)
- **Invariant Axes:** TEARDOWN_ORDER, RAW_PTR_LIFETIME, RENDER_RESOURCE
- **Source Files (5):** `src/Gamebryo2.0/CORELIBS/NiDX9Renderer/NiD3DPass.cpp`, `src/Gamebryo2.0/CORELIBS/NiDX9Renderer/NiD3DPass.h`, `src/Gamebryo2.0/CORELIBS/NiDX9Renderer/NiD3DShader.cpp`, `src/Gamebryo2.0/CORELIBS/NiDX9Renderer/NiD3DShader.h`, `src/Gamebryo2.0/CORELIBS/NiMain/NiSmartPointer.h`
- **Raw-Pointer Anchors (`[P0-RAW-PTR-ANCHOR]`):** 0 of 0 raw fields
- **Heuristic Findings:** 2

## Overlapping Open PRs
- `gnarlyman/viblivion#16`: Test: combine PR #113 (threaded rendering & bFSR), PR #115 (fixed-60Hz physics), and PR #139 (clock precision)

## Active-Line Heuristic Hits
- **`STATIC_NIPTR_ARRAY`** `src/Gamebryo2.0/CORELIBS/NiDX9Renderer/NiD3DPass.cpp:96` — Static smart pointer; check CRT atexit vs pool shutdown order. | `static NiPointer<NiD3DTextureStage> null;`
- **`UNCHECKED_READBUF_SIZE`** `src/Gamebryo2.0/CORELIBS/NiDX9Renderer/NiD3DPass.h:272` — Stream/string write into buffer (m_szName); verify length clamp. | `strcpy(m_szName, "");`


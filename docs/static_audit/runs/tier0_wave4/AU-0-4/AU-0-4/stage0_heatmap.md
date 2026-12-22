# Stage-0 Heatmap: `AU-0-4`

- **Title:** FpsUnlock, frame pacing & render-thread scene/light locks
- **Invariant Axes:** CONCURRENCY_LOCKFREE, RENDER_RESOURCE, X64_PORT_ABI
- **Source Files (7):** `src/BSShader/BSBatchRenderer.cpp`, `src/BSShader/BSBatchRenderer.h`, `src/BSShader/ShadowSceneNode.cpp`, `src/BSShader/ShadowSceneNode.h`, `src/FpsUnlock.cpp`, `src/FpsUnlock.h`, `src/FpsUnlockRepack.h`
- **Raw-Pointer Anchors (`[P0-RAW-PTR-ANCHOR]`):** 0 of 0 raw fields
- **Heuristic Findings:** 16

## Overlapping Open PRs
- `gnarlyman/viblivion#10`: BSShader/Vulkan: fix actor self-shadow striping, frustum swim, and close-tier PCF
- `gnarlyman/viblivion#16`: Test: combine PR #113 (threaded rendering & bFSR), PR #115 (fixed-60Hz physics), and PR #139 (clock precision)
- `new-coke/viblivion#115`: Physics: decouple fixed-60Hz simulation, sub-tick look, and render interpolation

## Active-Line Heuristic Hits
- **`UINT16_CHUNK_LEN`** `src/BSShader/ShadowSceneNode.cpp:101` — Narrowing cast to UInt16 on length/size/count; check >64KB overflow. | `apStrings->Add(NiGetViewerString("light count", (unsigned short)lLightList.GetSize()));`
- **`UINT16_CHUNK_LEN`** `src/BSShader/ShadowSceneNode.cpp:104` — Narrowing cast to UInt16 on length/size/count; check >64KB overflow. | `for (SInt32 i = 0; i < (UInt16)uiCount; i++)`
- **`FIXED_ARRAY_255_256`** `src/FpsUnlock.cpp:260` — Fixed 255/256-slot array; check mod/slot index bounds. | `char acOpts[256];`
- **`UNCHECKED_READBUF_SIZE`** `src/FpsUnlock.cpp:519` — Stream/string write into buffer (acAudio); verify length clamp. | `sprintf(acAudio, "audio created %d loadfail %d played %d playfail %d voices %d music %d musicfail %d backenderr %u",`
- **`UNCHECKED_READBUF_SIZE`** `src/FpsUnlock.cpp:529` — Stream/string write into buffer (acMsg); verify length clamp. | `sprintf(acMsg, "pump avg %.1f us max %.1f us calls %u", fAvg, fMax, uiCalls);`
- **`UNCHECKED_READBUF_SIZE`** `src/FpsUnlock.cpp:887` — Stream/string write into buffer (s_aacLine); verify length clamp. | `strcpy(s_aacLine[0], "stats: measuring");`
- **`UNCHECKED_READBUF_SIZE`** `src/FpsUnlock.cpp:902` — Stream/string write into buffer (s_aacLine); verify length clamp. | `sprintf(s_aacLine[0], "%.0f fps  %.1f ms  worst %.1f ms  p95 %.1f  p99 %.1f  missed %u", fAvg > 0 ? 1000.0 / fAvg : 0.0,`
- **`UNCHECKED_READBUF_SIZE`** `src/FpsUnlock.cpp:905` — Stream/string write into buffer (s_aacLine); verify length clamp. | `sprintf(s_aacLine[0] + strlen(s_aacLine[0]), "  resolution %d%%", SceneScale());`
- **`UNCHECKED_READBUF_SIZE`** `src/FpsUnlock.cpp:911` — Stream/string write into buffer (s_aacLine); verify length clamp. | `sprintf(s_aacLine[1],`
- **`UNCHECKED_READBUF_SIZE`** `src/FpsUnlock.cpp:926` — Stream/string write into buffer (s_aacLine); verify length clamp. | `int n = sprintf(s_aacLine[2], "gpu wait %.1f ms  present %.1f ms  %u draws  %u pipelines  vram %llu MB",`
- **`UNCHECKED_READBUF_SIZE`** `src/FpsUnlock.cpp:929` — Stream/string write into buffer (s_aacLine); verify length clamp. | `n += sprintf(s_aacLine[2] + n, "  %u passes  %u transitions", (UInt32)(k.uiPasses / fN),`
- **`UNCHECKED_READBUF_SIZE`** `src/FpsUnlock.cpp:932` — Stream/string write into buffer (s_aacLine); verify length clamp. | `sprintf(s_aacLine[2] + n, "  gpu busy %.1f ms", k.fGpuMs / k.uiGpuFrames);`
- **`UNCHECKED_READBUF_SIZE`** `src/FpsUnlock.cpp:935` — Stream/string write into buffer (s_aacLine); verify length clamp. | `sprintf(s_aacLine[4],`
- **`UNCHECKED_READBUF_SIZE`** `src/FpsUnlock.cpp:1182` — Stream/string write into buffer (acName); verify length clamp. | `strcpy(acName, s_acStep);`
- **`LIST_WALK_REENTRANT_DISPATCH`** `src/FpsUnlock.cpp:1289` — Container walk invokes potentially re-entrant mutation/callback. | `for (BSSimpleList<TESObjectREFR*>* pNode = pCell ? pCell->GetRefList() : 0; pNode; pNode = pNode->m_pkNext)`
- **`UNCHECKED_READBUF_SIZE`** `src/FpsUnlock.cpp:1717` — Stream/string write into buffer (acMsg); verify length clamp. | `sprintf(acMsg, "pad test: pads %d buttons %d hats %d A %d LB %d X %d Y %d Z %d Rx %d hat 0x%X", iPads,`


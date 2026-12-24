# G-198: crash reading the marker of an actor's furniture

**Status:** OPEN, candidate. Seen once, not reproduced.

| | |
|---|---|
| Build | 359 (`main-4b5297a`) |
| Found by | AI play, session `life_01_008`, walking in the garden of Tun-Zeeus's shop in Leyawiin (cell `0000613D`) |
| Windows says | `0xC0000005`, offset `0x390b42`, 2026-12-24 04:12:12 |
| Function | `MiddleHighProcess::GetFurnitureMarkerID`, `MiddleHighProcess.cpp:1452` |

The instruction at `+0x42` is `mov rax, [rax + rcx*8 + 8]`. It reads `pmarkdata->aMarks.GetAt(cCurrentFurnitureIndex)`.
So the furniture and its marker data were there, and the list of marks was empty, or the index lay past its end. The
function checks for `0x7F` ("none") and nothing else.

Called from `Actor.cpp:9257` (an actor leaves its furniture), and by the condition and script function of the same name.

## What is missing

- The harness kept no dump (the session's `crash/` folder is empty), so the actor and the furniture are not known.
- Whether Retail reads the list the same way.

The career went on from the last save by itself, 35 decisions into the session.

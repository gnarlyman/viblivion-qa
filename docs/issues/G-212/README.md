# {ID}: Crash while drawing a Storm Atronach (null lighting property in Lighting30Shader)

**Classification:** Game Issue, Rendering / Shader. Seen once. Retail not compared.
**Build:** #404 (qa-live-rc6, `187b6cd9`). No earlier AI-play session crashed at this address.

## What happens
Access violation, reading address `0x38`, in the middle of a fight with a Storm Atronach outside Kvatch (exterior cell `0005CF72`), one frame after a power attack was struck. The game had run for about 10 minutes.

## Where
`Oblivion64.exe+0x6cfb6c`, `Lighting30Shader::SetupTransformations`, `Lighting30Shader.cpp:1315`:

```cpp
BSShaderProperty* pLighting = iLighting ? pProperty : 0;
SInt32 iPassType = g_iShaderMode;
bool bSkinned = (pLighting->ulFlags & 2) > 0;   // pLighting is null
```

`pLighting` is null when the geometry has no shade property, or one whose type is not `0xA`. The code then reads its flags without a check.

The stack scan (may hold stale values) goes through `NiDX9Renderer.cpp:5610`, `BSShaderLightingProperty.cpp:577`, `BSShaderAccumulator.cpp:536` and `:2180`, `ShadowSceneNode.cpp:660`, `Main.cpp:3668`. A geometry named `Rock Spine C:0` is on it, which looks like a part of the atronach.

## Not known
- Which of the two cases it is (property missing, or of another type), and what changed it. The atronach was being hit by an enchanted weapon at the time, so an effect shader on it is one thing to look at. This is a guess.
- Whether a null check is enough, or hides a pass that is queued for a geometry whose property has changed.
- Whether vanilla can crash the same way.

## Reproduction
None yet. To try, in the game only: `player.placeatme 0001FF23 1`, then fight it with a weapon that has a magic effect.

## Evidence
- Dump: `F:\ViblivionQA\dumps\kept\batch1_knight_106\Oblivion64.exe.31948.dmp` (full, 1.4 GB)
- Session: `batch1_knight_106`, turns 3058-3071; last frame `frames\t0825.png`, with the atronach filling the view
- Ticket: `crash:b404:oblivion64.exe+0x6cfb6c` in `queue:engineering`

# G-163 · Scene geometry outlives world teardown at quit and leaks its shader

**Game Issue (`viblivion`) / Teardown / Leak** · Open · found 2026-12-20 during the [G-154](../G-154/README.md) root-cause work

## Evidence

At quit, `BSShaderManager::Free(true)` logs "Shader %i is leaking" for a shader slot that still has extra references,
and skips destroying it. Scanning the G-154 quit dumps for references to the leaked shader object found who holds it:

- `d37f` and `1c99` (build 323): `Lighting30Shader` is held by 20 live ghost-creature shapes (`BodyBox*`, `Bip01 ectoplasm`).
- `5108` (build 323): `SpeedTreeBranchShader` is held by 80 live tree-branch shapes.

So after long exterior play, some creature and SpeedTree geometry survives `delete tes`. That leak is what makes G-154 rare.
Once a shader leaks, the quit crash is close to certain.

## Not yet known

- Which owner fails to release the geometry: a ghost actor's 3D, an effect shader, or a tree cache.
- Whether vanilla leaks the same way. Vanilla's shutdown order is the same, and its x86 heap would hide the bad release.
- A natural repro: two `CreatureGhost` and two `SummonGhost` spawned with `placeatme`, then `killall` (V#13598-13601), showed no
  leak. The probe was inconclusive because no ghost was in view.

## Next

- Log "Shader %i is leaking" in the harness, and correlate it with AI sessions (ghost fights, forests).
- Find the owner of the leaked ghost and tree shapes in the dump (parent node chain).

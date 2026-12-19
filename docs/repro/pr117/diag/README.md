# PR #117 diagnostic: proving the faulty fog read (test-only, never pushed)

Verdict: **mechanism PASSED (read proven, #117 removes it). Visible symptom still UNVERIFIED (could not force it).**

## Diag code
Patches (LF-normalised copies of the commits, test only):
- `p117_diag_on_main.patch`: on `main` `04cedf5` (local branch `scratch/p117diag-main-v4`, commit `14b7849` v3 / `561ae9b` v4 in worktree `E:\ViblivionQA\worktrees\wt_p117diag`).
- `p117_diag_on_main_plus117.patch`: same diag on `main` + #117 diff (`07bc62e`; commit `a4b395c`, v3).
What it does (all `#ifdef VIBLIVION`):
1. `NiAVObject::PushLocalProperties`: logs every plain `NiFogProperty` found in a node's property list (`Pplain-in-list`): pointer, RTTI name, `sizeof(NiFogProperty)` vs `sizeof(BSFogProperty)`, owner NIF, fog colour, and the two floats a `BSFogProperty` read would fetch (`Start`, `End`).
2. `NiPropertyState::GetFog()` / `GetAt(FOG)` (the accessor all fog-reading shaders use): when the returned property is a plain `NiFogProperty`, logs once per property (`Sread-via-propertystate`) and, in v4/v3, the caller (`P117Callers_*.log`, RVA resolved offline with dbghelp).
3. Optional `P117_POISON=1` env var: `NiFogProperty::CreateObject/CreateClone` allocate `sizeof(BSFogProperty)` and set the tail `Start=0, End=1`, so the out-of-bounds read returns a known "fully fogged" value instead of heap junk.
Logs go to `P117Diag_<pid>.log` here.

## Builds (all scratch, not pushed)
| Build | Contents |
|---|---|
| 194 | v1 main + diag (no read-site logging; superseded) |
| 197 / 198 | v2 main + diag / main + #117 + diag |
| 201 / 203 | v3 main + diag / main + #117 + diag |
| 206 | v4 main + diag (adds fog colour, RVA of callers) |

## Runs (`s_repro_idle_long`, shim 60, `pr117_kvatch_fog3.txt` = docs/repro/pr117/pr117_kvatch_fog.txt)
| Run | Build | Poison | Plain props in list | Plain props READ as BSFogProperty | Log |
|---|---|---|---|---|---|
| V#10223 | 201 main+diag | off | 38 | **29** | `v3/main_nopoison_V10223_P117Diag.log` |
| V#10222 | 201 main+diag | on | 38 | **29** (read value exactly `0,1`) | `v3/main_poison_V10222_P117Diag.log` |
| V#10224 | 203 main+#117+diag | on | 38 | **0** | `v3/117_poison_V10224_P117Diag.log` |
| V#10252 | 206 main+diag v4 | on | 38 | 29, 7 distinct callers | `v4/` |
Earlier v1/v2 runs (V#10213, V#10214, V#10217, V#10218, V#10219) gave the same counts: `v1_*`, `v2_*` logs.

## Findings
- **The fault is real and is hit in vanilla Kvatch.** 38 plain `NiFogProperty` objects from 9 vanilla NIFs (`kvatch\KvAnimations\*`, `kvatch\Kvatchbrickpile01`, `kvatch\WoodBarricade`) enter the property list. A plain `NiFogProperty` is **72 bytes**; the shaders read it as `BSFogProperty` (80 bytes) and fetch `Start`/`End` from bytes 72..79, **past the end of the object**.
- On unpatched main, 29 of them are read through the shader accessor. Values read are heap junk, non-zero and tiny (`-1.1e-38,-2.5e-29`, `-4.1e-38,-6.5e-27`, ...), different per object. The shaders only treat "both zero" as "no fog", so junk takes the "fog on" branch with a garbage fog range. With poison the read is exactly `0,1`, so the read lands in the controlled bytes: the fault is proven, not inferred.
- Callers (v4, resolved with dbghelp on `Oblivion64.pdb`): `BSShaderAccumulator::RegisterObject`, `ShadowLightShader::UpdatePipeline2x_AD3`, `2x_ADT`, `2x_ADT2`, `2x_ADT_Shp`, `2x_SIMPLESHADOW`, `1x_FOG`.
- The plain props carry fog colour `(0.337, 0.349, 0.373)`, a pale blue-grey. That matches the flat pale blue-grey objects in the #117 screenshot.
- **#117 removes the read**: with #117 the plain props are still seen in the node lists (38) but the diag shows 0 reads through the property state, i.e. the scene `BSFogProperty` stays in the state.
- **Visible symptom: not forced.** The Kvatch pictures with poison are bit-identical to the pictures without poison wherever the scene is static (e.g. `c0_*`, `c6_*_a`, `c7_*_a`, `c8_*_a`); other shots differ only by NPC/fire noise (same as repeat runs of main). So in these ShadowLight passes the (0,1) range did not change the picture for these meshes. Image: `m_nopoison_vs_poison_main.png` (left no poison, right poison, identical props). I did not find the condition (extra fog pass, exterior fog, other shader) that turns the junk into the flat colour; so a before/after image is not available.

## Verdict
- Faulty read exists and #117 prevents it: **passed**.
- #117 fixes the visible flicker/pale objects: **unverified** (no deterministic visual symptom reproduced).

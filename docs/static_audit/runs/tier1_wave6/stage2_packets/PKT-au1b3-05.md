## EVIDENCE_PACKET: PKT-au1b3-05

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-au1b3-05`
- **Merged Stage-1 Leads:** `["AU-1B-3-L07"]`
- **Playbook Rule & Axes:** `PB-004` (`BUFFER_ARITHMETIC`, `MOD_LIMITS`)
- **Primary Location & Symbol:** `src/TESShared/TESObjectCELL.cpp:6180-6199` (`TESObjectCELL::AddDecal`) & `src/TESShared/TESObjectCELL.cpp:3978-3993` (`TESObjectCELL::GetLocalMapTexturePath`)
- **Impact Class:** `HEAP_STACK_OVERFLOW`
- **`pr_relation`:** `NONE` *(untouched by PRs `#71`, `#105`, `fork#15`; distinct TU/functions from `G-166`/`S-43`/`S-52`)*

### Block 2: Defect Claim & Violated Engine Invariant
All path construction into fixed `char[260]` (`MAX_PATH`) stack buffers must enforce length bounds and guaranteed NUL termination before copying or concatenating external INI/plugin strings. In `TESObjectCELL::AddDecal()`, lines 6195-6198 copy `"Textures\\"` (9 bytes) into `char ptempString[260]` and call unbounded `strcat(ptempString, apTextureFile)` where `apTextureFile` comes from `Oblivion.ini`'s `sBloodTextureDefault` or a mod's `.esp` `CREA` `BloodDecalTexture` (`BSStringT<char>`, unbounded up to 65,535 bytes) — overflowing the stack frame (`0xC0000409` `/GS` abort) for any texture path `>= 251` bytes. Separately, `TESObjectCELL::GetLocalMapTexturePath()` (`:3984-3986`) calls MSVC `_snprintf(acBuffer, 260, "%s%s", ".\\Data\\Textures\\Maps\\", pfile->GetFilename())` (which omits NUL termination when formatted length `>= 260`), then calls `strlen(acBuffer)` and `strcat(acBuffer, "\\")`, causing an OOB stack read/write on `.esp` filenames `>= 239` bytes.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

1. `src/TESShared/TESObjectCELL.cpp:6180-6205` (`TESObjectCELL::AddDecal` — unbounded `strcat` into `char ptempString[260]`):
```cpp
bool TESObjectCELL::AddDecal(NiPoint3 apOrigin, NiPoint3 apDirection, const char* apTextureFile, NiAVObject* apAVObj, SInt32& aiIndex,
    NiNode* apClone, float afRotation, UInt8 acSubTex)
{
    if (TESObjectCELL::fDecalLifetime.uValue.f <= 0.0f || TESObjectCELL::iDecalsThisFrame > TESObjectCELL::iMaxDecalsPerFrame.uValue.i)
        return false;
#if OBLIVION_VERSION >= OBLIVION_1_1_425
    // 1.1 change: only decals on tri-based geometry count toward the per-frame cap.
    if (apAVObj && apAVObj->IsTriBasedGeom())
        TESObjectCELL::iDecalsThisFrame++;
#else
    TESObjectCELL::iDecalsThisFrame++;
#endif
    NiPointer<NiSourceTexture> spdecaltexture;
    if (!apTextureFile)
        return false;
    char ptempString[260];
    strcpy(ptempString, "Textures");
    strcat(ptempString, "\\");
    strcat(ptempString, apTextureFile);
    spdecaltexture = tes->CreateTextureImage(ptempString, false, false);
    if (!spdecaltexture)
        return false;
```

2. `src/Oblivion/AI/Actor.cpp:7357-7358, 7392-7393`, `src/TESShared/TESCreature.cpp:596-613`, & `src/TESShared/TESActorBaseData.cpp:405-408` (reachable external inputs):
```cpp
// Actor.cpp:7357-7358
if (GetBloodDecalTexture() && *GetBloodDecalTexture())
    GetParentCell()->AddDecal(aDamageTargetPoint, bloodvector, GetBloodDecalTexture(), 0, -1, 0);
```
```cpp
// TESCreature.cpp:596-613
const char* TESCreature::GetBloodDecalTexture()
{
    const char* result = 0;
    if (!GetNoBloodDecal())
    {
        const char* pfilename = BloodDecalTexture.GetTextureName();
        result = pfilename;
        if (!(pfilename && *pfilename))
            result = TESActorBaseData::GetBloodDecalTexture();
    }
    return result;
}
```
```cpp
// TESActorBaseData.cpp:405-408
const char* TESActorBaseData::GetBloodDecalTexture()
{
    return sBloodTextureDefault.uValue.str;
}
```

3. `src/TESShared/TESObjectCELL.cpp:3978-3993` (`TESObjectCELL::GetLocalMapTexturePath` — MSVC `_snprintf` non-NUL-termination + `strlen`/`strcat` OOB):
```cpp
void TESObjectCELL::GetLocalMapTexturePath(BSStringT<char>& apPath)
{
    char acBuffer[MAX_PATH];
    TESFile* pfile = GetFile(0);
    if (pfile)
    {
        _snprintf(acBuffer, MAX_PATH, "%s%s", ".\\Data\\Textures\\Maps\\", pfile->GetFilename());
        acBuffer[strlen(acBuffer) - 4] = 0;
        strcat(acBuffer, "\\");
    }
    else
    {
        _snprintf(acBuffer, MAX_PATH, ".\\Data\\Textures\\Maps\\");
    }
    apPath.Set(acBuffer, 0);
}
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Caller 1 (Combat Hit) | `Actor` hit-blood sites (`Actor.cpp:7358, 7393, 7556, 7594, 7630`) | `NO` | Passes `GetBloodDecalTexture()` directly into `TESObjectCELL::AddDecal` on every melee/arrow hit. |
| Input Source 1 | `TESActorBaseData::GetBloodDecalTexture` (`TESActorBaseData.cpp:405-408`) | `NO` | Returns `Oblivion.ini` `sBloodTextureDefault` string with no length cap. |
| Input Source 2 | `TESCreature::GetBloodDecalTexture` (`TESCreature.cpp:596-607`) | `NO` | Returns `.esp` `CREA` `BloodDecalTexture` (`BSStringT<char>`) with no length cap. |
| Overflow Sink 1 | `TESObjectCELL::AddDecal` (`TESObjectCELL.cpp:6195-6198`) | `NO` | `strcat(ptempString, apTextureFile)` overflows `char ptempString[260]` whenever `strlen(apTextureFile) >= 251`. |
| Overflow Sink 2 | `TESObjectCELL::GetLocalMapTexturePath` (`TESObjectCELL.cpp:3984-3986`) | `NO` | MSVC `_snprintf(..., 260, ...)` leaves `acBuffer` non-NUL-terminated when `22 + strlen(filename) >= 260` (filename `>= 238` chars); `strlen` scans OOB and writes `0` + `strcat("\\")` past buffer. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** Set `sBloodTextureDefault=<260-char path>` in `Oblivion.ini` (or load a minimal `.esp` defining a `CREA` whose blood decal texture path is `>= 251` chars).
- **T1:** Enter combat and strike any NPC/creature (or console `SetINI "sBloodTextureDefault:..."` if supported / hit target).
- **T2:** `Actor.cpp:7393` invokes `GetParentCell()->AddDecal(..., GetBloodDecalTexture(), ...)`.
- **T3:** `TESObjectCELL::AddDecal` (`TESObjectCELL.cpp:6195-6198`) writes `"Textures\\"` (9 bytes) into `char ptempString[260]` and calls `strcat(ptempString, apTextureFile)`, writing past `ptempString[259]` over the stack security cookie and saved frame.
- **T4:** Function return triggers `/GS` `__security_check_cookie` fast-fail abort (`0xC0000409`), identical to `G-166` and `G-174`.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** Same fixed-`char[260]` stack overflow family as `G-166` (`MagicShaderHitEffect.cpp:290`), `S-43` (`ModelLoader` path handlers), and `S-52` (`Main.cpp` paths); distinct TU/symbols in `TESObjectCELL.cpp`.
- **Sink Call-Site Siblings:** `TESObjectCELL::AddDecal` (overload 1, `TESObjectCELL.cpp:5473-5535`) forwards `apTextureFile` unchecked to overload 2 (`:6180`) at lines 5486, 5518, 5526, and 5533; `GetLocalMapTexturePath` is called from `GetInteriorLocalMapTextureName` (`:4004`) and `GetExteriorLocalMapTextureName` (`:4019`, via `SaveLocalMap` console command `TESScriptFunctions.cpp:10561, 10582`).

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
1. For `GetLocalMapTexturePath`, Windows filesystem limits normally cap a single filename component to 255 chars (`< 238` is typical, though `238..255`-char `.esp` filenames are legal on NTFS and immediately hit `_snprintf`'s non-NUL-termination!).
2. For `AddDecal`, both `Oblivion.ini`'s `sBloodTextureDefault` and `.esp` `CREA` `BloodDecalTexture` have zero length clamping (`BSStringT<char>`), making `AddDecal` trivially and deterministically exploitable via a 1-line INI edit or minimal `.esp`!

---

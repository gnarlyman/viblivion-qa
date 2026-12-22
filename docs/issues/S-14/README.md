# S-14: MagicShaderHitEffect unbounded sprintf into char path[260] + unclamped _alloca in LoadTextureChunk

| Field | Value |
| --- | --- |
| **ID** | `S-14` |
| **Domain** | Game Issue (`viblivion`) / Buffer Overflow & Plugin Loading (Vanilla defect) |
| **Rule / Severity** | `PB-004` / **`HIGH`** |
| **Audit Unit / Packet** | `AU-1C-1c` / `PKT-effects-06` (`origin/main` @ `81c0ecd`) |
| **PR Relation** | `NONE` |
| **Status** | **PROMOTED -> [`G-166`](../G-166/README.md)** (confirmed runtime `0xC0000409` in `vib_run_13793`, Build `#355`) |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof

- **Locations:** `src/Oblivion/Magic/MagicShaderHitEffect.cpp:202-211,288-289,341-342; src/TESShared/TESTexture.cpp:145-157`
- TESEffectShader::Load reads ICON/ICO2 texture strings via TESTexture::LoadTextureChunk (unclamped _alloca(GetChunkSize()), no length cap). MagicShaderHitEffect::Init (:289,:342) and dtor (:203,:209) run unbounded sprintf(path, "%s\\%s", "Textures", name) into char path[260]; any path >= 251 bytes smashes the stack (/GS 0xC0000409).

## Chronological Witness (`T0..Tk`)

- T0: Minimal .esp defines/overrides an EFSH record with a 255-byte ICON or ICO2 texture path.
- T1: Load Oblivion64.exe with that .esp enabled.
- T2: Run `player.pms <EFSH_FormID>` to invoke MagicShaderHitEffect::Init.
- T3: sprintf writes 265 bytes into char path[260] -> deterministic 0xC0000409 STATUS_STACK_BUFFER_OVERRUN.

## Stage-4 Runtime Proof Plan (Zero Game Code Edits)

Standard Oblivion64.exe + minimal generated .esp with 255-byte EFSH ICON path -> `player.pms <id>` -> 0xC0000409 fast-fail.

## Proposed Fix Direction & Ripple Surface

- **Fix:** Replace all 4 sprintf calls with snprintf checking truncation; heap-allocate/cap & NUL-terminate in TESTexture::LoadTextureChunk.
- `HORIZONTAL_SIBLING` `src/TESShared/TESTexture.cpp:145` — 23+ form types call LoadTextureChunk; sweep consumers formatting GetTextureName() via sprintf into char[260].

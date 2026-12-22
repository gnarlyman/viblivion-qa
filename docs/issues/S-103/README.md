# S-103: `TESObjectCELL::AddDecal` and `GetLocalMapTexturePath` `char[260]` Stack Buffer Overflows

| Field | Value |
|---|---|
| **ID** | `S-103` |
| **Domain** | Game Issue (`viblivion`) / `Rendering / Vulkan / Shader` |
| **Rule / Axes** | `PB-004` (`BUFFER_ARITHMETIC`, `MOD_LIMITS`) |
| **Severity** | `HIGH` |
| **PR Relation** | `NONE` |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
`TESObjectCELL::AddDecal` (`src/TESShared/TESObjectCELL.cpp:6195-6198`) writes `"Textures\\"` (9 bytes) into fixed stack buffer `char ptempString[260]` and appends `apTextureFile` via unbounded `strcat(ptempString, apTextureFile)`. `apTextureFile` flows directly from `Oblivion.ini` `sBloodTextureDefault` (`TESActorBaseData.cpp:405-408`) or `.esp` `CREA` `BloodDecalTexture` (`TESCreature.cpp:596-607`, unbounded `BSStringT<char>`), overflowing `ptempString` and tripping `/GS` (`0xC0000409`) whenever `strlen(apTextureFile) >= 251`. In the same TU, `TESObjectCELL::GetLocalMapTexturePath` (`TESObjectCELL.cpp:3980-3987`) formats `21`-byte `".\\Data\\Textures\\Maps\\"` + `pfile->GetFilename()` using MSVC `_snprintf(acBuffer, MAX_PATH, ...)` without guaranteed NUL termination, causing `strlen(acBuffer)` OOB stack reads and `acBuffer[strlen(acBuffer) - 4] = 0; strcat(acBuffer, "\\");` OOB stack writes for legal `239..255`-char `.esp` filenames.

## Chronological Witness (`T0..Tk`)
- **T0 (`src/TESShared/TESCreature.cpp:601` / `TESActorBaseData.cpp:407`):** Enabled `.esp` `CREA` record defines a `>= 251`-char `BloodDecalTexture` (`NAM0`) string (or `sBloodTextureDefault` in INI is `>= 251` chars).
- **T1 (`src/Oblivion/AI/Actor.cpp:7358, 7393`):** Combat hit calls `GetParentCell()->AddDecal(..., GetBloodDecalTexture(), ...)`, forwarding `apTextureFile` via `TESObjectCELL.cpp:5486, 5518, 5526, 5533`.
- **T2 (`src/TESShared/TESObjectCELL.cpp:6195-6198`):** `strcat(ptempString, apTextureFile)` writes past `ptempString[259]`, corrupting the stack security cookie.
- **T3 (`src/TESShared/TESObjectCELL.cpp:6201`):** `AddDecal` returns `false`, triggering deterministic `0xC0000409` (`STATUS_STACK_BUFFER_OVERRUN`).

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
- **Flags & Fixture:** `--guard-heap 1` + minimal `.esp` defining a test `CREA` (`0x01000CE0`) with a 300-char `NAM0` blood decal texture path.
- **Repro Steps:** Launch `Oblivion64.exe`, run `coc TestingHall`, `player.PlaceAtMe 01000CE0 1 128 0`, and strike the creature once with a melee weapon.
- **Confirming vs Falsifying Oracle:** Confirmed by deterministic `0xC0000409` fast-fail on return from `TESObjectCELL::AddDecal`; falsified if `AddDecal` executes and returns cleanly.

## Proposed Fix & Ripple Surface
- Format `AddDecal` paths using `std::snprintf(ptempString, sizeof(ptempString), "Textures\\%s", apTextureFile)` (rejecting truncated results `>= sizeof(ptempString)`), and rewrite `GetLocalMapTexturePath` using bounded length calculation / `BSStringT` or `std::snprintf` without post-hoc `strcat`.
- Audit paired call sites in `TESObjectCELL.cpp:5473-5535` and `SaveLocalMap` (`TESScriptFunctions.cpp:10561, 10582`).

- **Audit Unit / Packet:** `AU-1B-3` / `PKT-au1b3-05` (`origin/main` @ `81c0ecd`, Wave 6 `Helium -> Neon -> Carbon`, Playbook `v1.4`)

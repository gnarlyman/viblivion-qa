# S-43: Unchecked `strcpy`/`strcat` Stack Overflows (`char[260]` / `char[1000]`) in `ModelLoader` Path Handlers & `LockFreeCaseInsensitiveStringMap`

| Field | Value |
|---|---|
| **ID** | `S-43` |
| **Domain** | Game Issue (`viblivion`) / Buffer Arithmetic & Mod Input Bounds |
| **Rule / Axes** | `PB-004` (`BUFFER_ARITHMETIC`, `MOD_LIMITS`, `OBSE_RUNTIME`) |
| **Severity** | `HIGH` |
| **PR Relation** | `NONE` |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 verification** |

## Summary & Static Proof
`.esp` `MODL` subrecords (up to 65,535 bytes) and OBSE `SetModelPath` / `SetModelPathEX` (up to 16,384 bytes) supply arbitrary-length strings into `TESModel::cModel`, which `ModelLoader` copies via unchecked `strcpy`/`strcat` into `char[260]` (`StandardizeModelPath` at `5094-5109`, `Model::InitModel` at `5059-5062`, `QueueAnimations` at `3615-3665`, `QueueCreatureParts` at `4934`, `QueueModelList` at `4983-4984`, `QueueKFList` at `5671-5672`, `BuildKFFileList` at `5699-5705`, `QueuedTreeModel::QueueMe` at `4526-4529`) and `char pkey[1000]` (`LockFreeCaseInsensitiveStringMap::GetAt/SetAt/RemoveAt` at `4691-4731`, which also passes signed `char` directly to `tolower(int)`).

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
- Load a minimal `.esp` with a 300-byte or 1,100-byte `MODL` path and run `player.placeatme <FormID> 1`.
- **Confirming Oracle:** `0xC0000409` `/GS` stack-cookie crash.

- **Audit Unit / Packet:** `AU-0-1-1` / `PKT-au011-07` (`origin/main` @ `81c0ecd`, Tier-0 direct `Gemini Carbon (High)`, Playbook `v1.3`)

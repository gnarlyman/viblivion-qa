# S-93: Unbounded `sprintf` Stack Buffer Overflows on Mod `ICON` / `GMST` Strings in `InventoryChanges` (`SetQuickKeyItem` & `RemoveStolenItems`) and Siblings

| Field | Value |
|---|---|
| **ID** | `S-93` |
| **Domain** | Game Issue (`viblivion`) / `UI / Menu / Input` |
| **Rule / Axes** | `PB-004` (`BUFFER_ARITHMETIC`, `MOD_LIMITS`) |
| **Severity** | `HIGH` |
| **PR Relation** | `NONE` |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
`TESTexture::LoadTextureChunk` (`src/TESShared/TESTexture.cpp:145-157`) loads arbitrary-length `.esp` `ICON` subrecords (up to 65,535 bytes) into `BSStringT<char>` without clamping (and using unchecked `_alloca(GetChunkSize())` without NUL-termination enforcement), while `GMST` overrides load arbitrary-length `.esp` strings. Two `InventoryChanges` UI notification sinks copy these untrusted strings with unbounded `sprintf` into 260-byte stack arrays:
1. `InventoryChanges::RemoveStolenItems` (`src/TESShared/InventoryChanges.cpp:7483-7484`): `sprintf(icon, "%s\\%s", "Icons", TESTexture::GetTextureName(pObj, pPlayer))` overflows `char icon[260]` when `strlen(ICON) >= 254` and `pFilter != nullptr` (`HighProcess.cpp:2931`).
2. `InventoryChanges::SetQuickKeyItem` (`src/TESShared/InventoryChanges.cpp:5299-5300`): `sprintf(message, "%s", sQuickKeyCantEquipBound.uValue.str)` overflows `char message[0x104]` when `strlen >= 260` (actually `Interface::ShowNotify` accepts `sQuickKeyCantEquipBound.String()` directly without needing a stack copy at all).

## Chronological Witness (`T0..Tk`)
- **T0 (`TESTexture.cpp:150-153`):** `.esp` loads a >= 254-byte `ICON` path and/or >= 260-byte `sQuickKeyCantEquipBound` `GMST`.
- **T1 (`InventoryChanges.cpp:5300` / `7484`):** Assigning a bound item to a quick key or having an owner confiscate the stolen item (`HighProcess.cpp:2931`) runs unbounded `sprintf` into `char[260]`.
- **T2 (Function epilogue):** MSVC `/GS` cookie check aborts with `0xC0000409`.

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
1. Enable a minimal `.esp` with a 320-byte `sQuickKeyCantEquipBound` `GMST` and a stealable `TESObjectMISC` carrying a 300-byte `ICON` path.
2. Launch `Oblivion64.exe --guard-heap 1`, cast Bound Dagger (`000560C4`), and attempt to bind it to Quick Key `1` in Inventory; in a second run, trigger owner stolen-item confiscation of the `TESObjectMISC` item.
- **Confirming Oracle:** Immediate `0xC0000409` stack-buffer-overrun fast-fail in `SetQuickKeyItem` and `RemoveStolenItems`.
- **Falsifying Oracle:** Notification renders cleanly with no stack corruption.

## Proposed Fix & Ripple Surface
- Replace fixed stack buffers + `sprintf` with `snprintf(..., sizeof(buf), ...)` or `BSStringT<char>::SPrintF` (or pass `sQuickKeyCantEquipBound.String()` directly) in `InventoryChanges.cpp:5299-5300, 7483-7484` and horizontal siblings `TESContainer.cpp:685` and `TESScriptFunctions.cpp:9367`; enforce heap buffering and explicit NUL termination in `TESTexture::LoadTextureChunk` (`TESTexture.cpp:150-153`).

- **Audit Unit / Packet:** `AU-1B-1` / `PKT-au1b1-10` (`origin/main` @ `81c0ecd`, Wave 6 `Helium -> Neon -> Carbon`, Playbook `v1.4`)

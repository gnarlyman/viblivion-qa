# Blockhead v11.x modder contract and public interface

This contract covers shadeMe’s Blockhead 11.0 and 11.1 for classic Oblivion 1.2.0.416 with OBSE 21 or later. The two releases share the script signatures, INI keys, and primary asset names below. The 11.1 changes relevant to asset packs are body normal-map resolution and a fix for unequipping overridden equipment. The contract was checked against public definitions and published OBSE load logs. It has no live game test results. [Author’s release description and changelog](https://www.nexusmods.com/oblivion/mods/43752?tab=description) · [Author’s release listing](https://www.nexusmods.com/oblivion/mods/43752?tab=files)

## 1. OBSE plugin identity

The exact `PluginInfo` name is `Blockhead`. `IsPluginInstalled` with `Blockhead` returns `1` when the plugin is present and `0` otherwise. `GetPluginVersion` with the same name returns the packed build integer, or `-1` when absent. Custom builds can have different low 16 bits. The most significant byte encodes the major version and the next byte encodes the minor version. [OBSE command reference](https://github.com/nh2/obse/blob/master/obse_command_doc.html#GetPluginVersion)

| Release | Hex integer | Decimal integer | Published runtime evidence |
| --- | --- | ---: | --- |
| 11.0 | `0x0B00390B` | 184563979 | [2019 OBSE load log](https://forums.nexusmods.com/topic/7775993-how-can-i-get-blockhead-working-with-vortex/) |
| 11.1 | `0x0B014C55` | 184634453 | [OBSE load log identified as 11.1](https://forums.nexusmods.com/topic/13485540-oblivion-obse/) |

## 2. Script command table

Each parameter is shown as **OBSE ParamType kind / exact human label / optional flag**. Flag `0` is required and flag `1` is optional. The kinds are `String` (`0x00`), `Integer` (`0x01`), `Float` (`0x02`), `InventoryObject` (`0x03`), `Actor` (`0x06`), `Race` (`0x0F`), and `NPC` (`0x23`).

**Format arguments** expands in place to exactly 21 consecutive parameter entries. Entry 1 is `String / format string / 0`. Entries 2 through 21 are each `Float / variable / 1`, in order. The count consumed at runtime depends on the OBSE format specifiers. Literal paths require zero `variable` arguments. The explicit trailing parameters follow the consumed format arguments. [OBSE format specifiers](https://github.com/nh2/obse/blob/master/obse_command_doc.html#Format_Specifiers)

| Opcode | Command | Short alias | `referenceRequired` | Return type | Ordered parameters |
| --- | --- | --- | ---: | --- | --- |
| `0x27F0` | `SetBodyAssetOverride` | None | 0 | Number | **Format arguments** → `Integer / body part / 0` → `Integer / asset type / 0` → `NPC / npc / 1` |
| `0x27F1` | `GetBodyAssetOverride` | None | 0 | String | `Integer / body part / 0` → `Integer / asset type / 0` → `NPC / npc / 1` |
| `0x27F2` | `ResetBodyAssetOverride` | None | 0 | Number | `Integer / body part / 0` → `Integer / asset type / 0` → `NPC / npc / 1` |
| `0x27F3` | `GetFaceGenAge` | None | 0 | Number | `NPC / npc / 1` |
| `0x27F4` | `SetFaceGenAge` | None | 0 | Number | `Integer / age / 0` → `NPC / npc / 1` |
| `0x27F5` | `SetHeadAssetOverride` | None | 0 | Number | **Format arguments** → `Integer / body part / 0` → `Integer / asset type / 0` → `NPC / npc / 1` |
| `0x27F6` | `GetHeadAssetOverride` | None | 0 | String | `Integer / body part / 0` → `Integer / asset type / 0` → `NPC / npc / 1` |
| `0x27F7` | `ResetHeadAssetOverride` | None | 0 | Number | `Integer / body part / 0` → `Integer / asset type / 0` → `NPC / npc / 1` |
| `0x27F8` | `RefreshAnimData` | None | 1 | Number | `Integer / int / 1` |
| `0x27F9` | `SetAgeTextureOverride` | None | 0 | Number | **Format arguments** → `NPC / npc / 1` |
| `0x27FA` | `ResetAgeTextureOverride` | None | 0 | Number | `NPC / npc / 1` |
| `0x27FB` | `ToggleAnimOverride` | None | 0 | Number | `Integer / state / 0` → `NPC / npc / 1` |
| `0x27FC` | `RegisterEquipmentOverrideHandler` | None | 0 | Number | `InventoryObject / handler script / 0` → `Actor / filter ref / 1` → `NPC / filter npc / 1` → `Race / filter race / 1` → `InventoryObject / filter equipped item / 1` |
| `0x27FD` | `UnregisterEquipmentOverrideHandler` | None | 0 | Number | `Integer / handler id / 0` |

`0x27FE` and `0x27FF` have no Blockhead command. `RefreshBodyAssetOverrides` has no v11.x registration or alias. The `body part` label on the three head commands takes a head part ID. [Published 11.1 opcode registration](https://github.com/doitsujin/dxvk/issues/2455)

### Argument and result conventions

- `npc` is an NPC base form. An explicit base form takes precedence over the calling reference. Omit the argument on an NPC reference to select its base form. Every reference using that base form uses the same scripted override. Calls with neither an NPC base argument nor a suitable calling reference have no target.
- The behaviors below apply to calls whose arguments OBSE accepts. Argument extraction failure supplies no plugin-defined error code. A Number registration with no meaningful result is a side-effect command. Its result has no success semantics.
- Path setters for head and body accept an asset path relative to its `Data\Textures` or `Data\Meshes` root. The expanded path must have at least three characters and be discoverable by Oblivion’s asset lookup. Use the appropriate extension. A failed path check preserves any previous override.

| Command | Observable behavior and result |
| --- | --- |
| `SetBodyAssetOverride` | Add or replace the script override for an NPC base, body part, and asset type `1`, `2`, or `3`. Returns `1` if stored. Returns `0` for an unavailable path, unsupported asset type, or missing target. |
| `GetBodyAssetOverride` | Return the stored scripted path for the requested body part and asset type. With a valid NPC, returns the empty string for no entry or an unsupported asset type. A missing target leaves the string unassigned, with numeric result `0`. |
| `ResetBodyAssetOverride` | Remove the scripted body override for the key. A missing entry, target, or unsupported asset type has no effect. Returns `0` regardless of whether an entry was removed. |
| `GetFaceGenAge` | Return the NPC’s current FaceGen age as a floating-point number. A missing target supplies no age result. |
| `SetFaceGenAge` | Set the NPC’s FaceGen age. The accepted integer is interpreted as unsigned and clamped to `15`–`65`, inclusive. Ordinary values under `15` become `15`, values over `65` become `65`, and a signed negative integer represented as an unsigned value clamps to `65`. A missing NPC has no effect. No meaningful result. |
| `SetHeadAssetOverride` | Add or replace the script override for an NPC base, head part, and asset type `1` or `2`. Returns `1` if stored. Returns `0` for an unavailable path, unsupported asset type, or missing target. |
| `GetHeadAssetOverride` | Return the stored scripted path for the requested head part and asset type. With a valid NPC, returns the empty string for no entry or an unsupported asset type. A missing target leaves the string unassigned, with numeric result `0`. |
| `ResetHeadAssetOverride` | Remove the scripted head override for the key. A missing entry, target, or unsupported asset type has no effect. Returns `0` regardless of whether an entry was removed. |
| `RefreshAnimData` | Refresh the calling reference’s animation state and reevaluate Blockhead special-animation matches for an NPC reference. The optional integer is ignored. No meaningful result. |
| `SetAgeTextureOverride` | Store or replace the NPC’s age-texture prefix relative to `Data\Textures`. The prefix may be empty or end in a separator and is stored without length or existence validation at assignment time. Existence is evaluated during FaceGen lookup for individual age files. A missing target has no effect. Returns `0` whether or not the prefix was stored. |
| `ResetAgeTextureOverride` | Remove the NPC’s scripted age-texture prefix. A missing entry or target has no effect. No meaningful result. |
| `ToggleAnimOverride` | `0` opts out of both Blockhead special-animation groups. Any nonzero value allows the groups enabled in the INI. The setting belongs to the NPC base form and takes effect at the next animation refresh. An explicit `RefreshAnimData` on the reference applies the change immediately to its animation state. A missing target has no effect. Returns `0`. |
| `RegisterEquipmentOverrideHandler` | Register an OBSE user-defined function with optional filters. Returns a positive handler ID on success and `0` if disabled, the script is absent or is not a UDF, a registration limit has been reached, or equipment overrides are currently being evaluated. See §3.6 for the callback contract. |
| `UnregisterEquipmentOverrideHandler` | Remove the handler for the supplied ID. Returns `1` if removed, or `0` for an unknown or zero ID, disabled equipment overrides, or a call during equipment override evaluation. |

The getters report scripted assignments only. A setter can store a path for an unsupported part ID with a supported asset type, and the corresponding getter can return it. Rendering uses only the supported parts and asset combinations below. A successful setter reports storage of the path. An already-loaded head or body reflects the change when its 3D is rebuilt. [Original command and refresh documentation](https://www.scribd.com/document/390053883/Blockhead-Readme)

## 3. Asset overrides

### 3.1. Tiers, identifiers and file roots

Priority for each supported head or body asset is **Tier 1 (script) → Tier 2 (PerNPC) → Tier 3 (PerRace) → default game asset**. The first available entry wins independently for each part and asset type. An INI toggle can disable its named filesystem lookup. Tier numbers are documentation labels. The script commands select the asset type and part, with Tier 1 implicit. [Author’s tier documentation](https://www.nexusmods.com/oblivion/mods/43752?tab=description)

- `<ID8>` is the NPC **base** FormID written as eight uppercase hexadecimal digits with high byte `00`. For instance, `3A001234` becomes `00001234`. The player's base ID is `00000007`.
- `<Plugin>` is the filename, including `.esm` or `.esp`, of the plugin that originated the NPC base record. A later plugin that merely overrides the record does not change the directory or animation tag. For instance, the player’s plugin component is `Oblivion.esm`. A runtime-created base with no originating file has no PerNPC file match. A placed reference to an existing base uses that base’s token and plugin.
- `<RaceName>` is the race’s display name from the loaded race record, with its spaces and punctuation, excluding the EditorID and FormID. `<Sex>` is `F` for female and `M` for male.
- `<Root>` and `<ext>` are the paired root and extension from the following table. Every full path shown starts at the Oblivion installation directory. A `stem` is the filename and any stated parent directories with its extension omitted.

| Asset type ID | Asset | `<Root>` | `<ext>` | Valid use |
| ---: | --- | --- | --- | --- |
| 1 | Texture | `Textures` | `dds` | Body and textured head slots |
| 2 | Model | `Meshes` | `nif` | Head and body |
| 3 | Body FaceGen texture data | `Meshes` | `egt` | Body EGT only |

Type `0` and other unlisted asset type IDs are unsupported. The canonical filesystem names use the literal directory and suffix spellings below. For loose assets, create the directories as shown. Model and texture existence checks use the game’s asset lookup, so a correctly mounted BSA can supply matching assets. `SpecialAnims` discovery uses loose files on disk. [Per-NPC file and companion examples](https://www.shrine-of-kynareth.de/using-blockhead-for-personalized-vanilla-race-characters)

### 3.2. Head assets, eyes, ears and hair

| Head part ID | Filename token | Supported asset types |
| ---: | --- | --- |
| 0 | `Head` | Texture, Model |
| 1 | `EarsMale` | Texture, Model |
| 2 | `EarsFemale` | Texture, Model |
| 3 | `Mouth` | Texture, Model |
| 4 | `TeethLower` | Texture, Model |
| 5 | `TeethUpper` | Texture, Model |
| 6 | `Tongue` | Texture, Model |
| 7 | `EyesLeft` | Model |
| 8 | `EyesRight` | Model |

| Tier | Exact full path or source |
| --- | --- |
| 1 | Script-selected file under `Data\<Root>\`, via `SetHeadAssetOverride`. |
| 2 | `Data\<Root>\Characters\HeadAssetOverrides\PerNPC\<Plugin>\<ID8>_<HeadPart>.<ext>` |
| 3, assigned race path | `Data\<Root>\<OriginalStem>_<Sex>.<ext>`. `<OriginalStem>` includes the original asset’s directories relative to `<Root>`. |
| 3, unassigned race path | `Data\<Root>\Characters\HeadAssetOverrides\PerRace\<Sex>\<RaceName>_<HeadPart>.<ext>` |
| Default | The original model or texture path used by FaceGen for that slot. |

- For an assigned path, the gender variant replaces the last four characters of the original path (assumed length at least four) with `_F.dds`, `_M.dds`, `_F.nif`, or `_M.nif`. An absent suffixed asset falls back to that original path. The shared `PerRace` folder is for unassigned (null or empty) paths. A configured non-empty path that points to a missing file still counts as assigned. Tier 1 scripted paths are validated once at assignment time (`SetHeadAssetOverride`) and supplied directly on subsequent lookups. Model and texture are independent, so one can be gender-specific while the other uses the original.
- Assigned `EarsMale` and `EarsFemale` paths omit the adjacent gender variant lookup and retain the original ear path at Tier 3. When an ear slot is unassigned on the race, Tier 3 checks `PerRace\<Sex>\<RaceName>_<HeadPart>.<ext>` independently for each unassigned slot (`EarsMale` and `EarsFemale`) under the actor’s `<Sex>` directory (`M` or `F`). Tier 2 ear filenames use the ear token without an extra sex suffix or directory.
- Eye meshes follow the model table. Eye textures come from the eyes record. Eyelashes have no dedicated Blockhead token or suffix rule. If a mod represents eyelashes in an existing slot, that slot’s file naming and asset-type rules apply.
- Hair uses the model and texture paths of the selected hair record. Look beside the original file for `Data\Meshes\<ModelStem>-<Sex>.nif` or `Data\Textures\<TextureStem>-<Sex>.dds` when the corresponding `[HeadOverride]` hair setting is enabled. Examples are `Braids-F.nif` and `Braids-F.dds`. Each lookup independently falls back to the hair record’s original asset. Hair has no PerNPC head token or script asset slot.
- For head and hair overrides, use the selected NIF stem for its required `.tri`, `.egm`, and `.egt` companions. Use the diffuse texture’s stem followed by `_n.dds` for its normal map. For example, `HumanHead_F.nif` takes the model companions `HumanHead_F.tri`, `HumanHead_F.egm`, and `HumanHead_F.egt`, while `HumanHead_F.dds` takes `HumanHead_F_n.dds`. A PerNPC model uses the `<ID8>_<HeadPart>` stem for its companions. Hair companions retain the hyphenated sex suffix. Companion formats apply when the particular asset uses them. Age textures have the distinct lookup described in §3.4. [Author’s gender variant example](https://www.gamesas.com/blockhead-t335270.html) · [Author’s v11.1 path conventions](https://www.nexusmods.com/oblivion/mods/43752?tab=description)

### 3.3. Body assets and refresh

| Body part ID | Filename token |
| ---: | --- |
| 2 | `UpperBody` |
| 3 | `LowerBody` |
| 4 | `Hand` |
| 5 | `Foot` |
| 15 | `Tail` |

| Tier | Exact full path or source |
| --- | --- |
| 1 | Script-selected file under `Data\<Root>\`, via `SetBodyAssetOverride`. |
| 2 | `Data\<Root>\Characters\BodyAssetOverrides\PerNPC\<Plugin>\<ID8>_<BodyPart>.<ext>` |
| 3 | `Data\<Root>\Characters\BodyAssetOverrides\PerRace\<Sex>\<RaceName>_<BodyPart>.<ext>` |
| Default | The game’s original body asset for the part, usually from the race’s corresponding sex entry. |

- The Tier 2 filename is shared by both sexes. Tier 3 selects exactly the actor’s sex directory. For example, `Data\Meshes\Characters\BodyAssetOverrides\PerRace\F\Imperial_UpperBody.nif` is the female Imperial upper-body mesh.
- Texture `.dds`, model `.nif`, and Body EGT `.egt` files are separate lookups. Tier 1 scripted paths are validated once on assignment (`SetBodyAssetOverride`) and used without re-probing existence on subsequent lookups. Place Body EGTs under `Meshes`. The PerNPC **texture** INI key controls PerNPC EGT discovery. The PerRace **model** INI key controls PerRace EGT discovery. A Body EGT override participates only when the engine supplies a non-null vanilla body texture model record (`0x0052D612`) and uses the engine’s standard body modulation palette key without custom cache rewriting. Model and diffuse overrides can supply a supported part without a preassigned asset, including a tail diffuse texture on a race that lacks one (`0x0052D472`).
- For the 11.1 body auxiliary texture derivation (`0x0047AEFB` in `BipedAnim::AdjustSkinComplexion`), full-stem preservation before appending the requested suffix (such as `_n`) and original extension applies when the last underscore occurs after the last backslash (`\`) and either: (1) case-sensitive `"HeadAssetOverrides"` appears anywhere in the path and the characters immediately after that final underscore start with case-sensitive `Head`, `EarsMale`, `EarsFemale`, `Mouth`, `TeethLower`, `TeethUpper`, `Tongue`, `EyesLeft`, or `EyesRight`; or (2) case-sensitive `"BodyAssetOverrides"` appears anywhere in the path and the characters immediately after that final underscore start with case-sensitive `UpperBody`, `LowerBody`, `Hand`, `Foot`, or `Tail`. For example, `00000007_UpperBody.dds` produces `Data\...\00000007_UpperBody_n.dds`. Outside those two case-sensitive substring + prefix matches, an eligible final underscore and trailing characters are stripped before appending the suffix. `Data\` is prepended unless the stem starts with `\`, has `:` at character 2, or starts with `data` case-insensitively. 11.0 has the body normal-map naming bug fixed in 11.1. [Author’s 11.1 changelog](https://www.nexusmods.com/oblivion/mods/43752?tab=description)
- Body skin overrides apply when the actor’s body assets are rebuilt, and equipment meshes can cover the affected parts. Trigger a normal 3D rebuild, for example by equipping and unequipping a wearable for the player. This is also the documented fix for stale player body models after a save load with a different player sex. The enabled RaceSexMenu poser feature refreshes the player body when the menu updates the character’s 3D. There is no `RefreshBodyAssetOverrides` command. [Original body refresh documentation](https://www.scribd.com/document/390053883/Blockhead-Readme)

### 3.4. Age detail textures

Age overlays are selected independently of the head diffuse texture. The number in a filename is the integer age requested by FaceGen, formatted as decimal without zero padding.

| Priority | Exact full path |
| ---: | --- |
| 1 | `Data\Textures\<ScriptPrefix><Age>.dds` where `<ScriptPrefix>` is the value from `SetAgeTextureOverride`. |
| 2 | `Data\Textures\Characters\AgeTextureOverrides\<Plugin>\<ID8>_<Age>.dds` |
| 3 | `Data\Textures\<OriginalHeadTextureStem><Sex><Age>.dds` where the stem comes from the original FaceGen head texture path. |

Each eligible source (with Tier 1 accepting an empty stored `<ScriptPrefix>`) probes all of its age candidates before moving to the next source. For requested integer age `A <= 100` (including `0` or negative integers), first probe exact `A`; on failure let `D = A - (A % 10)` (remainder truncated toward zero) and probe `D`, `D - 10`, `D - 20`, … while `D > 0`. Requests with `A > 100` perform zero probes across all tiers. Tier 3 strips the last four characters of the retained original head diffuse path when head slot `0` was overridden and had an original diffuse (otherwise using the current FaceGen call’s base diffuse path) and appends the base NPC’s sex (`M` or `F`) and `<Age>.dds` with no underscore. For a valid `TESNPC`, a total miss across all tiers yields an empty path with no vanilla fallback; when no `TESNPC` is present (e.g., a race-only preview), lookup delegates to vanilla `BSFaceGenManager::GetAsNearestDetailDDSFile` (`0x00551A00`).

With an original head texture of `HumanHead.dds` and a female diffuse override of `HumanHead_F.dds`, the default age file for age `40` is `HumanHeadF40.dds`. The diffuse override’s `_F` suffix does not become part of the age basename. A scripted prefix or a PerNPC age file can supply overlays matching a different UV layout. Script and PerNPC prefixes receive only the decimal age and `.dds`, with no automatic sex character. For example, script prefix `Characters\Custom\Older_` produces `Data\Textures\Characters\Custom\Older_40.dds`. The PerNPC age directory is independent of the head override INI toggles. [Author’s age-overlay documentation](https://www.nexusmods.com/oblivion/mods/43752?tab=description)

### 3.5. Special animations and inventory idles

NPC special-animation overrides are loose `.kf` files in the `SpecialAnims` subdirectory of the actor’s skeleton directory. The default skeleton is under `Data\Meshes\Characters\_Male`, giving these standard paths. For an NPC using a different skeleton directory, substitute its directory for `Characters\_Male` in both paths. Engine support for playback on custom skeletons still applies.

| Match | Exact standard path |
| --- | --- |
| PerNPC | `Data\Meshes\Characters\_Male\SpecialAnims\<AnimStem>_BLKD_PERNPC_<Plugin>_<ID8>.kf` |
| PerRace | `Data\Meshes\Characters\_Male\SpecialAnims\<AnimStem>_BLKD_PERRACE_<RaceName>_<Sex>.kf` |

Use the vanilla animation naming convention for `<AnimStem>`, such as `BowIdle`. The tag includes the literal `_BLKD_`. At animation reconstruction (`0x004E3490`), existing `_BLKD_` entries (matched case-insensitively) are always removed first, even when opted out or disabled in the INI. Scanning requires an NPC with a race and a non-empty skeleton path containing `\`. PerRace matches require a race display name of at least three bytes. Matching bare filenames are appended (never sorted or prepended) from the PerRace scan first and the PerNPC scan second, each in filesystem enumeration order while omitting already-listed filenames. `ToggleAnimOverride` opts the NPC out of both groups. [Author’s special-animation documentation](https://www.nexusmods.com/oblivion/mods/43752?tab=description)

Inventory idle replacement applies to the player’s 3D inventory preview queue (`0x0066951A`, before `Animation::Init` at `0x00475D80`) through `[InventoryIdleOverride]`. Queue entries are matched case-insensitively by basename after the final `\` in strict monotonic order across the 11-entry vanilla table (`Idle.kf`, `HandToHandIdle.kf`, `HandToHandTorchIdle.kf`, `OneHandIdle.kf`, `OneHandTorchIdle.kf`, `TwoHandIdle.kf`, `TwoHandTorchIdle.kf`, `StaffIdle.kf`, `StaffTorchIdle.kf`, `BowIdle.kf`, `BowTorchIdle.kf`); skipped table slots are allowed, while an unmatched or out-of-order queue entry ends the scan. For a recognized slot with a configured INI string of at least 4 bytes, `Meshes\<DirectoryOfOriginalKF>\<INIValue>` (fitting in `< 0x104` bytes including terminator) is checked via `FileFinder` and, when found, replaces the queue entry with that `Meshes\...` path. `Idle.kf`, `TwoHandTorchIdle.kf`, `StaffTorchIdle.kf`, and `BowTorchIdle.kf` have no INI replacer key.

### 3.6. Equipment handler contract

`RegisterEquipmentOverrideHandler` takes a script form containing an OBSE UDF. The registered parameter kind for the script is `InventoryObject`. A script form supplied through an OBSE `ref` variable is a supported invocation. The four optional filters are exact matches on the wearer reference, NPC base form, race form, and original equipped item form. Omitted or null filters match any value. All supplied filters must match. IDs start at `1` for a fresh plugin process and increase with successful registrations up to `16777214` inclusive. Registration and unregistration during callback evaluation fail. [Working modder registration and callback example](https://forums.nexusmods.com/topic/13512688-blockhead-newbie-help/)

The UDF runs on the wearer reference, with four positional arguments. In a script declare three `ref` arguments followed by a numeric integer variable such as `short` or `long`.

| Position | Argument | Value |
| ---: | --- | --- |
| 1 | Equipped item | Original equipped item base form. |
| 2 | NPC | Wearer’s NPC base form. |
| 3 | Race | Wearer’s race form. |
| 4 | Female | `0` for male, `1` for female. |

Return an OBSE array with exactly two elements and these **numeric** keys via `SetFunctionValue`.

| Key | Value type | Meaning |
| ---: | --- | --- |
| `0` | Number | Priority. Values clamp to `0`–`100`, then any fractional part is discarded. `0` is a valid priority. |
| `1` | Form | A form with an applicable biped model, such as armor or clothing, with a nonempty worn model path for the wearer’s sex. |

A missing result, wrong shape or value type, NaN priority, or a missing sex-specific model path (with no opposite-sex fallback) supplies no candidate. Selection checks the original item’s biped slot mask: split ring calls (`BO_RIGHT_RING` `6` or `BO_LEFT_RING` `7`) require either ring bit set, and all other calls require at least one occupied slot in `0..15` (excluding `Hair` `1` when `Head` `0` is occupied). By default, the replacement must have the exact same record type as the original item. With `CheckOverrideSourceType=0`, a different record type is permitted if it supplies a `TESBipedModelForm`. All matching handlers are evaluated in increasing registration-ID order (even after a `100` score), and the winner maximizes `(truncated_clamped_score, handler_id)` lexicographically so ties go to the newest registration. Without a candidate, the original model is used.

The result selects the replacement form’s male or female worn biped model. The replacement NIF’s materials and texture paths provide its appearance. The callback has no independent texture result, filename argument, or slot key. In 11.1 the original item remains the equipped item for equip and unequip behavior. 11.0 can fail to unequip overridden gear correctly. Registration affects equipment models as they are selected or rebuilt. [Author’s 11.1 changelog](https://www.nexusmods.com/oblivion/mods/43752?tab=description)

## 4. RaceSexMenu camera and poser

Any nonzero `[RaceMenuPoser] Enabled` activates three coupled engine behaviors (all three revert to vanilla when `Enabled=0`):

1. **Render-time camera reset omission (`0x005CE629` in `RaceSexMenu::DoIdle`):** Unconditionally skips the per-frame `RaceSexMenu::UpdateCamera(1.0, fHeadRotStart / 5.0)` call in `DoIdle`, even with zero keyboard/mouse input. Because `RaceSexMenu::Create` invokes `UpdateCamera(1.0, 0.0)` on the freshly rebuilt un-animated third-person skeleton right before `LoadDynamicIdle` ticks the standing idle stance, omitting `DoIdle`’s recurring `UpdateCamera` preserves Blockhead’s characteristic closer `ShowRaceMenu` face framing as well as any free-camera offset.
2. **Preview 3D refresh & camera reseed (`0x005C8D57` in `RaceSexMenu::UpdateLimits`):** Before reading `TESActorBase::GetSex`, refreshes the player’s third-person 3D via `Update3D` (temporarily toggling POV via `PlayerCharacter::SetFirstPerson(false)` / `SetFirstPerson(true)` at `0x0066C580` if currently in first person) and immediately calls `RaceSexMenu::UpdateCamera(1.0, fHeadRotStart / 5.0)` (`0x005C2BF0`, keeping vanilla `(0, 30, 0)` camera / `(11, 0, 0)` target head-bound offsets and chase-camera raycast intact).
3. **Direct camera-root input update (`0x0040D658` in `Main::Swap`):** While `RaceSexMenu` has focus and the console is closed (with no `EditingText` suppression on the name field), directly updates world scene graph child `0` (`pCamNode`) before `DrawWorld`. [Author’s camera controls](https://www.nexusmods.com/oblivion/mods/43752?tab=description)

| Input (DirectInput scan code) | Effect |
| --- | --- |
| `W` (`0x11`) or Up (`0xC8`) | `+1` along camera-root world `+Y` (column `1` of `R`), overridden by backward. |
| `S` (`0x1F`) or Down (`0xD0`) | `-1` along camera-root world `+Y` (column `1` of `R`), overriding forward. |
| `A` (`0x1E`) or Left (`0xCB`) | `-1` along camera-root world `+X` (column `0` of `R`), overriding right. |
| `D` (`0x20`) or Right (`0xCD`) | `+1` along camera-root world `+X` (column `0` of `R`), if left is absent. |
| `LShift` (`0x2A`) or `RShift` (`0x36`) + mouse `(dX, dY)` | Sets local rotation to `Rz((dX / 100) * RotationSpeed * 0.5) * R * Rx((dY / 100) * RotationSpeed * 0.5)` with no pitch clamp or Y negation. |
| `Tab` (`0x0F`) | Requests `pCamNode->Update(0.0, true)` with zero pose delta. |
| Left-click and drag on preview | Restores vanilla `RaceSexMenu::UpdateCamera` placement and aim through normal drag handling. |

Translation adds `MovementSpeed * (fwdCoeff * col1 + latCoeff * col0)` (units per input update, unnormalized diagonal, no frame-delta factor, computed from `R` before that update’s mouse rotation) to both local and world translation of `pCamNode`, and calls `pCamNode->Update(0.0, true)` whenever any bound key (`W/A/S/D/Arrows/Shift/Tab`) is active.

## 5. `Data\OBSE\Plugins\Blockhead.ini`

Blockhead generates the INI beside the DLL on first run. Edit it before starting the game to change startup settings. `Integer` switches use `0` for off and nonzero for on. `Float` is a decimal number. `String` values in the inventory section are replacement filenames including `.kf`. The empty default leaves the corresponding idle in use. [Author’s INI location and first-run behavior](https://www.nexusmods.com/oblivion/mods/43752?tab=posts)

| Section | Key | Type | Default | Effect |
| --- | --- | --- | --- | --- |
| `[RaceMenuPoser]` | `Enabled` | Integer | `1` | Enable free camera controls and the associated menu preview updates. |
| `[RaceMenuPoser]` | `MovementSpeed` | Float | `1.5` | Keyboard camera translation speed. |
| `[RaceMenuPoser]` | `RotationSpeed` | Float | `2.0` | Shift-mouse camera rotation speed. |
| `[InventoryIdleOverride]` | `Enabled` | Integer | `0` | Enable inventory preview idle replacements. |
| `[InventoryIdleOverride]` | `HandToHandIdle` | String | Empty | Unarmed inventory idle. |
| `[InventoryIdleOverride]` | `HandToHandTorchIdle` | String | Empty | Unarmed inventory idle with torch. |
| `[InventoryIdleOverride]` | `OneHandIdle` | String | Empty | One-handed weapon inventory idle. |
| `[InventoryIdleOverride]` | `OneHandTorchIdle` | String | Empty | One-handed weapon inventory idle with torch. |
| `[InventoryIdleOverride]` | `TwoHandIdle` | String | Empty | Two-handed weapon inventory idle. |
| `[InventoryIdleOverride]` | `StaffIdle` | String | Empty | Staff inventory idle. |
| `[InventoryIdleOverride]` | `BowIdle` | String | Empty | Bow inventory idle. |
| `[BodyOverride]` | `OverrideTexturePerNPC` | Integer | `1` | Enable PerNPC body `.dds` and `.egt` discovery. |
| `[BodyOverride]` | `OverrideTexturePerRace` | Integer | `1` | Enable PerRace body `.dds` discovery. |
| `[BodyOverride]` | `OverrideModelPerNPC` | Integer | `1` | Enable PerNPC body `.nif` discovery. |
| `[BodyOverride]` | `OverrideModelPerRace` | Integer | `1` | Enable PerRace body `.nif` and `.egt` discovery. |
| `[HeadOverride]` | `OverrideTexturePerNPC` | Integer | `1` | Enable PerNPC head texture discovery. |
| `[HeadOverride]` | `OverrideTexturePerRace` | Integer | `1` | Enable head texture gender variants and the unassigned-slot PerRace texture lookup. |
| `[HeadOverride]` | `OverrideModelPerNPC` | Integer | `1` | Enable PerNPC head model discovery. |
| `[HeadOverride]` | `OverrideModelPerRace` | Integer | `1` | Enable head model gender variants and the unassigned-slot PerRace model lookup. |
| `[HeadOverride]` | `GenderVariantHairModels` | Integer | `1` | Enable `-F.nif` and `-M.nif` hair variants. |
| `[HeadOverride]` | `GenderVariantHairTextures` | Integer | `1` | Enable `-F.dds` and `-M.dds` hair variants. |
| `[AnimationOverride]` | `OverridePerNPC` | Integer | `1` | Enable PerNPC special animations. |
| `[AnimationOverride]` | `OverridePerRace` | Integer | `1` | Enable PerRace special animations. |
| `[EquipmentOverride]` | `Enabled` | Integer | `1` | Enable equipment override handlers, registration and unregistration. |
| `[EquipmentOverride]` | `CheckOverrideSourceType` | Integer | `1` | Require the replacement equipment form to match the original form’s record type. |

## 6. `.obse` co-save and game transitions

`0x27F0` is Blockhead’s OBSE opcode base and would identify its plugin section in a co-save. Blockhead 11.0 and 11.1 write zero records and expect zero records. A co-save written with either release therefore has no Blockhead payload. Ordinary OBSE co-save data, including an `.esp`’s own saved string and array variables, is independent of the plugin’s override state. [Author’s override persistence documentation](https://www.nexusmods.com/oblivion/mods/43752?tab=description)

| State | Loading a save or starting a new game |
| --- | --- |
| Scripted body textures, meshes, and Body EGT paths | Cleared. Reapply the paths on the new session. |
| Scripted head textures and meshes | Cleared. Reapply the paths on the new session. |
| Scripted age texture prefixes | Cleared. Reapply the prefixes on the new session. |
| Special-animation opt-outs set by `ToggleAnimOverride` | Cleared. Both groups are again eligible according to the INI. Reapply opt-outs and refresh animation state as needed. |
| Equipment UDF registrations | Cleared. All old handler IDs cease to identify handlers. Re-register and retain the new IDs. The next-ID sequence continues if the same game process is still running. |
| PerNPC and PerRace assets, hair variants, inventory idles, INI values | Apply from the installed assets and configuration. They have no saved override entries. |
| FaceGen age modified by `SetFaceGenAge` | Changes the game’s NPC FaceGen data. Blockhead supplies no co-save field to preserve or restore its value. |

The reset behavior runs specifically on OBSE’s `LoadGame` and `NewGame` serialization callbacks (not `PreLoadGame` or `ExitToMainMenu`), whether or not a Blockhead section or `.obse` file exists. Script mods that want durable choices must save their own state and reapply it after the load or new-game reset. Reload the affected 3D or animation state when immediate visual changes are needed. [Equipment handler behavior observed across load and new game](https://forums.nexusmods.com/topic/13512688-blockhead-newbie-help/)

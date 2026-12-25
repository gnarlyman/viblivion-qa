# MenuQue v16b public compatibility specification

## 1. Plugin identity and installation

| Path from the Oblivion installation directory | Role and xOBSE metadata |
|---|---|
| Data\OBSE\Plugins\MenuQue.dll | The active xOBSE plugin. PluginInfo format version 2, name OBSE_Kyoma_MenuQue, plugin version 0x10 (16 decimal). The release suffix b is absent from the integer returned by GetPluginVersion. |
| Data\OBSE\Plugins\OBSE_Kyoma_MenuQue.dll | Upgrade stub shipped under the former filename. Its query fills format version 2, name OBSE_Kyoma_MenuQue_OLD and version 0x00 (0 decimal), then declines registration. It has no installed-plugin entry or GetPluginVersion value of its own. |
| Data\OBSE\Plugins\MenuQue\Submodule.Game.dll | Game implementation selected by the loader. It uses the loader's plugin registration. |
| Data\OBSE\Plugins\MenuQue\Submodule.CS.dll | Construction Set implementation selected by the loader. It uses the loader's plugin registration and provides the same command metadata for compilation. |

The loader requires OBSE 0020 or later (0x14). It accepts game version 1.2.0416 (0x010201A0) and editor version 1.2 (0x01020000) by exact version comparison in their respective hosts. Game loading also requires the serialization interface at version 1 or later and the array and script interfaces. Missing or failed initialization of the selected submodule fails plugin loading. The release author documents the installation identity and split. [MenuQue release and change history](https://www.nexusmods.com/oblivion/mods/32200?file_id=1000003136)

| Other path from the installation directory | Observable use |
|---|---|
| Data\OBSE\Plugins\MenuQue.ini | Game and editor feature configuration. |
| Data\OBSE\Plugins\MenuQue\Settings.ini | Loader log rules. |
| Data\OBSE\Plugins\MenuQue\Game.log | Game log. |
| Data\OBSE\Plugins\MenuQue\CS.log | Editor log. |
| Data\Menus\prefabs\ | Relative file lookup for prefab injection and game XML includes. |
| Data\Menus\Strings\*.xml | Extra global UI strings and named string sections. |
| Data\Fonts\Extra\*.fnt | Default extra font search. |
| Data\Menus\Training_Menu.xml | XML opened by ShowTrainingMenu. |
| Data\Menus\Generic\ | Directory used by ShowGenericMenu for standalone GenericMenu layouts. |

An explicit file existence check for the old DLL can succeed with the compatibility stub installed. Use the registered plugin name for plugin checks.

## 2. INI configuration

The game and editor resolve MenuQue.ini relative to the host executable directory and write defaults plus descriptions when the file cannot be opened for read. Values are read using Windows profile conventions with a 512-byte value buffer, including its terminator. Omitted keys use the defaults below. Bool uses decimal conversion and treats any nonzero result as true. Integer values use signed decimal conversion. Strings use the profile result as text.

| Section | Key | Type | Default | Effect |
|---|---|---|---|---|
| UI:General | bFixMessageDuration | bool | 1 | Enables per-message duration and the two related duration settings. |
| UI:General | iDefaultMessageDuration | int | 3 | Default UI message duration in seconds. Applies with the message fix enabled. |
| UI:General | iMaxMessageDuration | int | 10 | Upper limit on a queued UI message duration in seconds. Applies with the message fix enabled. |
| UI:General | iActiveEffectLimit | int | 8 | Sets the HUD active effect icon limit. |
| UI:General | bFixTextureCaseSensitivity | bool | 1 | Uses case-insensitive matching at UI texture path checks. |
| UI:Stats | bFixFactionRankText | bool | 1 | Substitutes the configured text for unnamed faction ranks and the missing next rank. |
| UI:Stats | sFactionRankText | string | None | Replacement faction rank text with the rank fix enabled. |
| UI:Controls | bExtendKeyConfig | bool | 1 | Exposes configuration of the eight standard quickkeys and changes which keys may be bound. |
| UI:Fonts | bAllowExtraFonts | bool | 1 | Enables the extended font slots, extra-font discovery and named font entities. |
| UI:Fonts | sExtraFontDirectory | string | Data\Fonts\Extra | Changes the directory scanned for extra fonts. |
| XSkills | bEnabled | bool | 1 | Enables custom skill creation and loading, and the game and editor integration. |
| XSkills | bUseSerialization | bool | 1 | Enables writing and restoring player custom-skill experience and advances in the OBSE cosave. |
| XSkills | bTryPatchUI | bool | 1 | Enables adaptation of the StatsMenu skill list where its XML needs changes to scroll beyond the standard 21 skills. |
| XSkills | bOverrideCommands | bool | 1 | Enables replacement execution behavior for supported existing OBSE commands. |
| XSkills | bUseEditorIDs | bool | 0 | Enables extra skill editor IDs in the game using Runtime EditorIDs when available or MenuQue support. Mainly used for diagnostics. |

Settings.ini is a log-rule file. Its distributed sections are [Game.Log], [CS.Log], and [CSEConsole.Log], each containing the rule Block DV "". The loader selects Game.Log or CS.Log. Rules use Print or Block, a channel mask from FEWMVD (A selects all), and a quoted, case-insensitive ECMAScript regular expression searched within the source text. The last matching rule decides whether a line is printed. The empty expression applies to every source. The output suppresses channel, source and timestamp prefixes.

## 3. xOBSE opcode and signature reference

The game and editor use the same three opcode ranges. SetOpcodeBase takes 0x25D0, 0x26B0 and 0x27B0. There are 31, 32 and 27 registrations respectively. The entire intervals 0x25EF–0x26AF and 0x26D0–0x27AF are outside MenuQue's registrations, including any framework padding or registrations owned by other plugins. There are no holes within the three blocks. 0x27CA is the last registration. The four additional definitions for an active-tile trait check, resetting local-map exploration, mouse position within text, and string-to-actor-value conversion do not register opcodes.

Each entry is **zero-based index, label, parameter type / isOptional**. A dash is an empty alias or an empty parameter list. F expands to index 0, label format string, String/0, and every index 1 through 20, label variable, Float/1. The format arguments are consumed according to xOBSE's formatting rules. Parameter type names below are the suffixes of the public kParamType_ names, with the exact IDs in hex and decimal. The return types are xOBSE Default (0, numeric), Form (1), String (2) and Array (3).

| xOBSE parameter type | Hex | Decimal |
|---|---:|---:|
| kParamType_String | 0x00 | 0 |
| kParamType_Integer | 0x01 | 1 |
| kParamType_Float | 0x02 | 2 |
| kParamType_InventoryObject | 0x03 | 3 |
| kParamType_Axis | 0x08 | 8 |
| kParamType_MagicItem | 0x0B | 11 |
| kParamType_Quest | 0x0E | 14 |
| kParamType_WorldSpace | 0x1B | 27 |
| kParamType_NPC | 0x23 | 35 |

| Opcode | longName | shortName | needsParent | Return | ParamInfo |
|---|---|---|---:|---|---|
| 0x25D0 | `mqSetMessageBoxSource` | — | 0 | Default | 0 `quest` Quest/1 |
| 0x25D1 | `mqGetSelectedClass` | — | 0 | Form | — |
| 0x25D2 | `mqGetHighlightedClass` | — | 0 | Form | — |
| 0x25D3 | `Kyoma_Test` | — | 0 | Default | 0 `arg1` Integer/1, 1 `arg2` Float/1, 2 `arg3` Float/1, 3 `arg4` Float/1, 4 `arg5` Float/1, 5 `arg6` Float/1, 6 `arg7` Float/1 |
| 0x25D4 | `mqGetEnchMenuBaseItem` | — | 0 | Form | — |
| 0x25D5 | `mqGetMapMarkers` | — | 0 | Array | 0 `int` Integer/1, 1 `int` Integer/1 |
| 0x25D6 | `mqGetMenuChildFloatValue` | — | 0 | Default | F (0–20), 21 `int` Integer/0, 22 `int` Integer/0, 23 `int` Integer/1 |
| 0x25D7 | `mqGetMenuChildStringValue` | — | 0 | String | F (0–20), 21 `int` Integer/0, 22 `int` Integer/0, 23 `int` Integer/1 |
| 0x25D8 | `mqSetMenuChildFloatValue` | — | 0 | Default | F (0–20), 21 `int` Integer/0, 22 `int` Integer/0, 23 `float` Float/0, 24 `int` Integer/1 |
| 0x25D9 | `mqSetMenuChildStringValue` | — | 0 | Default | F (0–20), 21 `int` Integer/0, 22 `int` Integer/0, 23 `int` Integer/1 |
| 0x25DA | `mqGetMenuChildHasTrait` | — | 0 | Default | F (0–20), 21 `int` Integer/0, 22 `int` Integer/0, 23 `int` Integer/1 |
| 0x25DB | `mqGetMenuChildName` | — | 0 | String | F (0–20), 21 `int` Integer/0, 22 `int` Integer/0, 23 `int` Integer/1 |
| 0x25DC | `mqGetMenuChildCount` | — | 0 | Default | F (0–20), 21 `int` Integer/0 |
| 0x25DD | `mqCreateMenuFloatValue` | — | 0 | Default | F (0–20), 21 `int` Integer/0, 22 `float` Float/1 |
| 0x25DE | `mqCreateMenuStringValue` | — | 0 | Default | F (0–20), 21 `int` Integer/0 |
| 0x25DF | `mqGetMenuActiveFloatValue` | — | 0 | Default | F (0–20), 21 `int` Integer/0 |
| 0x25E0 | `mqGetMenuActiveStringValue` | — | 0 | String | F (0–20), 21 `int` Integer/0 |
| 0x25E1 | `mqSetMenuActiveFloatValue` | — | 0 | Default | F (0–20), 21 `int` Integer/0, 22 `float` Float/0 |
| 0x25E2 | `mqSetMenuActiveStringValue` | — | 0 | Default | F (0–20), 21 `int` Integer/0 |
| 0x25E3 | `mqGetMenuActiveChildIndex` | — | 0 | Default | 0 `int` Integer/1, 1 `int` Integer/1 |
| 0x25E4 | `InsertXML` | `mqInsertXML` | 0 | Default | F (0–20), 21 `int` Integer/0, 22 `int` Integer/1, 23 `int` Integer/1 |
| 0x25E5 | `mqGetCurrentQuests` | — | 0 | Array | 0 `int` Integer/1 |
| 0x25E6 | `mqGetCompletedQuests` | — | 0 | Array | — |
| 0x25E7 | `mqGetActiveQuest` | — | 0 | Form | — |
| 0x25E8 | `mqSetActiveQuest` | — | 0 | Default | 0 `quest` Quest/0 |
| 0x25E9 | `mqGetQuestCompleted` | — | 0 | Default | 0 `quest` Quest/0 |
| 0x25EA | `mqUncompleteQuest` | — | 0 | Default | 0 `quest` Quest/0 |
| 0x25EB | `mqGetActiveQuestTargets` | — | 0 | Array | — |
| 0x25EC | `InsertXMLTemplate` | — | 0 | Default | F (0–20), 21 `int` Integer/0, 22 `int` Integer/1, 23 `int` Integer/1 |
| 0x25ED | `mqGetMenuGlobalStringValue` | — | 0 | String | F (0–20), 21 `int` Integer/1 |
| 0x25EE | `mqSetMenuGlobalStringValue` | — | 0 | Default | F (0–20), 21 `int` Integer/1 |
| 0x26B0 | `mqSetMenuGlobalFloatValue` | — | 0 | Default | F (0–20), 21 `int` Integer/1, 22 `float` Float/1 |
| 0x26B1 | `mqGetMenuGlobalFloatValue` | — | 0 | Default | F (0–20), 21 `int` Integer/1 |
| 0x26B2 | `ShowGenericMenu` | — | 0 | Default | 0 `filePath` String/0, 1 `closingID` Integer/1 |
| 0x26B3 | `ShowMagicPopupMenu` | — | 0 | Default | 0 `int` Integer/0 |
| 0x26B4 | `ShowTrainingMenu` | — | 0 | Default | 0 `skill` Integer/0, 1 `level` Integer/0, 2 `cost` Integer/1 |
| 0x26B5 | `GetGenericButtonPressed` | — | 0 | Default | — |
| 0x26B6 | `SetMenuEventHandler` | — | 0 | Default | 0 `eventID` String/0, 1 `script` MagicItem/0, 2 `menuType` Integer/0, 3 `param1` Integer/1, 4 `param2` Integer/1 |
| 0x26B7 | `RemoveMenuEventHandler` | — | 0 | Default | 0 `eventID` String/0, 1 `script` MagicItem/0, 2 `menuType` Integer/0, 3 `param1` Integer/1, 4 `param2` Integer/1 |
| 0x26B8 | `GetMenuEventType` | — | 0 | String | — |
| 0x26B9 | `GetFontLoaded` | — | 0 | Default | F (0–20) |
| 0x26BA | `UpdateLocalMap` | — | 0 | Default | F (0–20), 21 `int` Integer/0, 22 `int` Integer/1 |
| 0x26BB | `GetLocalMapSeen` | — | 0 | Default | 0 `float` Float/1, 1 `float` Float/1, 2 `float` Float/1 |
| 0x26BC | `GetWorldMapData` | — | 0 | Array | 0 `worldspace` WorldSpace/1, 1 `bMustRetnMap` Integer/1 |
| 0x26BD | `IsTextEditInUse` | — | 0 | Default | 0 `int` Integer/0 |
| 0x26BE | `GetMousePos` | — | 0 | Default | 0 `axis` Axis/0, 1 `int` Integer/1 |
| 0x26BF | `SetWorldMapData` | — | 0 | Default | 0 `arrayID` Integer/0, 1 `worldspace` WorldSpace/1 |
| 0x26C0 | `GetWorldMapDoor` | — | 0 | Form | 0 `bUseFinal` Integer/1, 1 `worldspace` WorldSpace/1 |
| 0x26C1 | `GetTextEditString` | — | 0 | String | — |
| 0x26C2 | `ShowTextEditMenu` | — | 0 | Default | F (0–20) |
| 0x26C3 | `SetTextEditString` | — | 0 | Default | F (0–20), 21 `int` Integer/1 |
| 0x26C4 | `tile_GetFloat` | — | 0 | Default | F (0–20), 21 `menuType` Integer/0 |
| 0x26C5 | `tile_GetString` | — | 0 | String | F (0–20), 21 `menuType` Integer/0 |
| 0x26C6 | `tile_HasTrait` | — | 0 | Default | F (0–20), 21 `menuType` Integer/0 |
| 0x26C7 | `GetLoadedFonts` | — | 0 | Array | 0 `int` Integer/1 |
| 0x26C8 | `tile_SetFloat` | — | 0 | Default | F (0–20), 21 `menuType` Integer/0, 22 `newFloat` Float/1, 23 `canCreateNew` Integer/1 |
| 0x26C9 | `tile_SetString` | — | 0 | Default | F (0–20), 21 `menuType` Integer/0, 22 `canCreateNew` Integer/1 |
| 0x26CA | `tile_FadeFloat` | — | 0 | Default | F (0–20), 21 `menuType` Integer/0, 22 `startFloat` Float/0, 23 `endFloat` Float/0, 24 `speedFloat` Float/0, 25 `fadeFlags` Integer/0 |
| 0x26CB | `tile_GetInfo` | — | 0 | Default | F (0–20), 21 `menuType` Integer/0, 22 `whichInfo` Integer/0 |
| 0x26CC | `tile_GetName` | — | 0 | String | F (0–20), 21 `menuType` Integer/0, 22 `whichInfo` Integer/0 |
| 0x26CD | `GetTextEditBox` | — | 0 | String | — |
| 0x26CE | `GetMouseImage` | — | 0 | String | — |
| 0x26CF | `SetMouseImage` | — | 0 | Default | F (0–20) |
| 0x27B0 | `GetSkillCode` | — | 0 | Default | 0 `avToken` InventoryObject/0 |
| 0x27B1 | `IncrementPlayerSkillUseF` | — | 0 | Default | 0 `avToken` InventoryObject/0, 1 `index` Integer/1, 2 `howManyTimes` Float/1 |
| 0x27B2 | `TriggerPlayerSkillUseF` | — | 0 | Default | 0 `avToken` InventoryObject/0, 1 `index` Integer/1, 2 `howManyTimes` Float/1 |
| 0x27B3 | `ModPlayerSkillExpF` | — | 0 | Default | 0 `avToken` InventoryObject/0, 1 `amount` Float/0 |
| 0x27B4 | `GetPlayerSkillUseF` | — | 0 | Default | 0 `avToken` InventoryObject/0 |
| 0x27B5 | `GetPlayerSkillAdvancesF` | — | 0 | Default | 0 `avToken` InventoryObject/0 |
| 0x27B6 | `SetPlayerSkillAdvancesF` | — | 0 | Default | 0 `avToken` InventoryObject/0, 1 `advances` Integer/0 |
| 0x27B7 | `GetRequiredSkillExpF` | — | 0 | Default | 0 `avToken` InventoryObject/0 |
| 0x27B8 | `GetSkillUseIncrementF` | — | 0 | Default | 0 `avToken` InventoryObject/0, 1 `index` Integer/1 |
| 0x27B9 | `SetSkillUseIncrementF` | — | 0 | Default | 0 `nuVal` Float/0, 1 `avToken` InventoryObject/0, 2 `index` Integer/1 |
| 0x27BA | `GetSkillGoverningAttributeF` | — | 0 | Default | 0 `avToken` InventoryObject/0 |
| 0x27BB | `SetSkillGoverningAttributeF` | — | 0 | Default | 0 `avToken` InventoryObject/0, 1 `attribute` Integer/0 |
| 0x27BC | `GetSkillSpecializationF` | — | 0 | Default | 0 `avToken` InventoryObject/0 |
| 0x27BD | `SetSkillSpecializationF` | — | 0 | Default | 0 `avToken` InventoryObject/0, 1 `specialization` Integer/0 |
| 0x27BE | `GetAllSkills` | — | 0 | Array | — |
| 0x27BF | `ShowLevelUpMenu` | — | 0 | Default | — |
| 0x27C0 | `SetTrainerSkillC` | — | 0 | Default | 0 `skill` Integer/0, 1 `npc` NPC/1 |
| 0x27C1 | `GetRequiredSkillExpC` | — | 0 | Default | 0 `int` Integer/0 |
| 0x27C2 | `GetSkillSpecializationC` | — | 0 | Default | 0 `int` Integer/0 |
| 0x27C3 | `SetSkillSpecializationC` | — | 0 | Default | 0 `int` Integer/0, 1 `int` Integer/0 |
| 0x27C4 | `GetTrainingMenuSkill` | — | 0 | Default | — |
| 0x27C5 | `GetTrainingMenuLevel` | — | 0 | Default | — |
| 0x27C6 | `GetTrainingMenuCost` | — | 0 | Default | — |
| 0x27C7 | `GetSkillForm` | — | 0 | Form | 0 `int` Integer/0 |
| 0x27C8 | `GetAVSkillMasteryLevelC` | — | 1 | Default | 0 `int` Integer/0 |
| 0x27C9 | `GetAVSkillMasteryLevelF` | — | 1 | Default | 0 `avToken` InventoryObject/0 |
| 0x27CA | `tile_GetVar` | — | 0 | Default | F (0–20), 21 `menuType` Integer/0 |



### 3.1 Shared path and value rules

- Menu roots use numeric menu type IDs. A component path starts below the selected root and omits the root tile's name. An empty path or a path of separators refers to the root where the command permits it. A tile walk accepts slash and backslash, ignores repeated separators, and matches child names case-insensitively. Plain names pick the first match in engine child-list order. A segment starting with three dots ascends to the parent, unless the segment contains a number sign and is parsed as an indexed segment. A missing segment terminates the lookup.
- In the tile walk, name#N selects the Nth sibling with the given name and #N selects the Nth child without a name filter. N is signed decimal and one-based. Positive N walks the list from its tail toward its head, the XML order for static siblings. Negative N counts from the opposite end. Zero and out-of-range indexes fail. This indexes the live tree and includes hidden children. The older trait lookup applies plain case-insensitive child matching for the intermediate components and resolves the last component as a trait.
- The tile_ commands use root selector 1 for the global strings tile and 2 for the active tile, with a fallback to the alternate active tile. Selectors 1001–1051 use the named menu type's current root. Selector 1006 can use the HUD reticle root if the menu lookup fails. Selectors starting at 1100 are live handles obtained from tile_GetVar or InsertXMLTemplate. Other selectors have no root. Handles are stable while the tile exists, invalidated on destruction, and available for reuse. They cannot be saved as permanent identities.
- For the six tile_ trait commands, the last segment names a trait and the preceding path selects its tile. A bare trait name targets the chosen root. A path ending with a separator can represent an empty final trait and is unsuitable for trait lookup. tile_GetInfo, tile_GetName and tile_GetVar take tile paths. A full generated path uses backslashes, omits ancestor TileMenu names, and preserves tile-name spelling. It does not encode duplicate-name indexes.
- A formatted compound string normally separates fields with a vertical bar. A console temporary script in console menu mode uses the at sign. Splitters skip empty fields between delimiters. They provide no field-quoting or escaping layer beyond xOBSE formatting. Commands that parse a replacement string use the next field. Delimiters embedded in data can split it.
- A numeric trait reader requires a numeric value. A string trait reader excludes numeric values and treats the engine's marked empty-string placeholder as empty. Trait existence is independent of its value or type. Unless a command documents a different result, an unresolved numeric operation yields zero, a string getter yields an empty string, and a form getter yields null. An empty array or string map is an assigned xOBSE container distinct from an unassigned result.

### 3.2 Block 0x25D0–0x25EE

| Opcode | Observable behavior |
|---|---|
| 0x25D0 | Associates the current message-box result with the script attached to the supplied quest. If omitted, uses the script on the calling reference's base form, provided the reference is eligible and has a script. Success returns 1. Failed extraction or missing script returns 0. |
| 0x25D1 | Executes the installed xOBSE GetClassMenuSelectedClass command with the same invocation. Returns the ClassMenu selection or its null form result. |
| 0x25D2 | Executes GetClassMenuHighlightedClass. Returns the form highlighted in ClassMenu or its null form result. |
| 0x25D3 | Test placeholder. Accepts the registered signature and performs no script-visible operation or explicit result assignment. |
| 0x25D4 | Executes GetEnchMenuBaseItem. Returns the base enchantment item selected in EnchantmentMenu or null. |
| 0x25D5 | Executes xOBSE GetMapMarkers. Returns an array of map-marker references. Filter 0 selects visible fast-travel-enabled markers, 1 (default) selects visible markers, and 2 includes hidden and disabled markers. Filters 0 and 1 exclude disabled markers. Marker type 0 (default) accepts all types, otherwise requires the type supplied. The result reverses MapMenu's internal marker traversal order. Failed extraction or an unknown filter yields an empty array on the current xOBSE host. [xOBSE project](https://github.com/llde/xOBSE) |
| 0x25D6 | Reads the matching child's numeric trait. Uses the legacy child selector below. |
| 0x25D7 | Reads the matching child's string trait. Uses the legacy child selector below. |
| 0x25D8 | Writes the supplied float to the matching child's existing trait. The result is zero even when the write succeeds. |
| 0x25D9 | Parses the replacement as the second formatted field and requires that field. Writes it to the matching child's existing trait. Result zero. |
| 0x25DA | Returns 1 if the matching child has the requested trait, otherwise 0. |
| 0x25DB | Returns the matching child's name. Use a child selector without the trait suffix. |
| 0x25DC | Counts matching immediate children of the chosen parent. No ordinal argument. Use a child selector without the trait suffix. |
| 0x25DD | Creates an absent, already registered trait on the target tile. The formatted field consists of component path, number sign, trait name. The optional float after the menu ID is extracted but not applied to the newly created trait. Returns 1 on creation, with no explicit assignment on failure. |
| 0x25DE | Creates an absent, already registered trait using the same component and trait syntax, plus a required second formatted field. The retail command requires the field and does not use its contents to initialize the trait. Returns 1 on creation, with no explicit assignment on failure. |
| 0x25DF | Reads the numeric trait relative to the active or alternate active tile. The required menu argument is parsed and the current active tile supplies the root. |
| 0x25E0 | Reads the string trait using the active-tile root. |
| 0x25E1 | Sets an existing numeric trait using the active-tile root. Result zero. |
| 0x25E2 | Sets an existing string trait using the active-tile root. Requires the replacement as the second formatted field. Result zero. |
| 0x25E3 | Returns the active tile's zero-based ordinal among its siblings. First optional integer 0 counts same-name tiles only, nonzero counts all. Second optional integer 0 walks from tail to head, nonzero reverses. Missing active tile or parent yields 0. |
| 0x25E4 | Parses a prefab or inline XML into a selected tile. Takes the input first and the optional component second. See section 4.1 for the complete insertion rules. |
| 0x25E5 | Returns quest forms in loaded quest order. Filter 0 selects running quests, 1 running quests with at least one log entry flagged as text, 2 (default) running quests with a text entry at a completed stage, 3 running quests with no text entries, 4 completed quests, and 5 all quests. An unmatched filter gives an empty array. |
| 0x25E6 | Executes xOBSE GetCompletedQuests and returns its array of completed quests. |
| 0x25E7 | Executes xOBSE GetActiveQuest and returns the current active quest or null. |
| 0x25E8 | Executes xOBSE SetActiveQuest with the supplied quest, changing the active quest used for the journal and compass. The current xOBSE command assigns the supplied quest if argument extraction succeeds and a player exists, without writing a success value. The game can require a known journal entry for it to appear in the quest UI. [xOBSE project](https://github.com/llde/xOBSE) |
| 0x25E9 | Executes xOBSE IsQuestComplete with the supplied quest. Returns the quest's completed state. |
| 0x25EA | Executes xOBSE UncompleteQuest with the supplied quest, clearing completion. Current xOBSE returns 1 when extraction finds a non-null quest, and 0 otherwise. [xOBSE project](https://github.com/llde/xOBSE) |
| 0x25EB | Returns a packed array of string maps for current quest compass targets. Each map has Target (reference form) and can have Door (reference form). The list terminates at an empty entry. The lack of an active quest or usable targets yields an empty array. |
| 0x25EC | Instantiates a named template and returns the new tile's handle. See section 4.1. |
| 0x25ED | Reads an existing global string trait using the global-root rule below. |
| 0x25EE | Sets an existing global string trait, with the replacement as the second formatted field. Result zero. |

The legacy child selector comprises a parent component, a number sign, the child name filter, and for value operations a backslash followed by the trait path below the selected child. For example, a parent called pane, followed by ##, selects all immediate children. A filter starting with a second number sign accepts any child name. Index 0 selects the first match from the tail. The last optional integer reverses the walk when nonzero. Unlike the tile_ index suffix, the child index is a separate integer and the leading number sign marks the parent/filter boundary. It is required even for the count command. No implicit search walks over deeper descendants.

The legacy global-root rule selects the strings root for any omitted or supplied menu selector other than 1006. Selector 1006 uses the HUD reticle root. Active-tile and global mutations apply to the existing trait only. Commands delegated to xOBSE look up the underlying command by name. If that command is unavailable they perform no explicit result assignment. [OBSE command documentation](https://obse.silverlock.org/obse_command_doc.html)

### 3.3 Block 0x26B0–0x26CF

| Opcode | Observable behavior |
|---|---|
| 0x26B0 | Sets an existing global numeric trait. Optional selector defaults to 0 and the optional float to 0. Uses the global-root rule. Result zero. |
| 0x26B1 | Returns an existing numeric trait from the global-root selection. |
| 0x26B2 | Opens GenericMenu using the supplied XML path. On success returns 1 and associates the optional closing ID (default 0) with this menu instance. The engine handles loading and opening. See section 6 for click behavior. |
| 0x26B3 | Controls MagicPopupMenu (1024). A nonnegative action creates the menu if necessary. Zero requests the transition to hidden if it is not already hidden, and a positive value requests the transition to shown if not already shown. A negative action closes an existing instance. Returns 1 when the menu is present for the requested action. |
| 0x26B4 | Opens TrainingMenu (1028). Uses the specified skill and trainer level, or the calling actor's service skill and level if it offers training. Cost defaults to −1, which computes the cost from player base skill multiplied by fTrainingCostMult. A missing skill or failure to load the training XML leaves the menu unopened. Returns 1 on setup. See section 7. |
| 0x26B5 | Returns the most recent GenericMenu click ID once per calling script. A new click clears the scripts that have consumed the previous ID. No recorded click or a repeated read yields −1. |
| 0x26B6 | Registers a MenuQue menu UDF with the filters specified in section 6. Returns 1 on acceptance, including equivalent duplicate registration, and 0 on rejection. |
| 0x26B7 | Requests callback removal. Uses the same event, script, menu and first optional integer as registration, with the second optional integer ignored for matching. See the retail removal behavior in section 6. |
| 0x26B8 | Returns the current MenuQue callback name, or the empty string outside dispatch. |
| 0x26B9 | Resolves a font filename stem to a loaded numeric slot. Case-insensitive, with the stem compared against the full argument as supplied. Leave off the .fnt suffix and directories. Returns 0 for no match. Section 5 gives the slot rules. |
| 0x26BA | Resolves the specified menu and target tile. Requires a TileRect and a MapMenu instance. Renders the local map into the target at a centered 3 by 3 exterior-cell grid. Optional fog argument −1 uses the current setting, 0 disables fog for this render and other values enable it. Restores the map's normal tile, grid and fog state afterward. Applies target alpha as the integer-truncated percentage divided by 100. A truncated zero gives full opacity and negative integer percentages are interpreted as unsigned for conversion. Returns 1 if rendering was performed. |
| 0x26BB | Returns Oblivion's numeric local-map exploration state for the given three optional position coordinates, each defaulting to zero. When called on a reference with a parent cell, uses the reference's position in the cell coordinate context. This is an exploration-state number, commonly 1 through 4, rather than a Boolean visibility flag. |
| 0x26BC | Returns a string map for a worldspace. Omitted worldspace means current worldspace. Follows parent worldspaces to the root. With the second argument nonzero, an empty map path can select the worldspace currently displayed by MapMenu if available. With map dimensions available, includes Width and Height (unsigned 32-bit pixels), NW Cell X, NW Cell Y, SE Cell X, SE Cell Y (signed cell coordinates), and Worldspace (form). Includes Image (string) if a nonempty path is available. An unresolved map yields an empty string map. |
| 0x26BD | Returns 1 when the requested menu exists and the game resolves an edit box in the current UI, otherwise 0. The edit box lookup follows section 7. A live edit box can belong to another menu. |
| 0x26BE | Reads the X or Y mouse coordinate in menu mode. Unit argument 0 yields a screen fraction, 1 (default) yields screen pixels, 2 yields normalized UI units. Invalid axis/mode or unavailable menu mode yields −1. |
| 0x26BF | Updates data for the supplied or current worldspace's root. Takes a nonempty xOBSE array ID and reads the keys Width, Height, NW Cell X/Y, SE Cell X/Y and Image. Numeric keys missing or of the wrong type give zero. The cell coordinates are stored as signed 16-bit and dimensions as 32-bit values. The Image lookup writes the string, which can be empty. With MapMenu present it invalidates the cached worldspace and refreshes the map even when the supplied array is invalid for an otherwise resolved worldspace. Returns 1 for a nonempty accepted array and 0 otherwise. |
| 0x26C0 | Returns the door reference selected by the engine's world-map route search, or null. Without a worldspace, uses MapMenu's displayed worldspace, refreshing its context if necessary. Bits 1–3 of the first optional integer temporarily set three path-search switches. Bit 0 is the route search's final-destination option. A reference call first searches toward that reference with the final option enabled, then retries with the unrestricted endpoint and the explicit bit-0 option. Without a calling reference the unrestricted route is used and accepted for a child worldspace or an exterior-like interior, or for an interior with bit 0 clear. Restores the route switches before returning. |
| 0x26C1 | Returns the current or most recent text edit string, without the display caret. |
| 0x26C2 | Opens TextEditMenu, closing an existing instance of that menu first. Formatted field 1 is the prompt and field 2 is initial text. Successful invocation returns 1. The game handles edit completion and persistence of the most recent text. |
| 0x26C3 | Replaces the text of the selected edit box and positions the caret at the end. The optional integer is parsed, but the retail path sets the caret from the new text length. Returns 1 on success. |
| 0x26C4 | Returns a numeric trait from the tile_ root and trait path. |
| 0x26C5 | Returns a string trait from the tile_ root and trait path. |
| 0x26C6 | Returns 1 if the selected tile already has the named trait, otherwise 0. |
| 0x26C7 | Returns a string map of filename stems to font IDs. Filter 0 returns all slots with loaded font names, 1 returns base slots 1–5 and 2 returns extra slots. See section 5. |
| 0x26C8 | Writes the new float (default 0) to the selected trait. Optional creation flag defaults to 0. Nonzero permits creating a valid trait, including a dynamically named underscore trait. Returns 1 on write. |
| 0x26C9 | Writes the second formatted field as the selected trait's string. Uses the same creation flag and success convention as tile_SetFloat. |
| 0x26CA | Starts or cancels a gradual numeric trait update. Speed is the duration in seconds. With speed 0, remove an existing fade and return 1, or return −1 if there is no fade. Negative speed first forces the current numeric value to end minus 1, cancels the old fade, then starts a fade using the absolute duration. Positive speed requests a fade as-is. Returns 1 if the fade exists afterward and −1 otherwise. Invalid tile or trait yields 0. Fade flags 0 use normal timing. Only the low byte affects time evaluation. The retail timer applies its frame-time adjustment for 0. For a nonzero mode it omits that adjustment when the console is open, or when the mode is greater than 1 and the game reports menu mode. The relationship between that adjustment and the host's timer clock requires a game-side timing check. |
| 0x26CB | Selector 0 counts immediate children, optionally filtered by name in the second formatted field. For a nonzero selector, the retail path switches its comparison target to the tile's parent before traversing that parent's children. For 1 or −1 it counts children whose names match the parent name, and for other nonzero values it counts all children. Positive starts at tail and negative at head. Since a parent is ordinarily absent from its own child list, the walk runs to exhaustion in a normal tree. Unresolved input is rejected before counting and the initial result is 0. The documented intent is an index operation, with the absolute selector choosing which names to count. A nonzero selector on a parentless tile has no verified safe retail result. |
| 0x26CC | Returns the tile's plain name if the final integer is 0 and its menu-relative path otherwise. |
| 0x26CD | Returns the menu-relative component path of the current edit box's tile when it can be located. |
| 0x26CE | Returns the filename currently used by the mouse cursor. |
| 0x26CF | Uses the formatted filename to change the cursor image through the engine's UI texture handling. No explicit success value is assigned by the retail command. |

For GetMousePos, let W and H denote the normalized UI screen width and height, and let x and y be the engine's center-origin cursor position with positive y upward. X fraction is one half plus (x + 2) divided by W. Y fraction is one half minus (y − 1) divided by H. Mode 1 multiplies by the corresponding physical screen dimension and mode 2 multiplies by the normalized dimension. The normalized coordinate system has height 960 and width 960 times the screen aspect ratio. There is no additional clamping in the coordinate conversion.



### 3.4 Block 0x27B0–0x27CA

A skill number can identify a standard skill by actor-value code 12–32. Extra skills use their registered actor-value form ID or the assigned short code where the command takes a code. The F commands resolve the form argument to a skill form's actor value or an AddActorValues token. The runtime token check recognizes the actor-value global/token form type with both token flags present, and uses its form ID. A missing, incompatible or unmapped argument fails resolution. The formal argument type remains InventoryObject.

| Opcode | Observable behavior |
|---|---|
| 0x27B0 | Converts the supplied token or skill form to its skill code. Returns −1 on failure. |
| 0x27B1 | Calls the normal player skill-use experience path for the skill with action index 0 and use count 1 by default. Returns updated experience if that skill has experience storage, or 0. |
| 0x27B2 | Triggers skill use for a tracked skill. Defaults to action index 0 and count 1. A positive count uses the normal player skill experience path. A negative count applies the signed amount based on the selected action's use increment. Zero leaves progress unchanged. Returns current experience when available. |
| 0x27B3 | Adds the signed amount to the skill's player experience. Returns resulting within-level experience where available. See the skill progression contract in section 7. |
| 0x27B4 | Returns the skill's current player experience, or 0 without experience storage. |
| 0x27B5 | Returns the skill's player advances as an unsigned count, or 0 without advances storage. |
| 0x27B6 | Sets advances to the supplied integer if nonnegative and the skill has advances storage. Result zero. |
| 0x27B7 | Returns the experience required to advance. Invalid skill or unavailable skill entry yields −1. An entry with no stored threshold returns 1. |
| 0x27B8 | Reads the skill form's second use increment when index is 1, and its first otherwise. Omitted index is 0. Returns 0 on failure. |
| 0x27B9 | Writes the supplied float to the skill form's second use increment when index is 1, and its first otherwise. Result zero. |
| 0x27BA | Returns the governing attribute actor-value code of the skill form. Failure yields −1. |
| 0x27BB | Sets the skill form's governing attribute, accepting codes 0 through 7. Returns 1 on write and 0 on failure. |
| 0x27BC | Reads the skill form's specialization code (0 combat, 1 magic, 2 stealth). Failure yields −1. |
| 0x27BD | Sets the skill form's specialization. Accepts 0 through 2. Returns 1 on write and 0 on failure. |
| 0x27BE | Returns a packed array of numeric skill codes including standard skills and loaded extra skills. Standard entries are 12–32 and extra entries use assigned short codes. |
| 0x27BF | Opens the ordinary LevelUpMenu. No explicit numeric result is assigned. |
| 0x27C0 | Writes the selected training skill to the supplied NPC's base data or the calling reference's actor base if omitted. Accepts a compatible skill code and resolves it to the training representation. Result zero. |
| 0x27C1 | Code-taking counterpart to 0x27B7, with the same threshold and fallback rules. |
| 0x27C2 | Code-taking counterpart to 0x27BC, with the same specialization and fallback rules. |
| 0x27C3 | Code-taking counterpart to 0x27BD, with the same validation and return rules. |
| 0x27C4 | Returns the skill value used by the open TrainingMenu's skill form. Returns 0 without that menu. |
| 0x27C5 | Returns the level offered by the open TrainingMenu as an unsigned integer. Returns 0 without that menu. |
| 0x27C6 | Returns the open TrainingMenu's cost converted to an unsigned 32-bit integer. Returns 0 without that menu. |
| 0x27C7 | Returns the skill form for a valid numeric actor value or short code, otherwise a null form. |
| 0x27C8 | Resolves a skill code and returns the calling actor's mastery level for that skill. Invalid targets or skill yield 0. |
| 0x27C9 | Same as 0x27C8 with a form argument resolved as a skill token. |
| 0x27CA | Resolves the full formatted argument as a tile path using the tile_ root selector. Returns the tile's live handle starting at 1100. Reuse the number as a root selector for the same tile until destruction or reload. Unresolved paths yield 0. |

The override pass looks up the names below and changes the command's execution behavior without assigning a new opcode or replacing its registered signature. It is gated by custom-skill activation and bOverrideCommands. Four names in the list also appear in MenuQue's new opcode block. The editor exposes the signatures for compilation and does not execute the game operations.

| Existing command | Replacement behavior |
|---|---|
| IncrementPlayerSkillUseC | Code argument version of 0x27B1. |
| TriggerPlayerSkillUseC | Code argument version of 0x27B2. |
| ModPlayerSkillExpC | Code argument version of 0x27B3. |
| GetPlayerSkillUseC | Code argument version of 0x27B4. |
| GetPlayerSkillAdvancesC | Code argument version of 0x27B5. |
| SetPlayerSkillAdvancesC | Code argument version of 0x27B6. |
| GetRequiredSkillExpC | Same operation as 0x27C1. |
| GetSkillUseIncrementC | Code argument version of 0x27B8. |
| SetSkillUseIncrementC | Code argument version of 0x27B9. |
| GetSkillGoverningAttributeC | Code argument version of 0x27BA. |
| SetSkillGoverningAttributeC | Code argument version of 0x27BB. |
| GetSkillSpecializationC | Same operation as 0x27C2. |
| SetSkillSpecializationC | Same operation as 0x27C3. |
| ActorValueToStringC | Returns the actor-value display name for the supplied code, including supported extra values. |
| GetBookSkillTaught | Resolves the optional book or the calling reference's base book and returns its public skill code. A book that teaches no skill yields −1. |
| SetBookSkillTaught | Resolves that same book target and sets or clears its taught skill via the numeric argument. |
| GetTrainerSkill | Resolves the optional NPC or calling actor's base data. When training is offered, returns the public code for the trainer's skill. |
| SetTrainerSkillC | Same as 0x27C0. |
| GetAVSkillMasteryLevelC | Same as 0x27C8. |

## 4. XML and expression extensions

### 4.1 Injection, templates and includes

**InsertXML.** The first formatted field is XML or a prefab name. The optional second field is the component path relative to the requested menu. When omitted, insertion targets the menu root. Numeric arguments are the required menu ID and a direct-insertion flag defaulting to zero. The registration has a second optional integer position after the flag, with no observable use in the execution path. The command can operate only on a resolved menu with a tile root.

For a prefab, pass a name relative to `Data\Menus\prefabs\`, with its subdirectories and extension. The retail filename classification uses a final lowercase `l` byte as the file discriminator. Use lowercase `.xml` at the end of a prefab path. A filename classification attempts a file open only. A file that cannot be opened does not fall back to parsing the filename as XML. At most 1 MiB of prefab content is copied. Otherwise a nonempty first field is written as XML input. Input goes through the same engine XML parser used for vanilla UI files.

When direct insertion is zero, a temporary empty rect is placed first in the input and the returned first tile is discarded after parsing. This allows the following nodes and trait work to remain on the live receiver. With nonzero direct insertion, the parser's first tile is retained. The XML parser builds child tiles under the current parent, and descends and ascends as tile tags open and close. Each parsed child has its own identity. An equal name does not cause replacement, merging or deduplication. Top-level traits applied to the destination overwrite existing traits with the same ID and use ordinary expression dependency evaluation. Success is 1 when parsing produces a first tile. Missing menu, bad path, failed input lookup or a parse without a first tile yields 0. The transient XML file under `Data\OBSE\Plugins\` is removed after processing. The dummy can make a parse count as successful without proving the requested final tile exists.

**InsertXMLTemplate.** The formatted fields are destination component path, menu-local template name, and optional replacement tile name. A single backslash represents the root in the first field. Selects the menu with the required integer and extracts no additional optional integer values. The template is instantiated beneath the destination using the engine template instantiation path; the optional name applies to the created tile after instantiation. Returns its live handle on success and 0 if the menu, path or template cannot produce a tile. The template remains available for repeated creation and existing same-name children can coexist.

**Template definitions and inheritance.** The defining tag is `<template name="name">`. A definition creates or selects the named template in the current XML template scope. A nested definition is diagnosed and is unsupported. A supported tile element such as `<rect name="name" src="template">` copies the body of the referenced template with its child nodes, literals and operators, excluding the template's outer tile and outer attributes. Inherited content precedes the tile's explicitly provided content. While parsing the root template, MenuQue looks up the supplied template through the menu, and while parsing another template it uses the relevant template scope. Missing template sources are skipped. Within one tile's attribute list the first name, src and dest values are accepted and duplicates are skipped. The tile name is applied, src can supply inherited content, and dest has no tile behavior. Unknown tile attributes are skipped with diagnostics. An expression reference uses its src selector and trait name, such as `<copy src="parent()" trait="user0"/>`. Here src identifies a tile to read and has a different meaning from src as a tile attribute.

**Includes.** Oblivion's include facility reads prefab files while tokenizing XML. Use `<include src="relative-path.xml"/>`, with the path relative to `Data\Menus\prefabs\`. Standard examples show includes at menu-root level and within a tile. The game XML include is distinct from the tile-template src attribute and runtime scripting commands. MenuQue preserves the normal included content at the parser's current position and guards the missing XML result so the parser can mark the failure without dereferencing it. The checked-in game logic does not establish all parser acceptance rules for include spellings, include stacks, or include placement within a trait and the behavior of a malformed or recursively included file. The engine XML tokenizer and representative installed XML are needed to settle those edge cases. [Oblivion prefab include examples](https://genericmenuframework.readthedocs.io/en/latest/examples/birthsignmenu.html)

### 4.2 Names, entities and trait IDs

Most traits retain the base game's IDs and behavior. The consecutive user0 through user25 range is 4014–4039 (0xFAE–0xFC7). MenuQue recognizes this range for deferred widget declarations. XML names beginning with an underscore can allocate or resolve custom traits automatically. The parser recognizes the custom trait range from 10000 (0x2710) upward. Assign IDs consistently within the live UI process and address these traits by name in XML and script. A custom trait by itself has ordinary numeric or string storage and expression semantics.

Plain XML literal conversion recognizes signed decimal strings with an optional fractional part, using a leading minus only and requiring digits on both sides of a decimal point. Alphabetic content, exponent forms, a leading plus, and other inputs that fail numeric classification remain strings unless the engine resolved a named value first. Embedded entity names are matched case-insensitively. The inline replacements are `&newline;` for line feed, `&nbsp;` for a space, `&lt;` for less than, `&gt;` for greater than and `&quot;` for a double quote. Unknown inline entities remain literal. The replacement pass is single pass. The engine's separate named-value namespace includes font and widget entities. The renderer may use a flagged single-space placeholder to represent an empty string; script reads and string operands see it as empty.

| Public trait, selector or entity | Decimal | Hex | Behavior |
|---|---:|---:|---|
| active | 5003 | 0x138B | Expression selector. active() tracks the active tile for the reference's menu. active(name) follows the first applicable ancestor of the active tile, checking name case-insensitively or the focus trait. References rebind on active-tile and menu changes. |
| &Scroll; | 249 | 0xF9 | Declares wheel-driven UI behavior. |
| &FocusBox; | 250 | 0xFA | Declares a box that tracks the focused tile's locus. |
| &TextEdit; | 251 | 0xFB | Declares editable TileText. |
| &DragRect; | 252 | 0xFC | Declares two-axis dragging. |
| &DragHorizontal; | 253 | 0xFD | Declares horizontal dragging. |
| &DragVertical; | 254 | 0xFE | Declares vertical dragging. |
| focus | 4098 | 0x1002 | Focus selection flag for active links and wheel handling. |
| focussize | 4099 | 0x1003 | Extra size given to the focus rectangle around the tracked locus. |
| rotation, rot | 4101 | 0x1005 | Numeric angle in degrees. Rotation invalidates image transforms and affected locus rotation values. |
| rotationx, rotx | 4102 | 0x1006 | Offset added to the horizontal rotation pivot. |
| rotationy, roty | 4103 | 0x1007 | Offset added to the vertical rotation pivot in the rotation plane. |
| rotationp, rotp | 4104 | 0x1008 | Selects one of nine pivot locations by truncating toward zero. |
| locusx | 4105 | 0x1009 | Absolute x of the tile through the locus hierarchy. |
| locusy | 4106 | 0x100A | Absolute y of the tile through the locus hierarchy. |
| locusdepth | 4107 | 0x100B | Absolute depth of the tile through the locus hierarchy. |
| locusrotation | 4108 | 0x100C | Tile rotation plus ancestor rotations across locus-enabled tiles. |
| ratio | 4109 | 0x100D | Normalized screen width divided by normalized screen height on the screen root. |
| animtime | 4110 | 0x100E | On Tile3D, changing the numeric value updates its animation time. |

The image transform uses negative degrees in radians in the engine render coordinate system, after bringing degrees into the interval from 0 through 360. The vertical component runs from 0 to minus tile height. Pivot 1–3 selects left, middle or right at minus height. Pivot 4–6 selects the same horizontal positions at minus half height. Pivot 7–9 selects them at zero. The default is the center. Offsets are added to these pivot coordinates. The node updates after a dirty rotation is applied.

Changes to x, y, depth and rotation update the corresponding derived locus value where present and propagate recursively down through locus-enabled tiles. `parent(N)` ascends N + 1 generations, defaulting to one generation when N is empty or zero, and resolves to no tile when the chain ends. `strings()` resolves the global strings root. `strings(section)` selects its immediate child by case-insensitive name. At initialization and on console strings reload the game reads extra `*.xml` files under `Data\Menus\Strings`. A root named Strings case-insensitively contributes traits to the global strings root and is discarded. Other named roots remain children as addressable sections.

Widget tokens within `id` attach the corresponding behavior to that tile. The widget token then uses an ID value of −1 at that position. A declaration in user0–user25 allows attaching the widget to tiles whose id references that trait. Attachment occurs after the referring traits are built. Deleting a tile ends its widget behavior.

### 4.3 Expression operators

The accumulator supports a numeric value and a string. References to ordinary traits or grouped subexpressions can supply right-hand operands. On entry to a group the outer accumulator is saved and string accumulation starts empty. When the group exits its calculated value can serve as the operand of the enclosing operation. The empty-string placeholder is excluded from string concatenation and matching. A changed derived string triggers refresh for the string trait of TileText and the filename trait of TileImage.

| Tag | Decimal | Hex | Meaning |
|---|---:|---:|---|
| copy | 2001 | 0x7D1 | Extended vanilla operation. Copies the numeric operand and its string representation when present. Produces the string when the operand is textual, including a flagged empty string when appropriate. |
| append | 2028 | 0x7EC | Appends right-hand string to accumulated string. Sets numeric value to 0. Results in a string. |
| prepend | 2029 | 0x7ED | Prepends right-hand string to accumulated string. Sets numeric value to 0. Results in a string. |
| cmp | 2030 | 0x7EE | Case-insensitive equality. Returns 2 for equal, including two empty strings, or 1 for unequal. Clears accumulated string. |
| incl | 2031 | 0x7EF | Case-insensitive substring test. Returns 2 if accumulated string contains the supplied right-hand string. An empty value on either side or no match returns 1. Clears accumulated string. |
| tostring | 2032 | 0x7F0 | Converts the accumulated number with a literal format string. The format starts with percent and ends in d, D, x, X, f or F. Decimal and hexadecimal formats use an integer conversion and f/F use floating-point formatting. The string buffer is 1024 bytes including terminator. Unsupported literal formats produce empty string and numeric zero. A nonliteral operand does not format the accumulator. |
| length | 2033 | 0x7F1 | Number of bytes in the right-hand string. Empty gives −1. Clears accumulated string. |

When a vanilla onlyif or onlyifnot condition rolls back an expression, the string accumulator also restores its entry value. Vanilla numeric operators run through the game evaluator. The registration evidence establishes six new operators, a string-aware copy and conditional/group behavior. It provides no new registration for string add/eq/neq or for XML quest, global, array, INI, bitwise or mathematical operators.

## 5. Font contract

The normal font loader takes the base five slots from Oblivion.ini [Fonts], keys SFontFile_1 through SFontFile_5. XML `font` uses a one-based ID. MenuQue augments the existing FontManager at construction when [UI:Fonts] bAllowExtraFonts is enabled. Slot 6 is reserved and skipped by MenuQue's named font registration and queries. The next new ID is 7. The last assignable ID is 31 (25 available extra slots).

Scan the single configured directory from [UI:Fonts] sExtraFontDirectory for `*.fnt` in Windows enumeration order. IDs follow successful loads, so failed loads consume no IDs. The duplicate check compares the enumerated filename literally against the case-insensitive names of base fonts, which are extensionless stems. A candidate with an ordinary .fnt suffix can therefore load even if its stem duplicates a base font. Once full, further candidates do not load. Every unused slot from 7 through 31 initially refers to font 1. This makes late or failed slot loads render with slot 1 when selected within that range. Named font registration uses the loaded font's filename stem, with no directory or .fnt suffix, enclosed by an ampersand and semicolon. The value is the actual one-based slot. It includes base fonts and successfully loaded extras. GetFontLoaded searches in slot order and GetLoadedFonts returns a string map from stems to IDs. Applications should avoid assuming file enumeration is sorted.

Each extra font comprises a .fnt file and its associated texture. The extra face uses standard Oblivion .fnt metrics and texture handling, which determine glyph widths, advances, line height, alignment, wrapping and bounds checks. MenuQue does not supply a separate kerning or line-height configuration. [MenuQue release and named font support](https://www.nexusmods.com/oblivion/mods/32200?file_id=1000003136)



## 6. Menu events

MenuQue exposes its own menu callbacks through `SetMenuEventHandler` and `RemoveMenuEventHandler`. It does not register any of the names below as xOBSE EventManager events for `SetEventHandler`. The callbacks are xOBSE UDFs and are called without a calling or containing reference. A skill advance through ordinary skill use can also feed the existing xOBSE `OnSkillUp` event with one Integer skill actor-value code. The xOBSE handler's return is discarded. MenuQue uses the extra skill's short code in that event. [OBSE event reference](https://obse.silverlock.org/obse_command_doc.html)

Both callback commands accept an event string, a function script passed as a ref variable, a required menu type, and two optional integers. Names are matched case-insensitively. The UDF declaration must match the exact count and order below, with Integer (UDF type 1) or String (UDF type 2). The engine does not call a handler of the wrong shape. The first filter is always the exact menu ID, with zero rejected at the command. The registration stores the menu value truncated to unsigned 16 bits, the first optional argument as a signed 16-bit ID, and the second optional argument as a byte. No keycode or form filter is available. The second optional argument defaults to 1 and enables a full relative component path only when equal to 1 after truncation. Any other byte selects the tile name. The ID and path options affect click and mouseover dispatch.

| Name | Ordered UDF parameters | v16b registration and firing |
|---|---|---|
| OnClick | Integer menu type, String tile name/path, Integer tile ID | Registered on request. Runs during click processing, ahead of the underlying menu click handler after widget processing. |
| OnMouseover | Integer menu type, String tile name/path, Integer tile ID | Registered on request. Runs when the menu processes mouseover on a tile, before the underlying menu mouseover handler. |
| OnTextEdit | Integer menu type, String text, String tile path | The registration table accepts this schema. Public documentation describes initial text just before the edit becomes active. The checked-in retail script invocation dispatch has no case that calls a UDF for this name. |
| OnTextEditDone | Integer menu type, String text, String tile path | The registration table accepts this schema. Public documentation describes final text just after deactivation. The retail script invocation has no call for this name. |
| OnTextEditInput | Integer menu type, Integer input, String text | The registration table accepts this schema. The retail script invocation has no call for this name. |
| OnOpen | Integer menu type | Called during activation. The menu root is usable, and game-generated item, spell and map-marker content can be populated after the event. Also fires for entering the relevant main journal tab. |
| OnClose | Integer menu type | Called during the closing lifecycle while the closing menu's tiles can still be queried. Sources include the TileMenu close path, destruction and journal tab closure. |
| OnReload | Integer menu type | Called from the menu reload path during the reload operation. |
| OnScroll | Integer menu type, Integer input | Reserved for widget wheel processing. Public callback commands reject the event. |
| OnDrag | Integer menu type, String tile, Integer tile ID | Reserved for widget drag processing. Public callback commands reject the event. |
| OnInput | Integer menu type, Integer input | Reserved for menu keyboard processing. Public callback commands reject the event. |
| Update | Integer menu type | Reserved for per-frame processing. Public callback commands reject the event. |

A positive ID filter requires an equal incoming tile ID. Filter 0 (omitted) includes all tile IDs. A negative value includes all nonzero tile IDs. The tile string is empty if there is no tile. Lifecycle callbacks use only the menu filter during dispatch. Callbacks are traversed in registration order. An existing entry matching event, UDF, menu and ID is kept and any pending-removal state cleared. Re-registration of that entry does not change the path option.

The public documentation describes removal of matching callbacks, with the ID optionally restricting the removal. The retail comparison in the available binary evidence takes the opposite branch: exact equality of script, menu and ID leaves an entry in the list, and other entries under the event are removed or marked for removal until their current invocation returns. The return reflects whether at least one such entry was removed or marked. This discrepancy is significant for code that calls removal. An in-game callback removal probe would verify the observable effect across xOBSE builds.

The currently dispatched name is available via `GetMenuEventType`. Nested callbacks temporarily report the inner callback's name, and the empty string is returned outside callback dispatch. `SetFunctionValue` does not veto, cancel or replace UI actions. A widget can consume an action independently of script callbacks, and MenuQue can suppress the underlying click for a tile that lacks an `id` trait. GenericMenu also has its own closing-ID policy. [MenuQue v16b distribution and bundled command manual](https://www.fullrest.ru/files/menuque/files)

The four main journal tabs correspond to tab IDs 9–12 in order StatsMenu, InventoryMenu, MagicMenu and MapMenu. The screen root tracks the selected menu type at engine trait 6001 (0x1771). Opening the journal produces the current tab's OnOpen. Switching tabs produces the previous tab's OnClose followed by the incoming tab's OnOpen. Closing the journal or closing all menus emits the active tab's OnClose under the corresponding journal visibility state. Direct opening, hiding and showing paths also feed the lifecycle handlers.

| Menu ID | Menu | Menu ID | Menu |
|---:|---|---:|---|
| 1001 (0x3E9) | MessageMenu | 1002 (0x3EA) | InventoryMenu |
| 1003 (0x3EB) | StatsMenu | 1004 (0x3EC) | HUDMainMenu |
| 1005 (0x3ED) | HUDInfoMenu | 1006 (0x3EE) | HUDReticleMenu |
| 1007 (0x3EF) | LoadingMenu | 1008 (0x3F0) | ContainerMenu / barter mode |
| 1009 (0x3F1) | DialogMenu | 1010 (0x3F2) | HUDSubtitleMenu |
| 1011 (0x3F3) | GenericMenu | 1012 (0x3F4) | SleepWaitMenu |
| 1013 (0x3F5) | PauseMenu | 1014 (0x3F6) | LockPickMenu |
| 1015 (0x3F7) | OptionsMenu | 1016 (0x3F8) | QuantityMenu |
| 1017 (0x3F9) | AudioMenu | 1018 (0x3FA) | VideoMenu |
| 1019 (0x3FB) | VideoDisplayMenu | 1020 (0x3FC) | GameplayMenu |
| 1021 (0x3FD) | ControlsMenu | 1022 (0x3FE) | MagicMenu |
| 1023 (0x3FF) | MapMenu | 1024 (0x400) | MagicPopupMenu |
| 1025 (0x401) | NegotiateMenu | 1026 (0x402) | BookMenu |
| 1027 (0x403) | LevelUpMenu | 1028 (0x404) | TrainingMenu |
| 1030 (0x406) | ClassMenu | 1032 (0x408) | SkillsMenu |
| 1034 (0x40A) | PersuasionMenu | 1035 (0x40B) | RepairMenu |
| 1036 (0x40C) | RaceSexMenu | 1037 (0x40D) | SpellPurchaseMenu |
| 1038 (0x40E) | LoadMenu | 1039 (0x40F) | SaveMenu |
| 1040 (0x410) | AlchemyMenu | 1041 (0x411) | SpellMakingMenu |
| 1042 (0x412) | EnchantmentMenu | 1043 (0x413) | EffectSettingMenu |
| 1044 (0x414) | MainMenu | 1045 (0x415) | BreathMenu |
| 1046 (0x416) | QuickKeysMenu | 1047 (0x417) | CreditsMenu |
| 1048 (0x418) | SigilStoneMenu | 1049 (0x419) | RechargeMenu |
| 1051 (0x41B) | TextEditMenu | | |

## 7. Menu behavior and mod-facing compatibility

### 7.1 Menu-specific behavior

- **MapMenu.** The standard map UI continues to create its list rows, looking up the public XML template `map_item_template`. MenuQue exposes map-marker queries, the quest compass targets, the world-map data and door path commands, and local-map rendering and exploration queries. World-map zoom and panning can be implemented by mods through changes to the existing map tiles using the public UI commands. The MenuQue changes do not assign zoom keys, create marker forms, or provide a separate keyboard panning mode. For `GetLocalMapSeen` in an interior with a north marker, raw coordinates are in the local map's rotated frame. A reference invocation applies the cell's position conversion automatically.
- **InventoryMenu, ContainerMenu, barter and MagicMenu.** The relevant row templates are `inv_item_template`, `cont_item_template` and `magic_item_template`. These menus can use the shared click, mouseover, open, close, reload, wheel, drag and trait contracts. Inventory and Magic participate in journal transitions. Container and barter share menu ID 1008. MenuQue supplies no independent sort/filter rules, keyboard shortcut scheme or new item/spell information overlay for those lists.
- **MagicPopupMenu.** The popup can be opened, requested visible/hidden or forcibly closed via `ShowMagicPopupMenu`. Retargeting after a different item or spell is selected is performed through additional calls by the mod. Vanilla menu state transitions and display supply the actual popup contents.
- **QuickKeysMenu and ControlsMenu.** The configurable-control test accepts indices 0–16 and 18–28 when `bExtendKeyConfig` is enabled. Binding rejects DirectInput scan codes 0x01, 0x29, 0x3B–0x3E and 0xB7. This exposes the eight engine quickkeys and allows alternate bindings. There is no extra slot, contextual modifier or wheel-page scheme built into MenuQue.
- **BookMenu and scrolls.** The menu participates in the generic UI and font contracts, using standard page layout. Skill books can carry extra-skill associations, which are recognized on use. There is no separate reader or book-only callback family. Scroll items keep the engine's own display and use rules.
- **AlchemyMenu, SpellMakingMenu, EnchantmentMenu, RaceSexMenu, SigilStoneMenu and TextEditMenu.** Their engine edit fields use the shared edit operations below. EnchantmentMenu also exposes the base-item query. EffectSettingMenu has no separate identification in the retail edit-box lookup order. There is no standalone MenuQue inventory or spell sorting interface for the crafting screens.
- **HUDMainMenu.** Menu ID 1004 is the ordinary HUD insertion and trait target. Active effect limit accepts whole numbers 1 through 255 when applying the cap. Values outside this range leave the engine's limit in use. The command and widget layer also exposes live fades, local-map rendering into a rectangle and extra font rendering for HUD additions. The standalone duration fix substitutes the configured default for a missing or nonpositive duration and clamps it by the configured maximum. The duration fix interprets the configured integers as unsigned when applying them. A maximum of zero disables the clamp. Texture path checks use case-insensitive substring comparison when the corresponding setting is enabled.
- **Console.** Console temporary scripts use `@` as the compound separator. Opening the console does not rewrite the rules for separately compiled mod scripts. Console reload of strings runs the extra strings pass, too. Tile command diagnostics and current return values are accessible with normal xOBSE console use.
- **GenericMenu.** XML paths supplied to `ShowGenericMenu` are relative to `Data\Menus\Generic\` and include the filename extension. The root class trait is `&GenericMenu;`. After successful startup, click tracking captures the original tile ID even when the built-in menu close is prevented. A nonzero closing ID allows only that ID to close the instance through the click path. Other IDs are passed to the built-in handling as −1. Closing ID 0 permits standard closing behavior. The restriction is specific to the opened instance and cleared when clicks come from a different instance. Enter dispatches click ID 1 through the same click path. GenericMenu is enabled for event and widget dispatch from startup. The missing-file path fails without creating a menu.
- **TrainingMenu.** Skill and training level derive from the optional reference if it is an actor offering training. Otherwise the supplied skill and level apply; the initialized level is 100. A cost of −1 derives a price from the player's base skill and `fTrainingCostMult`. The menu is loaded from the game training XML and registered as menu type 1028. The skill label, description and icon come from the selected skill. It sets localized trainer mastery, player mastery, cost, used training sessions out of `iTrainingSkills`, and capitalized gold label and player balance using `sYour` and `sGold`. Training is restricted in priority order by already meeting the trainer level, having used all allowed sessions, and having insufficient gold. The first two show `sCanNotTrainHigher` or `sCanNotTrainAnymore` respectively. The insufficient-gold condition disables the training action.
- **StatsMenu.** The rank text fix substitutes `sFactionRankText` for unnamed or exhausted faction rank entries. The display value has the UI font's nonprinting 0x7F terminator appended. Extra skills contribute additional skill list rows and tooltips when custom-skill support is active. See section 7.3.

The MapMarker type values documented with v16b include the engine types and Map Marker Overhaul's extensions. Values are numeric categories, independent of visibility and travel permission.

| ID | Marker type | ID | Marker type |
|---:|---|---:|---|
| 1 | Camp | 2 | Cave |
| 3 | City | 4 | Elven ruin |
| 5 | Fort ruin | 6 | Mine |
| 7 | Landmark | 8 | Tavern |
| 9 | Settlement | 10 | Daedric shrine |
| 11 | Oblivion gate | 12 | Unassigned in the v16b manual |
| 13 | Ayleid well | 14 | Wayshrine |
| 15 | Magical stone | 16 | Spire |
| 17 | Obelisk of Order | 18 | House |
| 19 | Player marker, flag | 20 | Player marker, Q flag |
| 21 | Player marker, i flag | 22 | Player marker, question-mark flag |
| 23 | Harbor or dock | 24 | Stable |
| 25 | Castle | 26 | Farm |
| 27 | Chapel | 28 | Merchant |
| 29 | Ayleid step | 30 | Shivering Isles gate |
| 31 | Sewer | | |

[MenuQue v16b bundled manual](https://www.fullrest.ru/files/menuque/files)

### 7.2 Widget behavior, focus and editing

| XML entity | Observable behavior |
|---|---|
| &Scroll; | Menu wheel dispatch selects the first eligible scroll widget with a visible tile hierarchy and true focus. Sets user5 to the wheel displacement divided by −120, then resets user5 to 0 to pulse dependent expressions. Consumes the wheel action. |
| &FocusBox; | Mouseover selects a focus widget in the menu. If the target or its ancestors supplies a locus-enabled tile, sizes the box to the locus width/height plus focussize and offsets position by the inset and half focussize. Places depth relative to the locus, with a default depth offset based on the focus box's parent depth plus 0.5. Updates visibility based on whether a locus exists. |
| &DragRect; | Reads x/y step from user11/user12 and x/y offset from user15/user16. Cursor coordinates in UI units are made relative to the parent locus and offsets. Divides by the step and truncates to an integer coordinate per axis. Writes pulse outputs to user13/user14. |
| &DragHorizontal; or &DragVertical; | Uses user8 for the step and user10 for the relevant offset. Pulses user9 with the integer x or y coordinate respectively. |
| &TextEdit; | Requires TileText. A click on the tile or its immediate containing tile toggles editing, switches to another edit field, or commits the previous field when clicking elsewhere. Active fields process keyboard input and frame-driven caret updates. |

A drag update forces expression evaluation with a sentinel value of −1,000,000, publishes the quantized value and restores the output to zero. The cursor is in normalized UI coordinates with the upper-left origin after locus conversion. Normal scroll processing is left available when no matching widget consumes the wheel. The widgets handle input in the menu to which the tile belongs. Clicking to switch between two text fields changes focus and then leaves the ordinary click handler eligible. Clicking outside an active text field can deactivate it without consuming the unrelated click.

An editable tile takes its initial text from user0 if the trait exists, otherwise from the tile's string trait, and uses the tile's font. The optional empty-display text is user1. On deactivation it commits raw text to the visible string trait and re-evaluates dependent expressions. If the committed string is empty it can restore the configured empty-display text. The active edit priority is a custom TileText edit first, then the active engine edit. Without either active pointer, the retail lookup checks open Alchemy, SpellMaking, SigilStone, Enchantment, RaceSex and TextEdit menus in that order. A custom field's reported path is relative to its menu. On the standard menu, use the appropriate editable tile for that discovered menu. The current-or-most-recent text excludes the caret and is refreshed when the edit display is rendered.

| Engine input code | Edit behavior |
|---:|---|
| 0x80000000 | Backspace immediately before the caret. |
| 0x80000001 / 0x80000002 | Caret left / right one byte, bounded by the string. |
| 0x80000005 / 0x80000006 | Home / End. |
| 0x80000007 | Delete the byte at the caret. |
| 0x80000008 | Accept or end active text editing. |
| 0x80000003 / 0x80000004 / 0x80000009 / 0x8000000A | Ignored by text editing. |
| Other dispatched character | Insert the input character at the caret if it fits the box. The engine applies the field's pixel width using its font, with −1 for unrestricted width. |
| Per-frame update | Advances the caret display blink and refreshes the displayed string while a custom box is active. |

The cursor position counts bytes. On activation it starts at the end. Display inserts a vertical bar or a nonprinting 0x7F character according to blink state. The current text returned to scripts is independent of this display decoration. The checked-in edit handling shows no new clipboard, rich-text selection, or cross-menu keyboard traversal API.

### 7.3 Extra skills, save compatibility and Construction Set

MenuQue's [XSkills] support depends on AddActorValues. It looks up the public `DumpActorValueF` command and requires its parent plugin's version to be 0x0100FF00. The corresponding module in the game is `AddActorValues.dll` and in the editor is `AddActorValues_CS.dll`. A compatible loaded module and an enabled skill flag activate this integration.

The base actor-value codes for skills are 12 through 32. Additional skills link to an AddActorValues skill token with an actor-value form ID above 0x7FF and skill category 2. Missing or invalid token data invalidates the custom skill. Only one loaded skill can claim the same actor value. The editor enumerates eligible skill tokens and keeps the standard skill actor values out of the extra-skill selection. The mapping assigns an available short code from 0x60 through 0xFE and preserves native use of occupied AddActorValues codes. 0xFF denotes no skill. Runtime forms, skill books, NPC training and actor-value commands use this mapping. Custom skill codes are suitable as script numbers during the current load and extra skill advancement uses the same code in xOBSE OnSkillUp.

Current experience, experience to next advance and advances are maintained per tracked skill. Game skill-use calculation supplies its ordinary mastery, specialization and major-skill rules. Direct positive experience modification advances while experience strictly exceeds the threshold for that level. It subtracts each crossed threshold and increments the candidate base level, then writes the final level to the player. It updates advances and major-skill progress by the signed level difference, flooring those counters at zero. The retail loop has no explicit level-100 stop. A negative change borrows the experience threshold from each previous level while the available experience is less than the removal amount and the candidate level is above 1. It floors remaining experience at zero on reaching level 1. Skill-use commands also call the engine's ordinary progress path, which applies the game's own caps and advancement processing. Overrides for books and trainers handle the standard actor value or extra short code, while the teaching and training actions treat the selected value as a skill.

For plugin records, MenuQue records supported book or NPC assignments as `XRID` references in the associated `SKIL` form, with one four-byte form ID per entry. Records resolve references for the plugin load order and apply to the supported book or trainer forms. Deleted forms are excluded when writing associations. The built-in teaching or training field is saved in its safe default representation for an extra skill so the form can be loaded without MenuQue.

The player cosave adds version 2 records `XSKL` and `XEND` as empty boundaries and `EXP ` entries of 12 bytes between them, consisting of the actor-value form ID (unsigned 32-bit), current experience (32-bit float) and advances (unsigned 32-bit). The four-character record value for EXP includes a trailing space. Old version 1 record type endianness is also recognized. Load resets tracked extra progress and restores entries by the xOBSE-resolved form ID, skipping missing forms, then refreshes required experience. New game resets the tracked extra progress. The `bUseSerialization` setting gates the cosave and its lifecycle work.

In StatsMenu the skills panel can generate rows from `stat_skill_template`, using the skill name for the tile, the skill name and small icon for display, and skill progress, base/current values and number for downstream XML. Rows are ordered by major, minor and miscellaneous category with category separator rows. In the skill area, user3 and user5 carry the starts of the latter two groups. Row user2 carries experience progress, user3 the base skill value, user4 the name, user5 the icon path, user6 the skill code and user7 the calculated value. When `bTryPatchUI` is on and the pane y trait is static, its y becomes the negative scrollbar position (scrollbar user7) multiplied by row height. The height is taken from the skill row template where available, falling back to 32 UI units. A fixed scrollbar user2 is recomputed from the pane child count adjusted for the categories and the visible capacity in scrollbar user8.

In the Construction Set, the integration enables **Character → Skills…**, including the skill list and editing of a skill's actor value, governing attribute, specialization, use increments, description, mastery text and icon. The custom skill records use the same token and short-code concept as the game. The editor's book and trainer skill pickers can select supported extra skills. Clearing or loading data refreshes the skill lists and mappings. The editor submodule registers the commands even before game-side runtime operations can be used in an actual game.



### 7.4 Named mods and dependency evidence

| Mod | Confirmed public contract and scope |
|---|---|
| HUD Status Bars | Its release requires OBSE and MenuQue and renders configurable bars and icons on HUDMainMenu. Its optional compass layout can replace `Data\Menus\Main\hud_main_menu.xml`. A published setup for an additional skin shows the compass prefab include `HUDStatusBars\tnoCompass.xml` and a reference to a HUD compass trait. The exact command and event set varies with package and add-ons and is not established by the release description. [HUD Status Bars release](https://www.nexusmods.com/oblivion/mods/34905?source_placement=requirements&tab=description) · [HUD Status Bars compass XML example](https://momoinventory.blogspot.com/2025/05/oblivion-ui-skin-for-hud-status-bars.html) |
| Dynamic Map | Its distribution requires MenuQue v7 or later. Chooses world-map overlays for installed mods and adds configurable zoom actions. Its defaults are 1 for zoom out, 2 for zoom in and 3 for reset in Dynamic Map base.ini. MenuQue supplies the runtime world-map data and existing MapMenu tile contract. The public description confirms the dependency and visible features but does not establish the full set of command calls or subscribed events. [Dynamic Map distribution](https://www.nexusmods.com/oblivion/mods/45518) · [Dynamic Map zoom and compatibility](https://makimods.com/en/oblivion-dynamic-map/) |
| LINK | Requires OBSE 21 or later and MenuQue. Adds a Mods entry to the pause menu and opens configuration menus for compatible mods. It ships or chooses UI layouts for supported interface replacements including DarNified UI. The description establishes the pause-menu and custom-menu integration and does not publish the per-script command or callback list. [LINK release](https://www.nexusmods.com/oblivion/mods/50144?file_id=1000025153) · [LINK in-game menu behavior](https://makimods.com/en/oblivion-link/) |
| DarNified UI | The base UI distribution replaces menu XML and standard font files. Its documented font configuration uses the game's five [Fonts] slots. XML and adjusted metric fidelity matter for other mods targeting these screens. The base package's description establishes no dependency on MenuQue opcodes or callbacks. Its add-ons and integrations are separate packages. [DarNified UI release](https://www.nexusmods.com/oblivion/mods/10763?tab=description) |
| Maskar's Oblivion Overhaul | The current release explicitly requires OBSE 21 or later and MenuQue v16b or later. Its optional LINK integration selects settings profiles via the configuration menu. The release establishes the dependency but does not identify the required per-script MenuQue commands, traits or handlers. [Maskar's Oblivion Overhaul release](https://www.nexusmods.com/oblivion/mods/42780?file_id=1000022848) |
| Map Marker Overhaul | Adds and edits custom markers, marker text and icons. The MenuQue manual explicitly recognizes its extended marker-type assignments. Relevant engine compatibility includes preserving marker-type values and the existing map marker and text/UI contracts. The menu description and type table do not establish which operations call MenuQue opcodes in a given release. [Map Marker Overhaul release](https://www.nexusmods.com/oblivion/mods/26389) · [MenuQue v16b bundled manual](https://www.fullrest.ru/files/menuque/files) |
| Enhanced Hotkeys | The main mod supplies the hotkey and modifier behavior and its own `Menus\Main\quickkeys_menu.xml`. Its documented use of MenuQue v6 or later is for better hotkey menu fonts and the wheel HUD icon. The exact opcode and trait operations for those two features are not published on the release page. [Enhanced Hotkeys release](https://www.nexusmods.com/oblivion/mods/34735?source_placement=requirements&tab=description) · [Enhanced Hotkeys MenuQue dependency scope](https://forums.nexusmods.com/topic/9778468-enhanced-hotkeys-problem/) |

MenuQue's standalone quality-of-life settings are the duration fix with default 3 and maximum 10 seconds, active effect cap 8, case-insensitive texture matching, faction rank replacement and configurable quickkeys. Every one of the Boolean controls for those patches starts enabled. The extra font and skill settings govern additional public features. `bUseEditorIDs` is off by default. No individual mod is known from the evidence above to require toggling one of the standalone quality-of-life fixes.

## 8. Verification scope

The opcode ranges, registration order, names, aliases, signatures, parent requirements and return metadata were checked against both retail submodule registrations and their shipped metadata. The 25 fixed XML names and 12 event schemas were checked against the shipped gameplay registration tables. The archival command documentation is useful for intended script-facing syntax. Where it disagrees with the shipped command path, the corresponding sections give the binary behavior. [MenuQue v16b distribution and documentation](https://www.fullrest.ru/files/menuque/files)

The source tree, binary reference dumps and shipped plugin provide static evidence. Exact acceptance and recursion for all include placements, some game-dependent fallback and fade paths, per-version opcode traces for the named mods, and screen-by-screen visual parity require external evidence. The available material does not include a running matching Oblivion installation or the seven mods' complete scripts and XML. A native 64-bit host should preserve script IDs, argument representations and observable results from this specification. Its runtime and visual parity have not been established.


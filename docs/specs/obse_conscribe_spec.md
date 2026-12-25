# ConScribe v10.0 modder contract and public interface

This contract covers shadeMe’s ConScribe 10.0 for classic Oblivion. It uses the bundled `ConScribe_readme.rtf`, the shipped 32-bit DLL and the script text in `LINK.esp`. Where the readme and release differ, the tables give the release behavior. The evidence is static. No game or Construction Set session was run.

## 1. OBSE plugin identity and installation

| Item | Release value |
| --- | --- |
| Plugin path | `Data\OBSE\Plugins\ConScribe.dll` |
| `PluginInfo.infoVersion` | `2` |
| `PluginInfo.name` | `ConScribe` |
| `PluginInfo.version` | `0x0A0181FD` (167870973 decimal) |
| `SetOpcodeBase` | `0x25A0` |
| Game | OBSE 20 or later, Oblivion 1.2.0416 exactly, serialization interface version 1 or later, array and script interfaces present |
| Construction Set | The editor query bypasses the game’s version and interface checks. Both hosts register the same seven commands. |

Use `ConScribe` for `IsPluginInstalled` and `GetPluginVersion`. The installed result is `1` and the version is the packed integer above. The normal absent results are `0` and `-1`, respectively. The distribution label 10.0 is separate from the reported integer.

Both hosts initialize the INI. The game resolves the log root, prepares directories and files, registers save, load and new-game callbacks, obtains OBSE string support and starts console capture. Failure to create a required log directory, other than an already-existing path, stops game initialization before command registration. The editor skips the runtime logging and save work.

In the editor, OBSE `PostLoad` starts listening for `CSE` messages. At `PostPostLoad` the plugin requests the Construction Set Extender interface with an empty `CSEI` message. A matching reply enables command help for all seven names using the URL pattern `http://cs.elderscrolls.com/constwiki/index.php/<Command>`. This exchange is optional for command registration.

## 2. `Data\OBSE\Plugins\ConScribe.ini`

The archive ships without an INI. On first load the plugin attempts to create it with all seven defaults if the file cannot be opened for reading. An existing partial file uses defaults for absent keys. The plugin reads settings at initialization. It does not look for a second INI under the log root.

| Section | Key | Type | Default | Values and effect |
| --- | --- | --- | --- | --- |
| `[ConsoleLog]` | `ScribeMode` | String | `Static` | `Static`, `PerSession` or `PerLoad`, case-insensitive. Any other value follows the timestamped session behavior in §6. |
| `[ConsoleLog]` | `Includes` | String | Empty | Semicolon-separated literal substrings. Empty disables the inclusion test. Otherwise at least one must match. |
| `[ConsoleLog]` | `Excludes` | String | Empty | Empty disables the exclusion test. A nonempty value enables a second search of **Includes** in this release. See §6. |
| `[General]` | `TimeFormat` | String | `%m-%d-%Y %H-%M-%S` | Local date and time format for console filenames and load headers. The formatted text must fit in 255 bytes and be usable in the filename when applicable. |
| `[General]` | `LogBackups` | Signed integer | `-1` | `-1` skips startup rotation. Documented backup counts are `0`–`5`. Larger numbers use 5. Values below `-1` take the suffix-zero branch in §6. |
| `[General]` | `RootDirectory` | String | `Default` | `Default`, case-insensitive, selects the game’s `Data\` directory. Otherwise the value supplies the parent path. Include the final backslash. |
| `[General]` | `SaveDataToCoSave` | Integer switch | `1` | `0` disables saving and restoring registrations. `1` enables both. Any nonzero integer enables the feature. |

The INI uses Windows narrow-text profile values with a 512-byte buffer per value, including the terminator. Integers use signed decimal conversion, with zero for text without a leading number. A time expansion has a separate 256-byte buffer including the terminator. The default produces a local 24-hour timestamp such as `12-25-2026 17-04-09`. In-game time has no effect.

## 3. Script command table

The opcodes follow the actual OBSE registration order from `0x25A0` through `0x25A6`. All short names are empty. `Default` is the ordinary numeric result channel. `Array` includes both packed arrays and string maps. There are no String or Form returns.

Each parameter is **zero-based index / OBSE type / exact parameter label / optional flag**. Flag `0` means required and `1` means optional. **Format arguments** expands to 21 entries. Index `0` is `String / format string / 0`. Each of indices `1` through `20` is a separate `Float / variable / 1` entry. The trailing integers follow the arguments actually consumed by the format string. A literal name needs no intervening values.

| Opcode | Command | Short alias | `referenceRequired` | `CommandReturnType` | Count | Ordered parameters |
| --- | --- | --- | ---: | --- | ---: | --- |
| `0x25A0` | `Scribe` | None | 0 | Default | 22 | **Format arguments** → `21 / Integer / print to console / 1` |
| `0x25A1` | `RegisterLog` | None | 0 | Default | 22 | **Format arguments** → `21 / Integer / default flag / 1` |
| `0x25A2` | `UnregisterLog` | None | 0 | Default | 23 | **Format arguments** → `21 / Integer / default flag / 1` → `22 / Integer / delete log flag / 1` |
| `0x25A3` | `GetRegisteredLogNames` | None | 0 | Array | 1 | `0 / Integer / int / 1` |
| `0x25A4` | `ReadFromLog` | None | 0 | Array | 1 | `0 / String / format string / 0` |
| `0x25A5` | `GetLogLineCount` | None | 0 | Default | 21 | **Format arguments** |
| `0x25A6` | `DeleteLinesFromLog` | None | 0 | Default | 23 | **Format arguments** → `21 / Integer / lower limit / 0` → `22 / Integer / upper limit / 0` |

`GetRegisteredLogNames` ignores its optional integer. `ReadFromLog` uses OBSE format processing but declares only the single string slot. The readme’s twenty extra variables for that command are absent from the shipped signature. `GetRegisteredLogName` and `DeleteSliceFromLog` in the readme are unregistered spellings.

## 4. Ownership, registration and output

### 4.1. Directory and filename rules

Paths below are relative to the Oblivion installation with `RootDirectory=Default`. For a custom root, replace `Data\` in the log tree with that root. Startup adds a separator to the supplied parent when creating directories and opening the initial console file. Script operations and subsequent `PerLoad` opens join the configured parent directly to `ConScribe Logs\`. A missing trailing separator can therefore send these operations to a different path. Startup creates the log directory and its two children under an existing parent.

| Path | Purpose |
| --- | --- |
| `ConScribe.log` | Plugin diagnostics in the working directory. Opened afresh, with fallback names `ConScribe.log0` through `ConScribe.log4` if opening fails. |
| `Data\ConScribe Logs\Static Log.log` | Static console file. |
| `Data\ConScribe Logs\Log of <time>.log` | Timestamped console file for session and load modes. Previous timestamped files stay in this directory. |
| `Data\ConScribe Logs\Per-Script\<Plugin> - [XX]<ID6>.log` | Script-specific output. The space on each side of the hyphen and the literal `[XX]` are part of the name. |
| `Data\ConScribe Logs\Per-Mod\<Name>.log` | Shared output for the owner’s registered name, including its selected default. |

The high byte of the calling **script’s** FormID supplies the mod index. The owner is the corresponding loaded plugin filename, including `.esp` or `.esm`. The calling reference and target object play no part. Index 255 supplies no owner. For another index outside the loaded list, the filename lookup supplies an empty string. The low six uppercase hexadecimal digits of the script FormID, including leading zeroes, supply `<ID6>`. For example, script `3A001234` from `Example.esp` uses `Example.esp - [XX]001234.log` regardless of later changes to the load-order byte.

All scripts of one owner share an ordered list of log names and at most one selected default. The list starts empty. Without a selected default, plain output goes to the **per-script** file. There is no automatic per-mod file named after the plugin stem. A mod that wants `Example.log` registers `Example`. Named files share a single directory across owners.

### 4.2. Registration and removal

**`RegisterLog`** expands the name, creates the owner’s list if necessary and appends a new name in registration order. The optional default flag starts at `0`. Any nonzero value selects the new entry and leaves the previous default registered. Registration alone does not create, clear or test the file. The result is `0` for success and `-1` for argument failure, no owner, a blocked character or a duplicate. An already-registered name cannot be reselected by registering it again.

- Names must be unique across all owners, ignoring case. Comparisons of explicit log names also ignore case. Spelling and spaces are retained.
- Any backslash, forward slash, asterisk, colon, question mark, double quote, less-than sign, greater-than sign, semicolon, vertical bar or period rejects the whole registration. Characters are never substituted. Supply the basename alone. The plugin adds `.log`, with no caller-selected extension or nested directory.
- There is no separate nonempty-name check after successful expansion. `Script` can pass registration but has special meaning as an explicit output selector.

**`UnregisterLog`** has two optional integer flags, both initially `0`. Nonzero means enabled. The numeric result is `0` on success, no match, argument failure, missing owner or file deletion failure.

| Name | Default flag | Effect | Effect of a nonzero delete flag |
| --- | ---: | --- | --- |
| Ordinary name | Either | Remove that name from the caller’s list. Removing the selected entry clears the default. | Attempt to delete the supplied `Per-Mod\<Name>.log` even when the caller had no matching registration. |
| `*.*` | 0 | Clear all of this owner’s names and its selection. | Ignored. The files remain. |
| `*.*` | Nonzero | Clear only the selection. The name remains registered. | Resolve the old default before clearing and attempt to delete its file. This form needs a selected default to supply a valid filename. |

The ordinary delete request uses the expanded name directly, independently of the registration character test. Only the active file is targeted. Removing an entry earlier than the selected one leaves the stored position unchanged. The selection can therefore shift to a later name or fall outside the shortened list. No replacement default is chosen automatically.

**`GetRegisteredLogNames`** returns a string map with exactly two keys. `default log` holds the selected name or an empty string. `log list` holds a packed zero-based array of all names in registration order, including the default. Querying a new owner creates an empty list and returns the same map shape. Missing owner or failure to produce the result leaves a null array result (`0`).

### 4.3. `Scribe`

OBSE expands the format string first, including string variables, numeric substitutions, quotes and embedded line breaks. Each format-taking command has a 16,384-byte output buffer, allowing 16,383 bytes plus the terminator. OBSE’s own argument and formatting limits still apply. The stored file path has space for 260 bytes including the terminator.

The **last** vertical bar in the expanded text separates the message on the left from the log selector on the right. Earlier bars remain in the message. Neither side is trimmed. The ordinary cases are as follows.

| Expanded text | Text written | Destination |
| --- | --- | --- |
| `hello` | `hello` | Selected default, otherwise the calling script’s file |
| `left\|right\|` | `left\|right` | Empty selector, same routing as plain text |
| `hello\|Script` | `hello` | Calling script’s file even with a selected default. The selector ignores case. |
| `left\|right\|Trace` | `left\|right` | `Per-Mod\Trace.log` if the caller has registered `Trace` |
| `hello\|Unknown` | No output | An unrecognized nonempty selector suppresses both file and console output. |

A delimiter in the first position with no other bar has a release-specific edge case. The message retains the final byte of the expanded text. Thus `|Trace` with a valid selector writes `e`, and a lone `|` writes a bar through the default route. The token `*.*` has no special meaning for `Scribe`.

Each accepted call opens the destination in text append mode, creates it if absent, writes the message followed by one newline, flushes and closes it. There is no automatic prefix, timestamp, script ID or header on the message. Embedded newlines and an existing final newline are retained. A successfully expanded empty message writes a blank line. Windows text output translates LF to CRLF. No flag on `Scribe` truncates the file.

The optional print flag defaults to `0`. A nonzero value also prints the routed message, without its selector, before the file write. Messages below 512 bytes go to the console in one piece. At 512 bytes or more, each full 500-byte piece gets a space and three periods, followed by a final print of the remainder, even when empty. The direct log receives the original unsplit message. Console capture can independently record the printed pieces.

`Scribe` leaves the numeric result untouched on all paths, including format failure, missing owner, unknown selector and file failure. With a zero-initialized OBSE result this reads as `0` for both success and failure. It supplies no success flag.

## 5. Reading, counting and deleting lines

These operations use registered **per-mod** names owned by the calling script’s plugin. They do not read console or per-script files. The name is the whole expanded string. There is no message/selector split.

| Command | Target and result |
| --- | --- |
| `ReadFromLog` | Accepts a registered name or `*.*` for the current default. Returns a packed Array of strings. Index `0` is the constructed file path including root, directory and extension. Index `1` holds the first line. Missing owner, failed extraction, unknown name, `*.*` without a default or failure to assign the array gives a null result (`0`). For a valid registration whose file cannot be opened, the result contains the path at `0` and `Log file not found` at `1`. |
| `GetLogLineCount` | Requires an explicit registered name. Returns an integer-valued number. Failed extraction, missing owner, unknown name, `*.*` or failure to open the file gives `0`. Counts read attempts, including the final empty attempt described below. |
| `DeleteLinesFromLog` | Requires an explicit registered name and two inclusive **one-based** bounds. Returns `-1` for failed extraction, missing owner or a lower bound greater than the upper bound under unsigned 32-bit comparison. Otherwise returns `0`, including an unregistered name, `*.*`, an unavailable file, no matching lines or replacement failure. The result gives no deletion count. |

Input is Windows text. CRLF becomes a single LF and LF ends the line. The line separator is omitted from each returned string. A bare CR remains part of the text. Adjacent separators preserve empty lines. Reading continues until end-of-file has been observed. A file ending in LF takes one more read to discover the end. An empty file also takes one read. `ReadFromLog` drops just the last empty result. The count and deletion commands include it.

| File contents, with LF denoting a line break | `ReadFromLog` entries after the path | `GetLogLineCount` |
| --- | --- | ---: |
| Zero bytes | None | 1 |
| `A` without a terminator | `A` | 1 |
| `A` LF | `A` | 2 |
| LF | One empty string | 2 |
| `A` LF LF `B` LF | `A`, empty string, `B` | 4 |
| `A` LF LF | `A`, empty string | 3 |

Deletion numbers the first read as `1`. Bounds `0` through `0` match no line. Starting at `0` and ending at `1` removes the first line. An upper bound beyond the end includes every remaining line. A negative integer is interpreted as its unsigned 32-bit value. For example, an upper bound of `-1` includes the end of the file.

The rewrite creates or truncates a sibling `<Name>.log.tmp`, writes every retained read result with a newline and replaces the original. It can add a final newline to previously unterminated text or preserve the extra end-of-file read as a blank line. For example, deleting line 1 from `A` LF `B` LF leaves `B` LF LF. Even an out-of-range slice can change the file. A missing input or failed replacement can leave the temporary file behind.

Each read uses a 16,384-byte line buffer with room for 16,383 text bytes. A longer physical line can leave reading stalled because the loop tests for end-of-file and does not recover from a full buffer. There is no defined long-line split or numeric overflow result. Embedded zero bytes terminate the string presented to scripts or written during a rewrite.

## 6. Console capture and file lifetime

### 6.1. Startup, loads and shutdown

Capture follows text sent to the game console, including echoed player input. The original console display continues independently of whether capture accepts the message. Accepted text is written unchanged followed by a newline and flushed. A direct `Scribe` write bypasses the console filters. The readme warns that running Console Logger alongside ConScribe can duplicate logging.

| `ScribeMode` | At game startup | At each OBSE load callback |
| --- | --- | --- |
| `Static` | Open `Static Log.log` | Keep the same file and write the load header. |
| `PerSession` | Open `Log of <time>.log` | Keep the same file and write the load header. |
| `PerLoad` | Open `Log of <time>.log` | Close the previous file and open `Log of <time>.log` using a fresh time expansion. No load header. |
| Other strings | Open `Log of <time>.log` | Same behavior as `PerSession`. |

Each console open uses write mode and truncates an existing file of that name, even with `LogBackups=-1`. Equal formatted times can therefore reuse a filename. There is no save-name component, collision counter or separate saved-console directory. The first open writes no header. Normal shutdown closes the console and diagnostic files without a special footer or archive step.

The game instance starts at zero and advances before each load callback’s console action. The first load is `1`. The header is three newline-terminated lines. The middle line is exactly `Game Instance : <number> | Time : <time>` with an unpadded decimal number. Above and below it is a line of equals signs of length 28 plus the formatted time’s byte length. This width is independent of the number of digits in the instance. The separate new-game callback does not increment the counter or rotate the console.

### 6.2. Message filtering

The inclusion test searches for any case-sensitive substring in `Includes`. Semicolons separate tokens, the final semicolon is optional and spaces within the list are significant. An empty token from a leading or doubled separator matches every message. With both settings empty, capture accepts all messages.

The readme describes an independent exclusion list. In the shipped release a nonempty `Excludes` enables a second test using **the contents of `Includes` again**. With both settings nonempty, any line passing inclusion fails exclusion. With only `Excludes` set, the second test tries to inspect the last character of an empty list. If it proceeds with an empty token, it suppresses all messages. The result of this empty-list case is unverified in a running game.

### 6.3. Startup backups

Before opening the console, every mode examines `Per-Script\*.log`, `Per-Mod\*.log` and the top-level `Static Log.log`. The top-level timestamped files are outside this pass. With `-1`, the pass leaves files alone. Existing mod and script output then continues by append across sessions. The static console still follows §6.1.

For every other setting, take the smaller of the configured integer and 5 as the limit. Numbered files are siblings using the part of the filename before its **first** period, then `.log` and an unpadded decimal suffix. For instance, `Trace.log` gives `Trace.log0`, and `Example.esp - [XX]001234.log` gives `Example.log0`. Different scripts can therefore share a backup name.

1. Start at suffix 0. While the numbered file cannot be opened for reading and the suffix is at most the limit, increase the suffix by one and try again.
2. If the resulting suffix equals the limit, delete the unnumbered original.
3. If it exceeds the limit, move the original to suffix 0. Otherwise move it to the next suffix. The move replaces an existing destination.

For example, with no numbered files and a nonnegative limit, the first pass moves the original to suffix 0. With suffix 0 still readable, a positive limit sends the next original to suffix 1. A limit of 0 then deletes the original. The documented count is therefore an upper setting for this search, with no guarantee of that many distinct generations.

## 7. OBSE co-save and game transitions

The game uses OBSE serialization callbacks. The OBSE messaging exchange in §1 is editor-only. A new game clears all owners, names and selections. A load first updates the console, then clears the current registrations even when persistence is disabled. With persistence enabled, the loaded save supplies the replacement registrations. No saved records means an empty registry. Clearing registrations leaves the files on disk.

With `SaveDataToCoSave` enabled, each tracked owner contributes one group of version `3` records to the plugin’s OBSE co-save block. This includes owners with an empty list. OBSE supplies each payload length. The table gives the four-character type in high-byte-first notation and the corresponding bytes in the little-endian file.

| Type | File bytes | Payload in group order |
| --- | --- | --- |
| `CSMN` | `NMSC` | Owning plugin filename including extension, without a terminating zero |
| `CSRL` | `LRSC` | One name per record in registration order, without extension or terminating zero. Zero or more records. |
| `CSDI` | `IDSC` | Four-byte little-endian zero-based default index, or all bits set for no default |
| `CSEC` | `CESC` | One zero byte ending the group |

The loader matches the saved owner filename case-insensitively against loaded plugins and skips a missing or inactive owner through the end of its group. It restores names in order, ignoring case-insensitive duplicates within that owner. An index outside the restored list clears the selection. Owner and name reads each have space for 511 bytes plus a terminator. The reader selects the payload format by record type without checking the version. It skips obsolete top-level `CSRB` records and reports unexpected types within an owner group. No file contents, paths, runtime mod indices, script FormIDs or console instance numbers are stored.

With persistence enabled and `LogBackups=-1`, the post-load file scan leaves ordinary per-mod and per-script logs unchanged. The per-mod pass skips backups at this setting. The header pass skips paths containing `ConScribe Logs\Per-Script\` case-insensitively, which covers the normal per-script directory. Only if that path test misses does it compare the filename before the first period against all registered log names and append a load header on a match.

## 8. LINK consumer contract

The checked `LINK.esp` contains 119 `SCTX` subrecords, 115 in script records and four in quest records. Its installation check uses `IsPluginInstalled` with the spelling `Conscribe`. Success sets availability to 1. Failure sets it to 0 and displays a fatal missing-plugin message. There is no `GetPluginVersion` call or minimum ConScribe version comparison. LINK’s saved version comparisons are for the configurable mods.

| ConScribe command | Call sites | Use in LINK |
| --- | ---: | --- |
| `RegisterLog` | 5 | Register `LINKmods` without a default for reading. Select each of the four output names with default flag 1 when writing. |
| `UnregisterLog` | 5 | Use both flags set to 1 to remove an old output and delete its file, including cleanup of the temporary backup. |
| `Scribe` | 29 | Write to the currently selected default. No explicit pipe selector or console flag. Uses whole string variables, string substitutions, quoted text, line breaks and numbers with zero through three decimal places. |
| `ReadFromLog` | 1 | Read `LINKmods` as a packed array. |

There are no calls to `GetRegisteredLogNames`, `GetLogLineCount` or `DeleteLinesFromLog`. LINK directly checks and runs files under **`Data\ConScribe Logs\Per-Mod\`**. Its log paths have no alternate root lookup. Changing `RootDirectory` can separate ConScribe’s output from LINK’s file checks and imports.

| Filename under that directory | Consumer behavior |
| --- | --- |
| `LINK.log` | Aggregate settings export. LINK deletes and registers `LINK` as the default, writes a comment header and executable settings lines, then refreshes the import button. Import visibility requires the feature enabled and this file present. The import action checks `Data\LINK.ini` before running the log as a batch. |
| `LINKmods.log` | Installed-mod metadata. On restart LINK registers `LINKmods`, checks for the file and reads it if present. Otherwise it empties the saved metadata array. It rebuilds the file when it finds a new mod or changed version. |
| `LINK - <stem>.log` | One saved settings batch per mod. LINK strips the four-character extension from the configuration filename, prefixes `LINK - ` and registers that complete basename. The settings-load path also derives the log filename by replacing the last three extension letters with `log`. |
| `LINKbackup.log` | Temporary migration batch. On a version change LINK runs the new INI, captures non-menu values under `LINKbackup`, runs the old saved settings, replays the backup if present, removes it and rebuilds the per-mod settings log. |

Each `LINKmods.log` record occupies nine lines in order — filename stem, display name, version, type, icon path, icon zoom, author, description and release notes. LINK keeps digits and periods from the configured version, writes type with zero decimal places and zoom with two, and substitutes `<perc-r>` for line breaks in descriptions and release notes. It excludes array index `0` from the size and reads the first filename and version at indices `1` and `3`, advancing by nine for each mod. Blank fields must retain their positions.

The per-mod and aggregate settings logs are consumed through batch execution. Their lines depend on plain output without timestamps or prefixes. LINK’s ordinary INI and configuration batch lookup checks `Data\`, `Data\ini\` and `Data\cfg\` in that order. Those directories are separate from its fixed log lookup.

## 9. Verification scope

The archive `ConScribe 100-26510-10-0.zip` contains the readme and the same DLL bytes as the installed package examined here. The seven registrations, parameter lists, aliases, reference flags and typed results were checked against both the registration order and the shipped command metadata. The LINK counts cover script text, including quest fragments, and count call sites rather than execution frequency.

| Local evidence | SHA-256 |
| --- | --- |
| `ConScribe 100-26510-10-0.zip` | `4a94f1ec96f1c1cb840ee974b3d9e7dfc58a75fb00c2272ccfb8f6dc316c116b` |
| `ConScribe.dll` | `1249c6e3c7e23d05c7c2e04cc5993dc1e22bcdb8049e5c128bae7e0d393c0951` |
| `LINK.esp` | `1fd6208ae6a6e416938bd806e9b14ff65e8cbb0aa06457a5811984baf5bb72b6` |

The file examples describe the shipped text and selection rules. Live OBSE formatting limits, filesystem failures, malformed inputs and editor interoperability were not exercised in a running host.

### Part 1: `stage2_decisions.json`

```json
{
  "cluster_id": "w81d21",
  "killed_leads": [
    {
      "lead_id": "w8_1d2_1-L07",
      "status": "KILLED_STAGE2",
      "reason": "FP_MATCH",
      "fp_filter_id": "FP-004",
      "dormant_shunt": true,
      "kill_proof": "src/OBSE/CommandTable.cpp:2146-2154 — CommandTable::GetStart() and GetEnd() have 0 callers anywhere in var/audit_tree/src/, and PluginManager::QueryInterface (src/OBSE/PluginManager.cpp:225-238) does not expose OBSECommandTableInterface (extensions are statically linked, not external DLLs)."
    },
    {
      "lead_id": "w8_1d2_1-L08",
      "status": "KILLED_STAGE2",
      "reason": "DUPLICATE_EXISTING_G(S-22)",
      "fp_filter_id": "NONE",
      "dormant_shunt": false,
      "kill_proof": "src/OBSE/CommandTable.cpp:2105-2124 — Directly duplicates S-22 (RIP-030: ExpressionParser::ParseArgs / ExpressionEvaluator::ExtractArgs overflow fixed 20-slot arg arrays). Audit of all Cmd_Expression_Parse registrations in var/audit_tree/src/OBSE/ found 0 commands declaring numParams > OBSE_EXPR_MAX_ARGS (20); all kParams_FormatString[21] commands use Cmd_Default_Parse and only enter ExpressionParser under compiler override (already tracked in S-22)."
    },
    {
      "lead_id": "w8_1d2_1-L09",
      "status": "KILLED_STAGE2",
      "reason": "DUPLICATE_EXISTING_G(S-48)",
      "fp_filter_id": "NONE",
      "dormant_shunt": false,
      "kill_proof": "src/OBSE/Hooks.h:26-68 & src/OBSE/obse.cpp:105-156 — Directly duplicates S-48 (RIP-095: WinMain omits OBSE lifecycle hooks for ExitToMainMenu, ExitGame, and ExitGameConsole/qqq). PR #144 modifies Hooks.h:59-68 only for StageSaveGame/RenameGame."
    },
    {
      "lead_id": "w8_1d2_1-L12",
      "status": "KILLED_STAGE2",
      "reason": "GUARD_PROVEN",
      "fp_filter_id": "FP-CANDIDATE: Check C++ struct default constructors before flagging stack locals as uninitialized or strncpy as unterminated.",
      "dormant_shunt": false,
      "kill_proof": "src/TESShared/TESScriptCompiler.h:19-31 — struct SCRIPT_WORD has an explicit default constructor SCRIPT_WORD() that initializes all scalar/pointer fields to 0 and runs memset(pText, 0, sizeof(pText)), guaranteeing NUL termination at pText[0x1FF] after strncpy(word.pText, refName, sizeof(word.pText) - 1) in src/OBSE/Script.cpp:188-189."
    },
    {
      "lead_id": "w8_1d2_1-L13",
      "status": "KILLED_STAGE2",
      "reason": "FP_MATCH",
      "fp_filter_id": "FP-004",
      "dormant_shunt": true,
      "kill_proof": "src/OBSE/Script.cpp:111-132 — Script::AddVariable(TESForm*) has 0 callers anywhere in var/audit_tree/src/ (dormant under FP-004). For the companion check at src/OBSE/GameMenus.cpp:565-575 (GetInventoryItemByIndex), TESObjectREFR::GetInventoryItem (src/TESShared/TESObjectREFR.cpp:3961-3975) -> InventoryChanges::GetItembyIndex (src/TESShared/InventoryChanges.cpp:1688-1695) allocates via `new ItemChange()`, matching `delete item;` (identical to MagicItemAndIndex::~MagicItemAndIndex at src/Oblivion/Interface/Menus/MagicMenu.cpp:264)."
    },
    {
      "lead_id": "w8_1d2_1-L14",
      "status": "KILLED_STAGE2",
      "reason": "FP_MATCH",
      "fp_filter_id": "FP-004",
      "dormant_shunt": true,
      "kill_proof": "src/OBSE/Hooks_Input.cpp:515-549 — All 8 PluginAPI::* input wrappers have 0 callers across var/audit_tree/src/ and are not exposed by PluginManager::QueryInterface (src/OBSE/PluginManager.cpp:225-238; no input interface). Separately, InputPollFakeHandle -> SendMouseEvent(idxs) (Hooks_Input.cpp:375-396, 201-214) keeps idxs strictly within 0..7 (no memory-safety/OOB fault; only a button-swap logic quirk)."
    },
    {
      "lead_id": "w8_1d2_1-L15",
      "status": "KILLED_STAGE2",
      "reason": "GUARD_PROVEN",
      "fp_filter_id": "FP-004",
      "dormant_shunt": false,
      "kill_proof": "src/OBSE/GameMenus.cpp:478-509 — (1) MapMenu_GetSelectedMarker's sole caller Cmd_GetMapMenuMarkerRef_Execute (src/OBSE/Commands_Menu.cpp:1016-1022) guards on a live MapMenu*, which cannot exist without InterfaceManager::Instance(false, false) (FP-004). (2) MapMenu_GetMarkerIconX divides `float markerX /= UInt32 diff` (IEEE-754 float divss -> Inf/NaN, not integer #DE). (3) MagicItemAndIndexView (GameMenus.cpp:28-32) matches class MagicItemAndIndex (src/Oblivion/Interface/Menus/MagicMenu.cpp:256-267: ItemChange* pItem; SInt32 iIndex;) with identical x64 non-polymorphic layout."
    }
  ],
  "survived_packets": [
    "PKT-w81d21-01",
    "PKT-w81d21-02",
    "PKT-w81d21-03",
    "PKT-w81d21-04",
    "PKT-w81d21-05",
    "PKT-w81d21-06"
  ]
}
```

---

### Part 2: Self-Contained 7-Block Evidence Packets

---

## EVIDENCE_PACKET: PKT-w81d21-01

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81d21-01`
- **Merged Stage-1 Leads:** `["w8_1d2_1-L01", "w8_1d2_1-L10"]`
- **Playbook Rule & Axes:** `PB-004`, `PB-011` (`BUFFER_ARITHMETIC`, `OBSE_RUNTIME`)
- **Primary Location & Symbol:** `src/OBSE/GameAPI.cpp:635-935` (`ExtractFormattedString`), `src/OBSE/GameAPI.cpp:953-997` (`ExtractFormatStringArgs`), `src/OBSE/GameAPI.cpp:1193-1208` (`ShowCompilerError`)
- **Impact Class:** `HEAP_STACK_OVERFLOW` (plus `NULL_DEREF_CRASH` / uncaught C++ exception `std::terminate`)
- **`pr_relation`:** `NONE` *(Neither PR `#71` nor PR `#144` modifies `src/OBSE/GameAPI.cpp`; distinct from `S-23`/`G-169` which covers `ExpressionEvaluator::ConvertDefaultArg`.)*

### Block 2: Defect Claim & Violated Engine Invariant
OBSE format-string extraction (`ExtractFormattedString`) must never overflow the caller's `char[kMaxMessageLength]` (`0x4000` = `16,384`-byte) stack buffer, interpret untrusted `string_var` content as C `printf` specifiers, write past `double f[20]`, or throw an uncaught STL exception on valid script strings. In `src/OBSE/GameAPI.cpp`, four distinct defects break these invariants across 26 live OBSE commands (`PrintToConsole`, `sv_Construct`, `MessageEX`, `SetNameEx`, etc.):
1. Line 925 checks only `fmtString.length() < kMaxMessageLength - 2`, then executes unbounded `sprintf(buffer, fmtString.c_str(), f[0]..f[19])`; a tiny format string like `"%20000.0f"` expands past `16,384` bytes and smashes the caller's stack (`/GS` `0xC0000409`).
2. Lines 654-667 (`%z`/`%Z`) insert `StringFromStringVar(strID)` verbatim into `fmtString` without `ConvertLiteralPercents` and without advancing `strIdx`, enabling arbitrary C format-string injection (`%s`/`%n` dereferencing `double f[i] == 0.0` -> `0xC0000005`, or `%20000f` stack smash).
3. Line 648 calls `fmtString.at(strIdx + 1)` with no length check on a trailing `'%'`, throwing uncaught `std::out_of_range` (`std::terminate`).
4. Lines 894 and 918 write `f[argIdx++]` with no `argIdx < maxArgs` (20) bounds check; paired with `ExtractFormatStringArgs` line 972 (`SInt16 numArgs -= fmtStringPos + 1` with no non-negative guard, converting negative `SInt16` to `UInt32` `0xFFFFFFFF` in `ScriptFormatStringArgs`), `argIdx` can walk past `f[20]`. Companion `ShowCompilerError` (`:1204-1205`) also passes script-influenced `errorHeader` directly as the `fmt` argument to `Console_Print(errorHeader)` and `_MESSAGE(errorHeader)`.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

`src/OBSE/GameAPI.h:109`:
```cpp
const UInt32 kMaxMessageLength = 0x4000;
```

`src/OBSE/GameAPI.cpp:635-669` (`ExtractFormattedString` — trailing `%` throw and `%z` injection):
```cpp
bool ExtractFormattedString(FormatStringArgs& args, char* buffer)
{
	//extracts args based on format string, prints formatted string to buffer
	static const int maxArgs = 20;
	double f[maxArgs] = {0.0};
	UInt32 argIdx = 0;

	std::string fmtString = args.GetFormatString();
	UInt32 strIdx = 0;

	//extract args
	while ((strIdx = fmtString.find('%', strIdx)) != -1)
	{
		char argType = fmtString.at(strIdx+1);
		switch (argType)
		{
		case '%':										//literal %
			strIdx += 2;
			break;
		case 'z':
		case 'Z':										//string variable
			{
				fmtString.erase(strIdx, 2);
				double strID = 0;
				if (!args.Arg(args.kArgType_Float, &strID))
					return false;

				const char* toInsert = StringFromStringVar(strID);

				if (toInsert && toInsert[0])
					fmtString.insert(strIdx, toInsert);
			}
			break;
```

`src/OBSE/GameAPI.cpp:886-937` (`ExtractFormattedString` — unchecked `f[argIdx++]` and unbounded `sprintf`):
```cpp
		case 'x':											//hex
		case 'X':
			{
				double data = 0;
				if (!args.Arg(args.kArgType_Float, &data))
					return false;

				UInt64* hexArg = (UInt64*)(&f[argIdx++]);
				*hexArg = data;
				fmtString.erase(strIdx, 2);
				char width = 0;
				if (strIdx < fmtString.length())
				{
					if (isdigit(fmtString[strIdx]))	//single-digit width specifier optionally follows %x
					{
						width = fmtString[strIdx];
						fmtString.erase(strIdx, 1);
					}
				}
				fmtString.insert(strIdx, "%0llX");
				if (width)
					fmtString.insert(strIdx + 2, 1, width);
				strIdx++;
			}
			break;
		default:											//float
			{
				double data = 0;
				if (!args.Arg(args.kArgType_Float, &data))
					return false;

				f[argIdx++] = data;
				strIdx++;
			}
		}
	}
#pragma warning(push)	// disable warning about sprintf b/c we don't always know buf size, and debug builds will attempt to
#pragma warning(disable: 4996)	// fill unused portion of buffer with 0xFD
	if (fmtString.length() >= kMaxMessageLength - 2 || fmtString.length() == 0) {
		buffer[0] = '\0';
		return true;
	}
	else if (sprintf(buffer, fmtString.c_str(), f[0], f[1], f[2], f[3], f[4], f[5], f[6], f[7], f[8], f[9], f[10], f[11], f[12], f[13], f[14], f[15], f[16], f[17], f[18], f[19]) > 0)
	{
		return true;
	}
	else
		return false;
#pragma warning(pop)
}
```

`src/OBSE/GameAPI.cpp:953-997` (`ExtractFormatStringArgs` — signed `numArgs` underflow & `va_list` reuse):
```cpp
bool ExtractFormatStringArgs(UInt32 fmtStringPos, char* buffer, const ParamInfo * paramInfo, const char * scriptDataIn, UInt32& scriptDataOffset, Script * scriptObj, ScriptEventList * eventList, UInt32 maxParams, ...)
{
	va_list args;
	va_start(args, maxParams);

	UInt8	* scriptData = ((UInt8 *)scriptDataIn) + scriptDataOffset;
	SInt16	numArgs = *((SInt16 *)scriptData);
	scriptData += 2;

	if (numArgs < 0) {
		UInt32 offsetPtr = 0;
		bool bResult = ExtractArgsOverride::ExtractFormattedString(paramInfo, scriptData, scriptObj, eventList, offsetPtr, args,
			fmtStringPos, buffer, maxParams);
		if (!bResult) {
			DEBUG_PRINT("ExtractFormatStringArgs returns false");
		}
		return bResult;
	}

	numArgs -= fmtStringPos + 1;

	bool bExtracted = false;
	if (fmtStringPos > 0)
	{
		bExtracted = v_ExtractArgsEx(fmtStringPos, paramInfo, scriptData, scriptObj, eventList, args);
		if (!bExtracted)
			return false;
	}

	ScriptFormatStringArgs scriptArgs(numArgs, scriptData, scriptObj, eventList);
	bExtracted = ExtractFormattedString(scriptArgs, buffer);

	numArgs = scriptArgs.GetNumArgs();
	scriptData = scriptArgs.GetScriptData();
	//NOTE: if v_ExtractArgsEx was called above, passing args again in second call below = undefined behavior. Needs fixing.
	if (bExtracted && numArgs > 0)			//some optional normal params following format string params
	{
		if ((numArgs + fmtStringPos + 21) > maxParams)		//scripter included too many optional params - adjust to prevent crash
			numArgs = (maxParams - fmtStringPos - 21);

		bExtracted = v_ExtractArgsEx(numArgs, &(paramInfo[fmtStringPos + 21]), scriptData, scriptObj, eventList, args);
	}

	va_end(args);
	return bExtracted;
}
```

`src/OBSE/GameAPI.cpp:1193-1208` (`ShowCompilerError` format-string injection):
```cpp
void ShowCompilerError(ScriptLineBuffer* lineBuf, const char * fmt, ...)
{
	char errorHeader[0x400];
	UInt32 offset = sprintf_s(errorHeader, 0x400, "Error on line %d\n\n", lineBuf->uiLineNumber);

	va_list	args;
	va_start(args, fmt);

	char	errorMsg[0x200];
	vsprintf_s(errorMsg, 0x200, fmt, args);

	strcat_s(errorHeader, 0x400, errorMsg);
	Console_Print(errorHeader);
	_MESSAGE(errorHeader);

	va_end(args);
}
```

`src/OBSE/GameAPI.cpp:30-39` (`Console_Print`) & `src/OBSE/common/IDebugLog.h:108-115` (`_MESSAGE`):
```cpp
void Console_Print(const char* fmt, ...)
{
	char buf[0x400];
	va_list args;
	va_start(args, fmt);
	vsnprintf(buf, sizeof(buf) - 1, fmt, args);
	buf[sizeof(buf) - 1] = 0;
	va_end(args);
	Interface::PrintLine("%s", buf);
}
```
```cpp
inline void _MESSAGE(const char * fmt, ...)
{
	va_list args;

	va_start(args, fmt);
	gLog.Log(IDebugLog::kLevel_Message, fmt, args);
	va_end(args);
}
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Primary Sink | `ExtractFormattedString` (`src/OBSE/GameAPI.cpp:646-667,894,918,925-931`) | `NO` | Uses `sprintf` without `snprintf` cap; `.at(strIdx+1)` unguarded; `%z` lacks `ConvertLiteralPercents` and `strIdx += len`; `f[argIdx++]` lacks `< maxArgs` guard. |
| Wrapper Sink | `ExtractFormatStringArgs` (`src/OBSE/GameAPI.cpp:953-997`) | `NO` | `SInt16 numArgs -= fmtStringPos + 1` can underflow to `-1` -> `UInt32(0xFFFFFFFF)`; reuses `va_list args` if `fmtStringPos > 0`. |
| Wrapper Sink | `ExpressionEvaluator::ExtractFormatStringArgs` (`src/OBSE/ExpressionEvaluator.cpp:318-362`) | `NO` | Passes `OverriddenScriptFormatStringArgs` straight into `ExtractFormattedString(fmtArgs, fmtStringOut)` with all 4 bugs live. |
| Console/Script Callers (26 sites) | `Commands_Console.cpp:34,165,256`, `Commands_Game.cpp:196,211,372,405,842`, `Commands_Inventory.cpp:3702`, `Commands_Menu.cpp:580,583,587,733`, `Commands_String.cpp:37,48,129,195,277,468,517,574,658,727,778`, `Commands_TextInput.cpp:842,966` | `NO` | All 26 pass `fmtStringPos = 0` and `char[kMaxMessageLength]` (`0x4000`); directly reachable from interactive console (`PrintToConsole`) and mod scripts (`sv_Construct`, `MessageEX`, etc.). |
| Companion Sink | `ShowCompilerError` (`src/OBSE/GameAPI.cpp:1193-1208`) | `NO` | Passes `errorHeader` (containing formatted script error text via `ScriptUtils.cpp:57,78`) as `fmt` to `Console_Print` and `_MESSAGE`. |
| Thread | Main Thread (`ScriptRunner::Run` / Console / `RunScriptLine`) | `N/A` | Single-threaded deterministic crash on console command or mod script execution. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **Witness A (1-line console stack smash via `sprintf`):**
  - **T0:** In `Oblivion64.exe`, open console and run `PrintToConsole "%20000.0f" 1` (or `sv_Construct "%20000.0f" 1`).
  - **T1:** `Cmd_PrintToConsole_Execute` (`src/OBSE/Commands_Console.cpp:30-34`) allocates `char buffer[kMaxMessageLength]` (`16,384` bytes on stack) and calls `ExtractFormatStringArgs(0, buffer, ...)`.
  - **T2:** `ExtractFormattedString` (`src/OBSE/GameAPI.cpp:912-919`) parses `"%20000.0f"` under `default:`, stores `f[0] = 1.0`, leaves `fmtString = "%20000.0f"` (length `9 < 16382`).
  - **T3:** `GameAPI.cpp:929` executes `sprintf(buffer, "%20000.0f", 1.0, ...)`, writing `20,001` bytes into `buffer[16384]`, overwriting `3,617` bytes past the stack frame -> deterministic `/GS` `0xC0000409` crash.
- **Witness B (1-line console `std::out_of_range` crash):**
  - **T0:** Open console and run `PrintToConsole "100%"`.
  - **T1:** `ExtractFormattedString` (`GameAPI.cpp:646-648`) finds `'%'` at `strIdx = 3` (`length == 4`), calls `fmtString.at(4)`, throwing uncaught `std::out_of_range` -> `std::terminate()`.
- **Witness C (`%z` format-string injection `0xC0000005`):**
  - **T0:** Script constructs `let s := "%s"` (or `sv_Construct "%%s"`), then executes `PrintToConsole "%z" s`.
  - **T1:** `GameAPI.cpp:654-667` erases `"%z"` and inserts `"%s"` at `strIdx = 0` without escaping `%` or advancing `strIdx`.
  - **T2:** Next iteration matches `'%s'` under `default:`, tries `args.Arg(kArgType_Float)` (if a dummy second arg `0` is passed, `f[0] = 0.0`), then `sprintf(buffer, "%s", 0.0, ...)` passes `NULL` to `%s` -> deterministic `0xC0000005` crash (or with `let s := "foo%n"` / `let s := "%20000f"`, stack overflow or write AV).

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:**
  - `GameAPI.cpp:741,771`: `%n`/`%N` and `%c`/`%C` properly call `ConvertLiteralPercents(&strName)` AND `strIdx += strName.length()` — proving `%z`/`%Z` (`:654-667`) and `%k`/`%K` (`:786`) omitted the exact same protection.
  - `GameAPI.cpp:795-796` (`%p`/`%P`): `char pronounType = fmtString[strIdx]; fmtString.erase(strIdx, 1);` reads `'\0'` and safely no-ops `erase` on trailing `"%p"`, whereas line 648 uses `.at(strIdx + 1)` which throws.
  - `GameAPI.cpp:1193-1208` (`ShowCompilerError`): passes non-constant `errorHeader` to `Console_Print(errorHeader)` and `_MESSAGE(errorHeader)` instead of `"%s"`.
- **Sink Call-Site Siblings:**
  - All 26 `ExtractFormatStringArgs` command callers (`Commands_Console.cpp`, `Commands_Game.cpp`, `Commands_Inventory.cpp`, `Commands_Menu.cpp`, `Commands_String.cpp`, `Commands_TextInput.cpp`) plus `OBSEScriptInterface::ExtractFormatStringArgs` (`PluginManager.cpp:79`) share `ExtractFormattedString`.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- **Counter-argument 1 (`ExtractFormatStringArgs` `va_list` reuse & `numArgs` underflow):** All 26 in-tree callers pass `fmtStringPos = 0`, so the `if (fmtStringPos > 0)` double-`va_list` branch (`GameAPI.cpp:975-993`) is unreachable from built-in commands (only reachable via `OBSEScriptInterface` if an extension passes `fmtStringPos > 0`). Similarly, `FORMAT_STRING_PARAMS` (`ParamInfos.h:111`) marks param 0 required (`0`), so standard compiled scripts normally emit `numArgs >= 1`; `numArgs == 0` underflow requires a malformed/handcrafted bytecode chunk or `0`-arg call bypassing compile checks.
- **Counter-argument 2 (`f[argIdx++]` > 20):** Under normal `Cmd_Default_Parse` with `FORMAT_STRING_PARAMS` (`1` format string + `20` optional floats), `numArgs <= 20`, so `argIdx` reaches at most `20` unless `numArgs` underflows or an expression-parsed/override command supplies > 20 args.
- **Unrefuted core:** Witnesses A (`sprintf` `%20000.0f` stack smash), B (trailing `'%'` `std::out_of_range` crash), and C (`%z` unescaped format-string injection into `sprintf`) are 100% reachable in 1 line from the vanilla `Oblivion64.exe` console and normal OBSE mod scripts with zero preconditions.

---

## EVIDENCE_PACKET: PKT-w81d21-02

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81d21-02`
- **Merged Stage-1 Leads:** `["w8_1d2_1-L02"]`
- **Playbook Rule & Axes:** `PB-004`, `PB-011` (`BUFFER_ARITHMETIC`, `OBSE_RUNTIME`)
- **Primary Location & Symbol:** `src/OBSE/GameAPI.cpp:367-391` (`v_ExtractArgsEx`, `case kParamType_String`)
- **Impact Class:** `HEAP_STACK_OVERFLOW`
- **`pr_relation`:** `NONE` *(Untouched by PR `#71` and PR `#144`; distinct from `S-23`/`G-169` which covers `ExpressionEvaluator::ConvertDefaultArg`.)*

### Block 2: Defect Claim & Violated Engine Invariant
String parameter extraction in `v_ExtractArgsEx` (`src/OBSE/GameAPI.cpp:367-391`) must bound the bytes written into caller-supplied fixed `char[256]` stack/object buffers. Unlike `OBSEHooks::ResolveStringArg` (`GameAPI.cpp:335`, which clamps resolved `string_var` copies to `len < 0x100` for the vanilla `Script::ParseParameters` path), `v_ExtractArgsEx` executes two completely unbounded `memcpy` calls into `char* out`: first copying `UInt16 len` bytes from script bytecode (`:377`), and second copying `strlen(resolved) + 1` bytes from any resolved `"$strVar"` `StringVar` (`:385-387`), which routinely exceeds `256` bytes (up to `16,384`+ bytes). At least 7 live OBSE command paths pass `char[256]` stack/struct buffers to `ExtractArgsEx`, yielding deterministic `/GS` stack smashes (`0xC0000409`) or adjacent-pointer corruption (`ChangeValueState`/`ChangeMagicValue`).

### Block 3: Verbatim Primary & Multi-Hop Code Slices

`src/OBSE/GameAPI.cpp:367-391` (`v_ExtractArgsEx` — unbounded `memcpy` on bytecode string & resolved `$strVar`):
```cpp
		switch(info->eParamType)
		{
			case kParamType_String:
			{
				char	* out = va_arg(args, char *);

				UInt16	len = *((UInt16 *)scriptData);
				scriptData += 2;

				memcpy(out, scriptData, len);
				scriptData += len;

				out[len] = 0;

				const char* resolved = ResolveStringArgument(eventList, out);
				if (resolved != out)
				{
					UInt32 resolvedLen = strlen(resolved);
					memcpy(out, resolved, resolvedLen);
					out[resolvedLen] = 0;
				}
			}
			break;
```

`src/OBSE/GameAPI.cpp:330-338` (contrast: `OBSEHooks::ResolveStringArg` checks `len < 0x100`):
```cpp
				StringVar* strVar = g_StringMap.Get(var->fValue);
				if (strVar)
				{
					auto [string, len] = strVar->GetCString();
					if (len < 0x100)	// the game's string buffers are 0x200 bytes
						strcpy_s(dest, len + 1, string);
				}
```

`src/OBSE/Commands_Inventory.cpp:2432-2437, 2463-2468, 2505-2510, 2531-2536` (fixed 256-byte stack buffers):
```cpp
static bool Cmd_SetName_Execute(COMMAND_ARGS)
{
	TESForm* form = NULL;
	char	string[256];

	ExtractArgsEx(paramInfo, arg1, opcodeOffset, scriptObj, eventList, &string, &form);
```
```cpp
static bool Cmd_CompareName_Execute(COMMAND_ARGS)
{
	TESForm* form = NULL;
	char	textArg[256];

	ExtractArgsEx(paramInfo, arg1, opcodeOffset, scriptObj, eventList, &textArg, &form);
```
```cpp
static bool Cmd_ModName_Execute(COMMAND_ARGS)
{
	TESForm* form = NULL;
	char	string[256];

	ExtractArgsEx(paramInfo, arg1, opcodeOffset, scriptObj, eventList, &string, &form);
```
```cpp
static bool Cmd_AppendToName_Execute(COMMAND_ARGS)
{
	TESForm* form = NULL;
	char	string[256];

	ExtractArgsEx(paramInfo, arg1, opcodeOffset, scriptObj, eventList, &string, &form);
```

`src/OBSE/Commands_Inventory.cpp:2608-2626` (`PathFunc_Execute` — `SetModelPath`, `SetIconPath`, `ModModelPath`, etc.):
```cpp
static bool PathFunc_Execute(COMMAND_ARGS, UInt32 whichValue, EMode mode)
{
	result = 0;

	TESForm* targetForm = NULL;
	TESForm* srcForm = NULL;
	char textArg[256] = { 0 };

	if (mode == kCopy) {
		ExtractArgsEx(paramInfo, arg1, opcodeOffset, scriptObj, eventList, &srcForm, &targetForm);
		if (!srcForm) return true;
		srcForm = TryGetREFRParent(srcForm);
	} else if (mode == kGet) {
		ExtractArgsEx(paramInfo, arg1, opcodeOffset, scriptObj, eventList, &targetForm);
	}
	else {
		ExtractArgsEx(paramInfo, arg1, opcodeOffset, scriptObj, eventList, &textArg, &targetForm);
		if (textArg[0] == '\0') return true;
	}
```

`src/OBSE/Commands_Magic.cpp:813-821, 902-907` (`ChangeMagicValue::m_stringVal[256]` immediately precedes `TESForm* m_form` & `Script* m_script`):
```cpp
private:
	char m_stringVal[256];
	TESForm* m_form = NULL;
	UInt32 m_whichValue;
	float m_floatVal;
	UInt32 m_integerVal;
	bool m_bForMod;
	Script* m_script = NULL;
};
```
```cpp
	ChangeMagicValue cmv(whichValue, bForMod, scriptObj);
	bool bArgsExtracted = false;
	bool bChangeScript = (whichValue == kMagic_EffectScript);
	if (whichValue == kMagic_EffectScriptName) {
		bArgsExtracted = ExtractArgsEx(paramInfo, arg1, opcodeOffset, scriptObj, eventList, cmv.StringPtr(), &form, &whichEffect);
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Primary Sink | `v_ExtractArgsEx` (`src/OBSE/GameAPI.cpp:367-391`) | `NO` | Unbounded `memcpy(out, scriptData, len)` and unbounded `memcpy(out, resolved, resolvedLen)` + `out[resolvedLen] = 0`. |
| Wrapper | `ExtractArgsEx` (`src/OBSE/GameAPI.cpp:940-950`) | `NO` | Reads `UInt16 numArgs` and calls `v_ExtractArgsEx`. |
| Callers (stack `char[256]`) | `Cmd_SetName_Execute`, `Cmd_CompareName_Execute`, `Cmd_ModName_Execute`, `Cmd_AppendToName_Execute`, `PathFunc_Execute` (`src/OBSE/Commands_Inventory.cpp:2437,2468,2510,2536,2624`) | `NO` | All pass 256-byte stack buffers; overflow directly smashes `/GS` cookie and return address. |
| Callers (struct `char[256]`) | `ChangeObjectValue_Execute` (`src/OBSE/Commands_Inventory.cpp:1511,2047`), `ChangeNthEffectItem_Execute` (`src/OBSE/Commands_Magic.cpp:814,906`) | `NO` | `m_stringVal[256]` is first member; overflow corrupts adjacent `TESForm*`/`MagicItem*`/`Script*` pointers before hitting stack cookie. |
| Non-Vulnerable Contrast | `Cmd_IsPluginInstalled_Execute` / `Cmd_GetPluginVersion_Execute` (`src/OBSE/PluginManager.cpp:403,416`) | `PARTIAL` | Call `ExtractArgs` (`Script::ParseParameters`), whose `OBSEHooks::ResolveStringArg` (`GameAPI.cpp:335`) guards `len < 0x100` (though raw bytecode `sSize` in `TESScript.cpp:1732` is still unguarded against `char[256]`). |
| Thread | Main Thread (`ScriptRunner::Run`) | `N/A` | Single-threaded deterministic stack smash. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** An OBSE script creates a 300-character `string_var` via `let s := sv_Construct "%300.0f" 1` (or `sv_Insert` / `SetName` with a >255-byte string literal compiled by CSE/OBSE).
- **T1:** The script executes `player.SetName "$s"` (or `CompareName "$s" Gold001`, `SetModelPath "$s" IronLongsword`, `SetNthEffectItemScriptName "$s" ...`).
- **T2:** `Cmd_SetName_Execute` (`src/OBSE/Commands_Inventory.cpp:2435-2437`) allocates `char string[256]` on the stack and calls `ExtractArgsEx(..., &string, &form)`.
- **T3:** `v_ExtractArgsEx` (`src/OBSE/GameAPI.cpp:382-387`) resolves `"$s"` via `ResolveStringArgument(eventList, out)` to the 300-byte `StringVar` buffer and executes `memcpy(out, resolved, 300); out[300] = 0;`.
- **T4:** `45` bytes overwrite past `string[256]` into saved registers / `/GS` security cookie -> deterministic `0xC0000409` (`STATUS_STACK_BUFFER_OVERRUN`) on function return (or pointer corruption in `ChangeMagicValue`/`ChangeValueState`).

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:**
  - `src/OBSE/ExpressionEvaluator.cpp:458` (`ConvertDefaultArg` `kParamType_String` unbounded `strcpy` — already confirmed and promoted as `G-169` / `S-23`).
  - `src/TESShared/TESScript.cpp:1731-1736` (`Script::ParseParameters` `SCRIPT_PARAM_STRING`): calls `memcpy(pOut, apCompiledParams + auiOffset, sSize)` without a destination capacity; `OBSEHooks::ResolveStringArg` guards `$var` at `len < 0x100`, so `PluginManager.cpp:403,416` (`char pluginName[256]`) is protected from `$var` expansion (though not from >255-byte raw bytecode literals).
- **Sink Call-Site Siblings:**
  - `Commands_Inventory.cpp:2047` (`ChangeValueState::m_stringVal[256]`), `:2437` (`SetName`), `:2468` (`CompareName`), `:2510` (`ModName`), `:2536` (`AppendToName`), `:2624` (`PathFunc_Execute`), `Commands_Magic.cpp:906` (`ChangeMagicValue::m_stringVal[256]`).

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- **Counter-argument 1 (Compiler literal length limit):** The vanilla CS/script compiler caps inline string literals in `.esp` bytecode (typically `<= 511` bytes per line, still `> 256`!). Even if a literal were `< 256`, the `"$strVar"` resolution path at `GameAPI.cpp:382-387` completely bypasses compiler literal length limits because `StringVar` length is unconstrained (`sv_Construct` / `sv_Insert` / `let s := s + s`), making the 256-byte stack overflow trivially reachable from any normal OBSE script.
- **Counter-argument 2 (Overlap with `S-23`/`G-169`):** `G-169` (`ExpressionEvaluator::ConvertDefaultArg`) is ONLY hit when arguments are compiled with OBSE's expression parser (`numArgs < 0`, e.g., `eval` or `begin _gamemode`). Standard OBSE scripts calling `SetName "$s"` / `CompareName "$s"` hit `v_ExtractArgsEx` (`GameAPI.cpp:367-391`) directly with `numArgs >= 0` — a completely separate code path that remains vulnerable even after `G-169` is fixed.

---

## EVIDENCE_PACKET: PKT-w81d21-03

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81d21-03`
- **Merged Stage-1 Leads:** `["w8_1d2_1-L03"]`
- **Playbook Rule & Axes:** `PB-011`, `PB-001`, `PB-009` (`OBSE_RUNTIME`, `RAW_PTR_LIFETIME`, `ITERATOR_INVALIDATION`)
- **Primary Location & Symbol:** `src/OBSE/Loops.cpp:135-242` (`ContainerIterLoop`), `src/OBSE/Loops.cpp:24-103` (`ArrayIterLoop`), `src/OBSE/Loops.cpp:244-298` (`LoopManager`)
- **Impact Class:** `UAF_CRASH`
- **`pr_relation`:** `NONE` *(Cleanly distinct from `S-24` / `RIP-033` — see Block 2 & Block 6. Untouched by PR `#71` and `#144`.)*

### Block 2: Defect Claim & Violated Engine Invariant
OBSE `ForEach` loops (`ContainerIterLoop` and `ArrayIterLoop`) and `LoopManager` must not dereference freed `ExtraDataList*`/`ItemChange*` container nodes, freed `InventoryReference*` objects, or freed `SCRIPT_LOCAL*` variables. Two concrete UAF defects exist in `src/OBSE/Loops.cpp` independent of `S-24` (`InventoryReference` internal sibling-pointer / `DoDeferredDelete` ordering):
1. **Stale container snapshot in `ContainerIterLoop::m_elements` (`Loops.cpp:150-183, 213-227`):** The constructor eagerly snapshots raw `ItemChange*` and `ExtraDataList*` pointers for every stack in the container into `std::vector<IRefData> m_elements`, and each subsequent `Loop` iteration passes the next snapshot into `m_invRef->SetData(m_elements[m_iterIndex])`. `InventoryReference::SetData` (`InventoryReference.cpp:200-217`) unconditionally calls `xList->CopyList(m_data.xData)` **without calling `Validate()`** (even if `RIP-033`'s `bValidate = false` were changed to `true`!). Any loop body that mutates the container (`RemoveItem`, `Drop`, `EquipItem`, `RemoveMe`, or `DeleteReference` on another stack) frees `ExtraDataList*` / `ItemChange*` entries still queued in `m_elements`, triggering deterministic UAF on the next iteration.
2. **Orphaned `LoopManager::m_loops` entries on `Return` / runtime error (`Loops.cpp:244-298`, `TESScriptRunManager.cpp:149-159`):** `LoopManager` is a per-thread singleton whose `m_loops` stack is only popped by `Break` or normal loop exhaustion — never on `FLOW_RETURN`, script error, `LoadGame`, or `NewGame`. When a script executes `Return` inside `ForEach`, `ContainerIterLoop` remains on `m_loops` past end-of-frame where `OBSEHooks::OnFrame()` -> `InventoryReference::Clean()` (`obse.cpp:64-65`) deletes `m_invRef`; later `Break`/`Loop` or teardown deletes the orphaned `ContainerIterLoop`, calling `m_invRef->Release()` (`Loops.cpp:239`) on the **freed `InventoryReference*`** and writing `*m_refVar` (`:240`) / `*m_iterVar` (`:102`) into potentially freed `ScriptLocals` memory.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

`src/OBSE/Loops.cpp:99-103, 135-186` (`ArrayIterLoop::~ArrayIterLoop` & `ContainerIterLoop` raw snapshot):
```cpp
ArrayIterLoop::~ArrayIterLoop()
{
	//g_ArrayMap.RemoveReference(&m_iterID, 0xFF);
	g_ArrayMap.RemoveReference(&m_iterVar->fValue, m_modIndex);
}
```
```cpp
ContainerIterLoop::ContainerIterLoop(const ForEachContext* context)
{
	using namespace InvUtil;
	TESObjectREFR* contRef = (TESObjectREFR*)LookupFormByID(context->sourceID);
	m_refVar = context->var;
	m_iterIndex = 0;
	m_invRef = InventoryReference::CreateInventoryRef(contRef, InventoryReference::Data(), false);
	TESContainer* cont = GetBaseContainer(contRef);
	if (cont) {
		// base container counts; entries in the changes adjust them
		std::map<TESForm*, SInt32> baseContainer;
		for (BSSimpleList<ContainerObject*>* n = BaseObjects(cont); n; n = n->GetNext()) {
			ContainerObject* obj = n->GetItem();
			if (obj && obj->pObj && obj->pObj->GetFormType() != LVLI_ID)
				baseContainer[(TESForm*)obj->pObj] += obj->i_count;
		}
		InventoryChanges* xChanges = GetChanges(contRef);
		if (xChanges) {
			for (EntryList* n = xChanges->pListofChanges; n; n = n->GetNext()) {
				ItemChange* entry = n->GetItem();
				if (!entry)
					continue;
				TESForm* form = EntryType(entry);
				SInt32 countExtraData = EntryCount(entry);
				if (countExtraData < 0) {
					baseContainer[form] += countExtraData;
					continue;
				}
				bool isFromBaseCont = false;
				if (baseContainer.contains(form)) {
					countExtraData += baseContainer[form];
					baseContainer[form] = 0;
					isFromBaseCont = true;
				}
				// each extra list is its own stack
				for (XList* x = EntryExtend(entry); x; x = x->GetNext()) {
					if (ExtraDataList* xData = x->GetItem()) {
						countExtraData -= GetCountForExtraDataList(xData);
						m_elements.push_back(IRefData(form, entry, xData, isFromBaseCont));
					}
				}
				if (countExtraData > 0)		// items not tied to an extra list
					m_elements.push_back(IRefData(form, entry, countExtraData, isFromBaseCont));
			}
		}
		for (auto& elem : baseContainer)
			if (elem.second > 0)
				m_elements.push_back(IRefData(elem.first, nullptr, elem.second));
	}
	SetIterator();
}
```

`src/OBSE/Loops.cpp:213-242` (`SetIterator`, `Update`, `~ContainerIterLoop`):
```cpp
bool ContainerIterLoop::SetIterator()
{
	TESObjectREFR* refr = m_invRef->GetRef();
	if (m_iterIndex < m_elements.size() && refr) {
		m_invRef->SetData(m_elements[m_iterIndex]);
		*((UInt64*)&m_refVar->fValue) = refr->GetFormID();
		return true;
	}
	else {
		// loop ends, ref will shortly be invalid so zero out the var
		m_refVar->fValue = 0;
//		m_invRef->SetData(IRefData(nullptr, nullptr, nullptr)); /*Reference released in the destructor*/
		return false;
	}
}

bool ContainerIterLoop::Update(COMMAND_ARGS)
{
	DEBUG_PRINT("Script %08X Loop", scriptObj->GetFormID());
	UnsetIterator();
	m_iterIndex++;
	return SetIterator();
}

ContainerIterLoop::~ContainerIterLoop()
{
	m_elements.clear();
	m_invRef->Release();    //Execute Deferred actions after the loop ended. Real Time Pickpocketing rely on this.
	m_refVar->fValue = 0;
}
```

`src/OBSE/InventoryReference.cpp:200-217, 299-307` (`SetData` unconditionally dereferences `m_data.xData`; `Clean` deletes `m_invRef`):
```cpp
bool InventoryReference::SetData(Data data)
{
	if (IR_WriteAllRef)
		WriteRefDataToContainer();
	m_bRemoved = false;
	m_tempRef->SetObjectReference((TESBoundObject*)data.type);
	m_data = data;
	ClearList(m_backupList);
	ExtraDataList* xList = m_tempRef->GetExtra();
	ClearList(xList);
	if (!m_data.xData && m_data.type) {
		if (m_data.count > 1)
			AddCount(xList, m_data.count);
	}
	else if (m_data.xData) {
		xList->CopyList(m_data.xData);
		m_backupList->CopyList(m_data.xData);
	}
	return true;
}
```
```cpp
void InventoryReference::Clean()
{
	for (auto iter = s_refmap.begin(); iter != s_refmap.end();) {
		InventoryReference* ir = iter->second;
		iter = s_refmap.erase(iter);
		delete ir;
	}
	releaseNonDeferred = true;
}
```

`src/OBSE/Loops.cpp:261-298` (`LoopManager::Break` / `Continue` — only pop paths):
```cpp
bool LoopManager::Break(ScriptExecutionState* state, COMMAND_ARGS)
{
	if (!m_loops.size())
		return false;

	LoopInfo* loopInfo = &m_loops.top();

	RestoreStack(state, &loopInfo->ipInfo);
	// OBSE added this to the runner's data offset; the runner applies it after the line
	state->AddDataDelta(loopInfo->endIP - opcodeOffset);

	delete loopInfo->loop;

	m_loops.pop();

	return true;
}

bool LoopManager::Continue(ScriptExecutionState* state, COMMAND_ARGS)
{
	if (!m_loops.size())
		return false;

	LoopInfo* loopInfo = &m_loops.top();

	if (!loopInfo->loop->Update(PASS_COMMAND_ARGS))
	{
		Break(state, PASS_COMMAND_ARGS);
		return true;
	}

	RestoreStack(state, &loopInfo->ipInfo);
	state->AddDataDelta(loopInfo->ipInfo.ip - opcodeOffset);

	return true;
}
```

`src/TESShared/TESScriptRunManager.cpp:149-160` (`FLOW_RETURN` exits without unwinding `LoopManager`):
```cpp
            if (eNextExp == FLOW_RETURN)
                break;
            if (!pRefObject)
                pRefObject = apOwnerObject;
            if (!EvaluateLine(apScript, eNextExp, pRefObject, iLineSize, uiDataOffset, iSkipLines, iCurrentLine, 0, 0))
            {
                if (abIsPartialScript)
                    Repro::OnCommandFailure(apScript);
                bbadscript = true;
                break;
            }
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Entry Caller | `Cmd_ForEach_Execute` (`src/OBSE/Commands_General.cpp:128-156`) | `NO` | Allocates `ContainerIterLoop` / `ArrayIterLoop` and pushes onto `LoopManager::GetSingleton()`. |
| Snapshot Site | `ContainerIterLoop::ContainerIterLoop` (`src/OBSE/Loops.cpp:135-185`) | `NO` | Stores raw `ItemChange*` + `ExtraDataList*` in `m_elements`; passes `bValidate = false` to `CreateInventoryRef`. |
| Mutation Sink | `ContainerIterLoop::Update` -> `SetIterator` -> `InventoryReference::SetData` (`Loops.cpp:217`, `InventoryReference.cpp:212-214`) | `NO` | Dereferences `m_data.xData` via `CopyList` with zero liveness validation; `InvalidateInventoryRefs` only marks `m_bRemoved`, never removes freed pointers from `m_elements`. |
| Early Exit Sink | `ScriptRunner::Run` `FLOW_RETURN` / error (`TESScriptRunManager.cpp:149-159`) | `NO` | Exits script without popping `LoopManager::m_loops`. |
| Frame Eviction Sink | `OBSEHooks::OnFrame` -> `InventoryReference::Clean` (`src/OBSE/obse.cpp:64-65`, `InventoryReference.cpp:299-307`) | `NO` | Deletes `m_invRef` while orphaned `ContainerIterLoop` still sits in `LoopManager::m_loops`. |
| Teardown Deref | `~ContainerIterLoop` (`Loops.cpp:239-240`) / `~ArrayIterLoop` (`Loops.cpp:102`) | `NO` | Calls `m_invRef->Release()` on freed `InventoryReference*` and dereferences `m_refVar` / `m_iterVar`. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **Witness A (In-loop container mutation `ExtraDataList*` UAF):**
  - **T0:** Player holds two distinct non-default stacks (e.g., two damaged/enchanted weapons `W1` and `W2` with separate `ExtraDataList*` nodes in `InventoryChanges`).
  - **T1:** Script runs `ForEach rIter <- player` -> `ContainerIterLoop::ContainerIterLoop` (`Loops.cpp:173`) pushes `(W1, entry1, xData1)` and `(W2, entry2, xData2)` into `m_elements`.
  - **T2:** On iteration 0 (`W1`), loop body executes `player.RemoveItem W2 1` (removing & freeing `xData2` and `entry2`).
  - **T3:** `Loop` invokes `ContainerIterLoop::Update` -> `SetIterator` (`Loops.cpp:217`) -> `m_invRef->SetData(m_elements[1])`.
  - **T4:** `InventoryReference::SetData` (`InventoryReference.cpp:212-214`) calls `xList->CopyList(m_data.xData)` on freed `xData2` -> deterministic `0xC0000005` UAF under `--guard-heap 1`.
- **Witness B (`Return` inside `ForEach` -> cross-frame `m_invRef` UAF):**
  - **T0:** Script runs `ForEach rIter <- player` and executes `Return` inside the loop body.
  - **T1:** `ScriptRunner::Run` (`TESScriptRunManager.cpp:149-150`) breaks out of the script without popping `LoopManager::m_loops`; `ContainerIterLoop` remains on `m_loops` holding `m_invRef`.
  - **T2:** End of frame: `OBSEHooks::OnFrame()` -> `InventoryReference::Clean()` (`obse.cpp:64-65`) deletes `m_invRef`.
  - **T3:** Next frame (or when any script reaches a `Break`/`Loop`, or thread exits via `ThreadLocalData::DeInit`), `LoopManager` calls `Continue`/`Break` -> `m_invRef->GetRef()` (`Loops.cpp:215`) or `delete loopInfo->loop` -> `m_invRef->Release()` (`Loops.cpp:239`) on the freed `InventoryReference*` -> deterministic `0xC0000005` UAF under `--guard-heap 1`.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:**
  - `S-24` (`RIP-033` / `RIP-034`): covers `InventoryReference` internal `s_refmap` sibling invalidation and `OnFrame` `DoDeferredDelete` ordering; `PKT-w81d21-03` documents the distinct `Loops.cpp` `m_elements` snapshot UAF and `LoopManager` `Return`-leak UAF.
  - `ArrayIterLoop` (`Loops.cpp:24-103`): shares the exact `LoopManager` `Return`-leak hazard (`m_iterVar` raw `SCRIPT_LOCAL*` dereferenced in `~ArrayIterLoop` at `:102` after the owning script's `ScriptLocals` is destroyed on `LoadGame`/ref delete).
  - `WhileLoop` (`Loops.cpp:300-316`): also leaks on `LoopManager::m_loops` upon `Return`, corrupting subsequent loops' `Break`/`Loop` stack pairing!
- **Sink Call-Site Siblings:**
  - `TESScriptRunManager.cpp:149-159` (`FLOW_RETURN` and `bbadscript` exit paths) lacks any `OBSEHooks` cleanup for `LoopManager` (same root gap as `PKT-w81d21-05` for `ExtractArgsOverride::s_stack`).

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- **Refuted Stage-1 sub-claims (explicitly narrowed out):**
  1. `Loops.cpp:138` `(TESObjectREFR*)LookupFormByID(context->sourceID)` cannot receive a non-REFR form because `Eval_In` (`src/OBSE/ScriptUtils.cpp:995-998`) already enforces `OBLIVION_CAST(form, TESForm, TESObjectREFR)` before creating `ForEachContext`.
  2. `m_invRef` cannot be `NULL` immediately after construction because `InventoryReference::CreateInventoryRef` (`InventoryReference.cpp:129-135`) returns `new InventoryReference(...)` unconditionally.
- **Counter-argument to Witness A:** If a script uses only `rIter.RemoveMeIR` (deferred action on the current item), `m_elements[i+1]` is not freed until `Release()`. However, vanilla `RemoveItem`, `RemoveAllItems`, `Drop`, `EquipItem` (which splits/merges `ExtraDataList` stacks), or deleting another container item executes immediately inside the loop body and frees queued `m_elements` nodes before the next iteration.

---

## EVIDENCE_PACKET: PKT-w81d21-04

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81d21-04`
- **Merged Stage-1 Leads:** `["w8_1d2_1-L04", "w8_1d2_1-L05"]`
- **Playbook Rule & Axes:** `PB-001`, `PB-011` (`RAW_PTR_LIFETIME`, `OBSE_RUNTIME`)
- **Primary Location & Symbol:** `src/OBSE/GameMenus.cpp:579-663` (`s_lastTransactionItem`, `s_transactionHistories[2]`, `s_lastUsedSigilStone`, `s_lastEnchantedSigilStoneItem`, `s_lastCreatedSigilStoneItem`), `src/OBSE/Hooks_Gameplay.cpp:9-12` (`g_LastEnchantedItem`, `g_LastCreatedSpell`, `g_LastCreatedPotion`, `g_LastUniqueCreatedPotion`)
- **Impact Class:** `UAF_CRASH`
- **`pr_relation`:** `NONE` *(Neither PR `#71` nor PR `#144` touches `GameMenus.cpp` or `Hooks_Gameplay.cpp`.)*

### Block 2: Defect Claim & Violated Engine Invariant
Any raw `TESForm*` or `TESObjectREFR*` cached in static/global OBSE hook state MUST be nulled whenever the pointee is deleted, evicted by `pcb` / `UnLoadAllTempData`, or purged by `TESSaveLoadGame::DeleteCreatedBaseObjects()` on `LoadGame` / `NewGame`. Nine raw pointers across `src/OBSE/GameMenus.cpp` (5 pointers) and `src/OBSE/Hooks_Gameplay.cpp` (4 pointers) cache dynamically created `0xFFxxxxxx` forms (enchanted items, custom spells, custom potions, sigil-stone enchanted items) and live barter participants (`buyer`, `seller`, `item`) with **zero clear or scrub logic anywhere in the codebase**. Loading any savegame or starting a new game frees every `0xFFxxxxxx` created base form via `DeleteCreatedBaseObjects()`, leaving these globals dangling; any subsequent OBSE script/console query (`GetLastCreatedPotion`, `GetLastEnchantedItem`, `GetLastCreatedSpell`, `GetLastSigilStoneCreatedItem`, `GetLastTransactionItem`, `GetTransactionInfo`) immediately dereferences freed memory (`->GetFormID()`).

### Block 3: Verbatim Primary & Multi-Hop Code Slices

`src/OBSE/Hooks_Gameplay.cpp:9-12` & `src/OBSE/EventManager.cpp:1171-1189` (write sites for 4 dynamic-form globals):
```cpp
TESForm* g_LastEnchantedItem = nullptr;
TESForm* g_LastCreatedSpell = nullptr;
TESForm* g_LastCreatedPotion = nullptr;
TESForm* g_LastUniqueCreatedPotion = nullptr;
```
```cpp
void OBSEHooks::ItemCreated(UInt32 kind, TESForm* form, bool isNew)
{
	switch (kind) {
		case kCreated_Enchanted:
			g_LastEnchantedItem = form;
			EventManager::HandleEvent(EventManager::kEventID_OnEnchant, form, NULL);
			break;
		case kCreated_Spell:
			g_LastCreatedSpell = form;
			EventManager::HandleEvent(EventManager::kEventID_OnCreateSpell, form, NULL);
			break;
		case kCreated_Potion:
			g_LastCreatedPotion = form;
			if (isNew)
				g_LastUniqueCreatedPotion = form;
			EventManager::HandleEvent(EventManager::kEventID_OnCreatePotion, form, (void*)(uintptr_t)(isNew ? 1 : 0));
			break;
	}
}
```

`src/OBSE/GameMenus.cpp:579-663` (5 static raw `TESForm*`/`TESObjectREFR*` caches with zero clear hooks):
```cpp
static TESForm* s_lastTransactionItem = NULL;
static UInt32 s_lastTransactionQuantity = 0;

// scripts that have been told about the most recent transaction
static std::set<UInt32> s_transactionInformedScripts[2];

static TransactionInfo s_transactionHistories[2] =
{
	{ NULL, NULL, NULL, 0, 0 },
	{ NULL, NULL, NULL, 0, 0 }
};

static void DoBuySell(eTransactionType type, ContainerMenu* menu, TESForm* item, TESObjectREFR* seller, UInt32 price)
{
	// GetLastTransactionItem/Quantity
	s_lastTransactionItem = item;
	s_lastTransactionQuantity = ContainerMenu_GetQuantity();

	TESObjectREFR* buyer = (type == kPC_Buy) ? (TESObjectREFR*)pPlayer : menu->GetContainer();
	TransactionInfo* info = &s_transactionHistories[type];
	info->buyer = buyer;
	info->seller = seller;
	info->item = item;
	info->price = price;
	info->quantity = ContainerMenu_GetQuantity();

	s_transactionInformedScripts[type].clear();

	PRIV(menu, ContainerMenu_pLastFocus) = NULL;	// OBSE clears the selected item tile
}
...
static TESForm* s_lastUsedSigilStone = NULL;
static TESForm* s_lastEnchantedSigilStoneItem = NULL;
static TESForm* s_lastCreatedSigilStoneItem = NULL;

void OBSEHooks::SigilStoneEnchant(TESForm* sigilStone, TESForm* oldItem, TESForm* createdItem)
{
	s_lastUsedSigilStone = sigilStone;
	s_lastEnchantedSigilStoneItem = oldItem;
	s_lastCreatedSigilStoneItem = createdItem;
}

bool GetLastSigilStoneInfo(TESForm** outStone, TESForm** outOldItem, TESForm** outCreatedItem)
{
	if (!s_lastUsedSigilStone)
		return false;

	*outStone = s_lastUsedSigilStone;
	*outOldItem = s_lastEnchantedSigilStoneItem;
	*outCreatedItem = s_lastCreatedSigilStoneItem;
	return true;
}
```

`src/TESShared/TESSaveLoadGame.cpp:3250-3256, 3307-3320` (world reset deletes all `0xFFxxxxxx` created base forms):
```cpp
    pPlayer->ClearMapMarkerStructList();
    RevertGlobals(pDataHandler->GetGlobalList());
    DeleteCreatedBaseObjects();
    tes->Revert();
    g_processManager.Revert();
```
```cpp
void TESSaveLoadGame::DeleteCreatedBaseObjects()
{
    BSSimpleList<UInt32>*plist = &m_CreatedBaseObjectsList;
    if (plist)
    {
        while (!plist->IsEmpty())
        {
            UInt32 iformID = plist->m_item;
            TESForm* pform = TESForm::GetFormByNumericID(iformID);
            if (pform)
                pDataHandler->ReleaseForm(pform);
```

`src/OBSE/obse.cpp:117-156` & `src/OBSE/InternalSerialization.cpp:204-215` (neither `LoadGame` nor `NewGame` scrubs any of the 9 pointers):
```cpp
void OBSEHooks::LoadGame(const char* apPath)
{
	g_gameLoaded = 1;
	_MESSAGE("DoLoadGameHook: %s", apPath);
	s_loadPath = apPath;
	Serialization::HandleLoadGame(apPath);
	EventManager::HandleOBSEMessage(OBSEMessagingInterface::kMessage_LoadGame, (void*)apPath);
}
...
void OBSEHooks::NewGame()
{
	_MESSAGE("HandleNewGameHook");
	EventManager::HandleEvent(EventManager::kEventID_OnNewGame, nullptr, nullptr);
	g_gameLoaded = 1;
	Serialization::HandleNewGame();
}
```
```cpp
void Core_NewGameCallback(void * reserved)
{
	ResetGlobals ();
	g_ArrayMap.Clean();
	g_StringMap.Clean();
}
```

`src/OBSE/Commands_Game.cpp:787-829`, `src/OBSE/Commands_Menu.cpp:1066-1073, 1160-1169`, `src/OBSE/Commands_Player.cpp:645-668` (UAF dereference sinks):
```cpp
static bool Cmd_GetLastEnchantedItem_Execute(COMMAND_ARGS)
{
	UInt32* refResult = (UInt32*)&result;
	*refResult = 0;

	if (g_LastEnchantedItem)
		*refResult = g_LastEnchantedItem->GetFormID();

	return true;
}
// Identical derefs in Cmd_GetLastCreatedSpell_Execute (:804), Cmd_GetLastCreatedPotion_Execute (:815), Cmd_GetLastUniqueCreatedPotion_Execute (:826)
```
```cpp
static bool Cmd_GetLastTransactionItem_Execute(COMMAND_ARGS)
{
	TESForm* form = NULL;
	GetLastTransactionInfo(&form, NULL);
	UInt32* refResult = (UInt32*)&result;
	*refResult = form ? form->GetFormID() : 0;
	DEBUG_PRINT("GetLastTransactionItem >> %s", GetFullName(form));
	return true;
}
```
```cpp
static bool GetSigilStoneInfo_Execute(COMMAND_ARGS, UInt32 which)
{
	ASSERT(which <= kSSInfo_New);

	TESForm* info[3] = { NULL, NULL, NULL };
	UInt32* refResult = (UInt32*)&result;
	*refResult = 0;

	if (GetLastSigilStoneInfo(info, &info[1], &info[2]) && info[which]) {
		*refResult = info[which]->GetFormID();
	}

	return true;
}
```
```cpp
		if (info) {
			arrID = g_ArrayMap.Create(kDataType_String, false, scriptObj->GetModIndex());
			g_ArrayMap.SetElementFormID(arrID, "buyer", info->buyer->GetFormID());
			g_ArrayMap.SetElementFormID(arrID, "seller", info->seller->GetFormID());
			g_ArrayMap.SetElementFormID(arrID, "item", info->item->GetFormID());
			g_ArrayMap.SetElementNumber(arrID, "price", info->price);
			g_ArrayMap.SetElementNumber(arrID, "quantity", info->quantity);
		}
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Write Hooks | `OBSEHooks::ItemCreated` (`EventManager.cpp:1171-1189`), `OBSEHooks::PlayerSold/Bought` (`ContainerMenu.cpp:816,866` -> `GameMenus.cpp:591-618`), `OBSEHooks::SigilStoneEnchant` (`SigilStoneMenu.cpp:584` -> `GameMenus.cpp:648-653`) | `NO` | Store raw `TESForm*`/`TESObjectREFR*` (almost all `0xFFxxxxxx` dynamic base forms or live refs). |
| Teardown Sink 1 | `TESSaveLoadGame::DeleteCreatedBaseObjects` (`TESSaveLoadGame.cpp:3252,3307-3325`) | `NO` | Releases & deletes all `0xFFxxxxxx` created forms on `LoadGame` / `NewGame` / `Revert`; never notifies OBSE. |
| Teardown Sink 2 | `OBSEHooks::LoadGame` / `PreLoadGame` / `NewGame` (`obse.cpp:110-156`) & `Core_LoadCallback` / `Core_NewGameCallback` (`InternalSerialization.cpp:160-215`) | `NO` | Zero references to any of the 9 cached pointers. |
| Teardown Sink 3 | `~TESObjectREFR` / `pcb` (`UnLoadAllTempData`) | `NO` | Destroying a `0xFFxxxxxx` merchant ref never scrubs `s_transactionHistories[2].{buyer,seller}`. |
| Deref Sinks | `GetLastEnchantedItem`, `GetLastCreatedSpell`, `GetLastCreatedPotion`, `GetLastUniqueCreatedPotion` (`Commands_Game.cpp:787-829`), `GetLastTransactionItem`, `GetLastUsedSigilStone`, `GetLastSigilStoneEnchantedItem`, `GetLastSigilStoneCreatedItem` (`Commands_Menu.cpp:1066-1073,1160-1180`), `GetTransactionInfo` (`Commands_Player.cpp:645-668`) | `NO` | Directly invoke `->GetFormID()` on freed `TESForm*`/`TESObjectREFR*` (and `GetTransactionInfo` omits even null checks on `info->buyer/seller/item`). |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** Launch `Oblivion64.exe --guard-heap 1`, load a save, and craft any custom potion (or custom spell, enchanted item, or Sigil Stone item — e.g. `player.additem 000105DC 1`, mortar & pestle + two ingredients, craft potion `0xFF00xxxx`).
- **T1:** `OBSEHooks::ItemCreated(kCreated_Potion, pForm, true)` (`EventManager.cpp:1182-1185`) sets `g_LastCreatedPotion = pForm` and `g_LastUniqueCreatedPotion = pForm` (or `OBSEHooks::SigilStoneEnchant` sets `s_lastCreatedSigilStoneItem = pNewForm`, or selling the potion sets `s_lastTransactionItem = pForm` & `s_transactionHistories[kPC_Sell].item = pForm`).
- **T2:** Load any savegame (console `load <save>`) or return to Main Menu and start a New Game. `TESSaveLoadGame::DeleteCreatedBaseObjects()` (`TESSaveLoadGame.cpp:3252,3307-3320`) destroys `pForm` and unmaps its guard-heap page.
- **T3:** Open console (or any OBSE mod script runs) `GetLastCreatedPotion` (or `GetLastUniqueCreatedPotion` / `GetLastCreatedSpell` / `GetLastEnchantedItem` / `GetLastSigilStoneCreatedItem` / `GetLastTransactionItem` / `GetTransactionInfo "sell"`).
- **T4:** `Commands_Game.cpp:815` (`g_LastCreatedPotion->GetFormID()`) reads `pForm + offsetof(TESForm, iFormID)` on unmapped guard-heap page -> deterministic `0xC0000005` UAF crash!

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** All 9 pointers in `GameMenus.cpp` (`s_lastTransactionItem`, `s_transactionHistories[0..1].{buyer,seller,item}`, `s_lastUsedSigilStone`, `s_lastEnchantedSigilStoneItem`, `s_lastCreatedSigilStoneItem`) and `Hooks_Gameplay.cpp` (`g_LastEnchantedItem`, `g_LastCreatedSpell`, `g_LastCreatedPotion`, `g_LastUniqueCreatedPotion`) share the identical missing-scrub defect and should store `UInt32` FormIDs (plus reset on `LoadGame`/`NewGame`/`ExitToMainMenu`).
- **Sink Call-Site Siblings:** `S-48` (`RIP-095`: missing `ExitToMainMenu` hook in `WinMain`) compounds this when returning to Main Menu without loading a save.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- **Counter-argument 1 (Base plugin forms):** If the player buys/sells a vanilla `.esm` item (like Iron Sword `0x00000C05`) with a persistent `.esm` merchant, those forms survive `LoadGame`. However, `g_LastEnchantedItem`, `g_LastCreatedSpell`, `g_LastCreatedPotion`, `g_LastUniqueCreatedPotion`, and `s_lastCreatedSigilStoneItem` **unconditionally** point to `0xFFxxxxxx` runtime-created base forms that are **always** destroyed by `DeleteCreatedBaseObjects()` on every `LoadGame` / `NewGame`! Likewise, selling any player-crafted potion or bartering with any dynamic/temp merchant immediately arms `s_lastTransactionItem` and `s_transactionHistories`.
- **No mitigating guard exists:** All 9 pointers are raw `TESForm*`/`TESObjectREFR*`, never refcounted, never converted to FormIDs, and never cleared on any lifecycle hook.

---

## EVIDENCE_PACKET: PKT-w81d21-05

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81d21-05`
- **Merged Stage-1 Leads:** `["w8_1d2_1-L06"]`
- **Playbook Rule & Axes:** `PB-001`, `PB-002`, `PB-011` (`RAW_PTR_LIFETIME`, `TEARDOWN_ORDER`, `OBSE_RUNTIME`)
- **Primary Location & Symbol:** `src/OBSE/Hooks_Script.cpp:152-250` (`ExtractArgsOverride::s_stack`, `PushContext`, `PopContext`, `GetCurrentContext`, `ExtractArgs`, `ExtractFormattedString`)
- **Impact Class:** `UAF_CRASH` (plus per-frame unbounded memory leak and context-stack desynchronization)
- **`pr_relation`:** `NONE` *(Untouched by PR `#71` and PR `#144`.)*

### Block 2: Defect Claim & Violated Engine Invariant
`ExtractArgsOverride::s_stack` must maintain balanced push/pop pairing with `ScriptRunner::Run` block execution and must never retain raw `TESObjectREFR*` pointers (`callingRef`, `containerRef`) past script exit, reference destruction, or world reset (`LoadGame`/`NewGame`). Compiler-override blocks (`begin _gamemode`, `begin _onactivate`, etc.) emit `@PushExecutionContext` at block entry (`Hooks_Script.cpp:136-141`) and `@PopExecutionContext` only at `end` (`:144-149`). Whenever an overridden block executes `Return` (`TESScriptRunManager.cpp:149-150`) or aborts on a runtime script error (`:153-159`), `@PopExecutionContext` is skipped permanently. The leaked `ExecutingScriptContext` remains on `s_stack` across frames, ref deletion, `pcb`, and `LoadGame`/`NewGame` with dangling `TESObjectREFR*` pointers, which subsequent `GetCurrentContext()` callers (`GetExecutingScriptRefr`, `ExtractArgsOverride::ExtractArgs`, `ExtractFormattedString`) dereference inside `ExpressionEvaluator`.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

`src/OBSE/Hooks_Script.cpp:57-61, 136-250`:
```cpp
TESObjectREFR* GetExecutingScriptRefr()
{
	ExtractArgsOverride::ExecutingScriptContext* context = ExtractArgsOverride::GetCurrentContext();
	return context ? context->callingRef : NULL;
}
```
```cpp
bool OBSEHooks::CompileBlockBegun(ScriptCompileData* buf)
{
	if (!CompilerOverride::s_overridden)
		return true;
	// commands in the block get the script's calling ref from the context
	CompilerOverride::s_currentMode = CompilerOverride::kOverride_Command;
	return CompilerOverride::WriteContextCmd(buf, "@PushExecutionContext");
}

bool OBSEHooks::CompileBlockEnd(ScriptCompileData* buf)
{
	if (!CompilerOverride::s_overridden)
		return true;
	CompilerOverride::s_currentMode = CompilerOverride::kOverride_BlockType;
	return CompilerOverride::WriteContextCmd(buf, "@PopExecutionContext");
}

namespace ExtractArgsOverride {
	static std::vector<ExecutingScriptContext*>	s_stack;
	static ICriticalSection s_critSection;

	ExecutingScriptContext::ExecutingScriptContext(TESObjectREFR* thisObj, TESObjectREFR* container, UInt16 opcode)
	{
		callingRef = thisObj;
		containerRef = container;
		cmdOpcode = opcode;
		threadID = GetCurrentThreadId();
	}

	ExecutingScriptContext* PushContext(TESObjectREFR* thisObj, TESObjectREFR* containerObj, UInt8* scriptData, UInt32& offset)
	{
		UInt16* opcodePtr = (UInt16*)(scriptData + offset - 4);
		ExecutingScriptContext* context = new ExecutingScriptContext(thisObj, containerObj, *opcodePtr);

		s_critSection.Enter();
		s_stack.push_back(context);
		s_critSection.Leave();

		return context;
	}

	bool PopContext()
	{
		DWORD curThreadID = GetCurrentThreadId();
		bool popped = false;

		s_critSection.Enter();
		for (std::vector<ExecutingScriptContext*>::reverse_iterator iter = s_stack.rbegin(); iter != s_stack.rend(); ++iter) {
			ExecutingScriptContext* context = *iter;
			if (context->threadID == curThreadID) {
				delete context;
				s_stack.erase((++iter).base());
				popped = true;
				break;
			}
		}
		s_critSection.Leave();

		return popped;
	}

	ExecutingScriptContext* GetCurrentContext()
	{
		ExecutingScriptContext* context = NULL;
		DWORD curThreadID = GetCurrentThreadId();

		s_critSection.Enter();
		for (SInt32 i = (SInt32)s_stack.size() - 1; i >= 0; i--) {
			if (s_stack[i]->threadID == curThreadID) {
				context = s_stack[i];
				break;
			}
		}
		s_critSection.Leave();

		return context;
	}

	bool ExtractArgs(const ParamInfo* paramInfo, UInt8* scriptData, Script* scriptObj, ScriptEventList* eventList, UInt32& opcodeOffset,
		va_list varArgs, bool bConvertTESForms, UInt16 numArgs)
	{
		// get thisObj and containerObj from currently executing script context, if available
		TESObjectREFR* thisObj = NULL;
		TESObjectREFR* containingObj = NULL;
		if (numArgs == CompilerOverride::kOverride_Command) {
			// context should be available
			ExecutingScriptContext* context = GetCurrentContext();
			if (!context) {
				_MESSAGE("ERROR: Could not get execution context in DoExtractExtendedArgs()");
				return false;
			}
			else {
				thisObj = context->callingRef;
				containingObj = context->containerRef;
			}
		}

		double dummyResult = 0;
		ExpressionEvaluator eval(paramInfo, (const char*)scriptData, thisObj, containingObj, scriptObj, eventList, dummyResult, opcodeOffset);
		return eval.ExtractDefaultArgs(varArgs, bConvertTESForms);
	}

	bool ExtractFormattedString(const ParamInfo* paramInfo, UInt8* scriptData, Script* scriptObj, ScriptEventList* eventList,
		UInt32& opcodeOffset, va_list varArgs, UInt32 fmtStringPos, char* fmtStringOut, UInt32 maxParams)
	{
		ExecutingScriptContext* context = GetCurrentContext();
		if (!context) {
			g_ErrOut.Show("ERROR: Could not get execution context in ExtractFormattedString()");
			return false;
		}

		double dummyResult = 0;
		ExpressionEvaluator eval(paramInfo, (const char*)scriptData, context->callingRef, context->containerRef, scriptObj, eventList,
			dummyResult, opcodeOffset);
		return eval.ExtractFormatStringArgs(varArgs, fmtStringPos, fmtStringOut, maxParams);
	}
}
```

`src/OBSE/Commands_General.cpp:525-534`:
```cpp
static bool Cmd_Internal_PushExecutionContext_Execute(COMMAND_ARGS)
{
	ExtractArgsOverride::PushContext(thisObj, contObj, (UInt8*)arg1, opcodeOffset);
	return true;
}

static bool Cmd_Internal_PopExecutionContext_Execute(COMMAND_ARGS)
{
	return ExtractArgsOverride::PopContext();
}
```

`src/TESShared/TESScriptRunManager.cpp:149-169` (`ScriptRunner::Run` exits on `Return` or error without popping `s_stack`):
```cpp
            if (eNextExp == FLOW_RETURN)
                break;
            if (!pRefObject)
                pRefObject = apOwnerObject;
            if (!EvaluateLine(apScript, eNextExp, pRefObject, iLineSize, uiDataOffset, iSkipLines, iCurrentLine, 0, 0))
            {
                if (abIsPartialScript)
                    Repro::OnCommandFailure(apScript);
                bbadscript = true;
                break;
            }
        }
        uiDataOffset += iLineSize;
#ifdef VIBLIVION_OBSE
        uiDataOffset += m_iDataDelta;
        m_iDataDelta = 0;
#endif
    }
#ifdef VIBLIVION_OBSE
    s_pActive = pPrevActive;
#endif
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Push Site | `Cmd_Internal_PushExecutionContext_Execute` -> `PushContext` (`Commands_General.cpp:527`, `Hooks_Script.cpp:164-174`) | `NO` | Allocates `ExecutingScriptContext` with raw `thisObj` & `containerObj` and pushes to global `s_stack`. |
| Unwind Gap 1 | `ScriptRunner::Run` `FLOW_RETURN` / `bbadscript` (`TESScriptRunManager.cpp:149-159`) | `NO` | Immediately `break`s out of bytecode loop before `@PopExecutionContext` at `end`. |
| Unwind Gap 2 | `OBSEHooks::LoadGame` / `NewGame` (`obse.cpp:117-156`) & `~TESObjectREFR` | `NO` | Neither clears `s_stack` nor nulls dangling `callingRef`/`containerRef`. |
| Deref Sinks | `ExtractArgsOverride::ExtractArgs` (`:213-235`), `ExtractArgsOverride::ExtractFormattedString` (`:237-250`), `GetExecutingScriptRefr` (`:57-61`) | `NO` | Passes stale `context->callingRef` and `context->containerRef` into `ExpressionEvaluator` as `thisObj`/`containingObj`. |
| Concurrency | `GetCurrentContext` (`:196-211`) | `PARTIAL` | Releases `s_critSection` before returning raw pointer, though `ScriptRunner::Run` is currently Main-Thread-only. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** A mod attaches a compiler-override object script (`begin _gamemode ... if cond ; Return ; endif ... end`) to a `0xFFxxxxxx` spawned/cloned reference `R` (or container item inside `C`).
- **T1:** `ScriptRunner::Run` executes `@PushExecutionContext` (`PushContext(R, C, ...)`), pushing `ExecutingScriptContext{callingRef=R, containerRef=C}` onto `ExtractArgsOverride::s_stack`.
- **T2:** The `if` branch executes `Return` (`TESScriptRunManager.cpp:149-150`), breaking out of `ScriptRunner::Run` and skipping `@PopExecutionContext`. The context remains permanently on `s_stack`.
- **T3:** `R` is destroyed (`DeleteReference` / `pcb` / `LoadGame` / `NewGame`). Under `--guard-heap 1`, `R`'s page is unmapped while `s_stack.back()->callingRef` still holds `R`.
- **T4:** Any subsequent script/console execution hitting `ExtractArgsOverride::ExtractFormattedString` or `ExtractArgs` (for example, a block-type `begin _on...` header expression using `kOverride_BlockType` or a command evaluated after a mismatched pop/nested script, or a `Call` / `RunScriptLine` invoking an override-compiled format string before a fresh push) calls `GetCurrentContext()`, feeds freed `R` into `ExpressionEvaluator` as `thisObj`, and faults (`0xC0000005`) when evaluating any implicit-ref command (`GetSelf`, `GetPos`, `GetFormID`). Even without UAF, every `Return` in `begin _gamemode` leaks a heap `ExecutingScriptContext` every frame indefinitely.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `LoopManager::m_loops` (`src/OBSE/Loops.cpp:244-298`, `PKT-w81d21-03`) suffers the identical missing-unwind-on-`Return`/error/load defect in `ScriptRunner::Run`.
- **Sink Call-Site Siblings:** `OBSEHooks::ExtractArgsOverride` (`Hooks_Script.cpp:254-259`, called from `TESScript.cpp:1412`), `v_ExtractArgsEx` (`GameAPI.cpp:351`), and `ExtractFormatStringArgs` (`GameAPI.cpp:964`) all route into `ExtractArgsOverride::GetCurrentContext()`.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- **Counter-argument 1 (Normal balanced blocks shadow leaked entries):** If a subsequent `begin _gamemode` block enters cleanly, its `@PushExecutionContext` pushes a fresh context on *top* of the leaked entry, shadowing it for that block's duration, and its `@PopExecutionContext` pops only the fresh entry. However: (a) `ExtractFormattedString` (`GameAPI.cpp:964`) unconditionally calls `GetCurrentContext()` even when `numArgs == kOverride_BlockType` (evaluating a `begin _...` condition expression *before* `@PushExecutionContext` runs — reading the leaked context right beneath!), (b) any command/caller invoking `GetExecutingScriptRefr()` outside a pushed block reads the leaked dangling `callingRef`, and (c) the unbounded per-frame leak of `ExecutingScriptContext` on `Return` inside `begin _gamemode` is 100% deterministic.
- **Counter-argument 2 (Cross-thread race on `GetCurrentContext`):** `ScriptRunner::Run` runs only on the Main Thread in `Oblivion64.exe`, so the unlocked pointer return from `GetCurrentContext()` is not an active multi-threaded race; the real bug is the `Return`/error/world-reset leak and dangling `TESObjectREFR*` lifetime.

---

## EVIDENCE_PACKET: PKT-w81d21-06

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81d21-06`
- **Merged Stage-1 Leads:** `["w8_1d2_1-L11"]`
- **Playbook Rule & Axes:** `PB-011`, `PB-004` (`OBSE_RUNTIME`, `BUFFER_ARITHMETIC`)
- **Primary Location & Symbol:** `src/OBSE/CommandTable.cpp:32-73` (`s_savedIPTable`, `Cmd_SaveIP_Execute`, `Cmd_RestoreIP_Execute`) + `src/TESShared/TESScriptRunManager.cpp:133-166, 610-650` (`ScriptRunner::Run`, `ScriptRunner::GetNextLine`)
- **Impact Class:** `HEAP_STACK_OVERFLOW` (OOB heap bytecode read `0xC0000005` & infinite script hang)
- **`pr_relation`:** `NONE` *(Untouched by PR `#71` and PR `#144`.)*

### Block 2: Defect Claim & Violated Engine Invariant
`SaveIP` / `RestoreIP` must bind each saved instruction pointer (`SavedIPInfo::ip`) to the originating `Script*` (or `FormID`) and validate both initialization and bytecode bounds before adjusting `ScriptRunner::m_iDataDelta`. In `src/OBSE/CommandTable.cpp:33-73`, `s_savedIPTable[256]` is a single global array zero-initialized at startup with no `Script*` tag and no valid flag. `Cmd_RestoreIP_Execute` checks only `idx < 256` before adding `info->ip - opcodeOffset` to `uiDataOffset` and overwriting the active runner's `if`-stack. Because `ScriptRunner::GetNextLine` (`TESScriptRunManager.cpp:610-650`) reads `4` to `8` bytes at `apScript->GetCompiledData() + auiDataOffset` with **zero bounds check** once `uiDataOffset < dataSize`, calling `RestoreIP` with a slot saved by another script (or an uninitialized slot `0`) causes: (1) an immediate heap OOB read past `pScriptData` when `dataSize - 3 <= info->ip < dataSize` or mid-instruction garbage `SInt16 aiLineSize` / `ParseParameters` reads past the allocation (`0xC0000005` under `--guard-heap 1`), or (2) an infinite hang re-executing from offset `0` on any uninitialized slot.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

`src/OBSE/CommandTable.cpp:32-73` (`s_savedIPTable`, `Cmd_SaveIP_Execute`, `Cmd_RestoreIP_Execute`):
```cpp
static const UInt32 kMaxSavedIPs = 0x100;
static SavedIPInfo s_savedIPTable[kMaxSavedIPs] = { { 0 } };

bool Cmd_SaveIP_Execute(COMMAND_ARGS)
{
	// only from the main execution loop, not inside a set or if
	ScriptExecutionState* state = ScriptExecutionState::Get();
	if (!state || arg1 != scriptObj->GetCompiledData())
		return true;

	UInt32 idx = 0;
	if (!ExtractArgs(PASS_EXTRACT_ARGS, &idx)) return true;

	// after ExtractArgs the offset points to the next instruction
	if (idx < kMaxSavedIPs)
	{
		SavedIPInfo* info = &s_savedIPTable[idx];
		info->ip = opcodeOffset;
		state->Save(info);
	}

	return true;
}

bool Cmd_RestoreIP_Execute(COMMAND_ARGS)
{
	ScriptExecutionState* state = ScriptExecutionState::Get();
	if (!state || arg1 != scriptObj->GetCompiledData())
		return true;

	UInt32 idx = 0;
	if (!ExtractArgs(PASS_EXTRACT_ARGS, &idx)) return true;

	if (idx < kMaxSavedIPs)
	{
		SavedIPInfo* info = &s_savedIPTable[idx];
		// OBSE adds this to the runner's data offset; the runner applies it after the line
		state->AddDataDelta(info->ip - opcodeOffset);
		state->Restore(info);
	}

	return true;
}
```

`src/TESShared/TESScriptRunManager.cpp:133-166` (`ScriptRunner::Run` applies unchecked `m_iDataDelta`):
```cpp
    while (uiDataOffset < apScript->GetHeader()->dataSize)
    {
        iCurrentLine++;
        m_global = 0;
        SInt32 iLineSize = 0;
        if (!GetNextLine(apScript, eNextExp, uiDataOffset, iLineSize, &pRefObject, iSkipLines != 0))
        {
            if (abIsPartialScript)
                Repro::OnCommandFailure(apScript);
            apScript->GetHeader()->dataSize = 0;
            break;
        }
        if (iSkipLines)
            iSkipLines--;
        else
        {
            if (eNextExp == FLOW_RETURN)
                break;
            if (!pRefObject)
                pRefObject = apOwnerObject;
            if (!EvaluateLine(apScript, eNextExp, pRefObject, iLineSize, uiDataOffset, iSkipLines, iCurrentLine, 0, 0))
            {
                if (abIsPartialScript)
                    Repro::OnCommandFailure(apScript);
                bbadscript = true;
                break;
            }
        }
        uiDataOffset += iLineSize;
#ifdef VIBLIVION_OBSE
        uiDataOffset += m_iDataDelta;
        m_iDataDelta = 0;
#endif
    }
```

`src/TESShared/TESScriptRunManager.cpp:610-650` (`ScriptRunner::GetNextLine` reads 4–8 bytes past `auiDataOffset` without bounds check):
```cpp
bool ScriptRunner::GetNextLine(Script* apScript, SCRIPT_OUTPUT& aeNextExp, UInt32& auiDataOffset, SInt32& aiLineSize,
                                     TESObjectREFR** appRefObject, bool abSkip)
{
    aiLineSize = 0;
    aeNextExp = (SCRIPT_OUTPUT)*(SInt16*)(apScript->GetCompiledData() + auiDataOffset);
    auiDataOffset += 2;
    if (aeNextExp == 0x1C)
    {
        SInt32 iRefIndex = *(SInt16*)(apScript->GetCompiledData() + auiDataOffset);
        bool bGlobalRef = false;
        auiDataOffset += 2;
        if (!abSkip)
        {
            SCRIPT_REFERENCED_OBJECT* pVar = apScript->GetReferencedObject(iRefIndex, m_currentVars);

            if (pVar)
            {
                bGlobalRef = pVar->uiVariableID > 0;
                if (pVar->pForm)
                    *appRefObject = dynamic_cast<TESObjectREFR*>((TESForm*)pVar->pForm);
            }
        }
        aeNextExp = (SCRIPT_OUTPUT)*(SInt16*)(apScript->GetCompiledData() + auiDataOffset);
    auiDataOffset += 2;
        if (!abSkip && !*appRefObject && !bGlobalRef)
        {
            SCRIPT_FUNCTION* pCommand = ScriptCompiler::GetFunctionDef(aeNextExp);
            if (pCommand)
                ScriptError(apScript, "Unknown reference object for function '%s'.  Execution of script '%s' stopped.", pCommand->pFunctionName, apScript->GetFormEditorID());
            else
                ScriptError(apScript, "Unknown reference object.  Execution of script '%s' stopped.", apScript->GetFormEditorID());
            return false;
        }
    }
    else
    {
        *appRefObject = 0;
    }
    aiLineSize = *(SInt16*)(apScript->GetCompiledData() + auiDataOffset);
    auiDataOffset += 2;
    return true;
}
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Write Site | `Cmd_SaveIP_Execute` (`src/OBSE/CommandTable.cpp:35-55`) | `NO` | Records `info->ip = opcodeOffset` into global `s_savedIPTable[idx]` with no `scriptObj` tag. |
| Jump Site | `Cmd_RestoreIP_Execute` (`src/OBSE/CommandTable.cpp:57-73`) | `NO` | Applies `info->ip - opcodeOffset` and `state->Restore(info)` regardless of whether `idx` was saved in this script or saved at all. |
| Runner Loop | `ScriptRunner::Run` (`src/TESShared/TESScriptRunManager.cpp:133,161-165`) | `PARTIAL` | `while (uiDataOffset < dataSize)` terminates if `info->ip >= dataSize`, but allows ANY `0 <= info->ip < dataSize` (including `dataSize - 1` or mid-instruction offsets). |
| OOB Read Sink | `ScriptRunner::GetNextLine` (`TESScriptRunManager.cpp:610-650`) | `NO` | Unconditionally dereferences `*(SInt16*)(pData + auiDataOffset)` and `*(SInt16*)(pData + auiDataOffset + 2)` (up to +6 bytes) without checking `auiDataOffset + 4 <= dataSize`; also loads signed `SInt16 aiLineSize` which can jump backwards or dispatch bogus opcodes. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **Witness A (1-line console infinite hang via uninitialized slot `0`):**
  - **T0:** In `Oblivion64.exe`, run `RestoreIP 0` in the console (or any script executes `RestoreIP 5` before `SaveIP 5` has ever run).
  - **T1:** `s_savedIPTable[0].ip == 0`. `Cmd_RestoreIP_Execute` (`CommandTable.cpp:69`) sets `m_iDataDelta = 0 - opcodeOffset`, resetting `uiDataOffset` back to `0` at `TESScriptRunManager.cpp:163`.
  - **T2:** `ScriptRunner::Run` re-executes `RestoreIP 0` from byte `0` forever -> deterministic infinite freeze!
- **Witness B (Cross-script bytecode OOB heap read `0xC0000005`):**
  - **T0:** Script A calls `SaveIP 1` at a bytecode offset `K` where another Script B has `dataSize == K + 1` (or `K + 2` / `K + 3`, or where `K` lands mid-instruction on a bogus opcode/length).
  - **T1:** Script B executes `RestoreIP 1` (e.g., two mods collide on global label index `1`, a well-known OBSE mod hazard since `SaveIP`/`RestoreIP` default to index `0`).
  - **T2:** `TESScriptRunManager.cpp:163` sets `uiDataOffset = K < dataSize`.
  - **T3:** Next loop iteration enters `ScriptRunner::GetNextLine` (`TESScriptRunManager.cpp:614, 648`), reading `4` bytes (`[K .. K+3]`) past the end of Script B's `dataSize`-byte heap buffer -> deterministic `0xC0000005` heap OOB read under `--guard-heap 1` (or mid-instruction opcode confusion / `ParseParameters` OOB read).

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `LoopManager::Break` / `Continue` (`src/OBSE/Loops.cpp:272, 295`) also use `state->AddDataDelta(...)` via compiler-generated `endIP`/`startOffset` (safe within the same script, except when an orphaned loop from `Return` is popped by a *different* script — see `PKT-w81d21-03`).
- **Sink Call-Site Siblings:** `ScriptExecutionState::Restore` (`src/OBSE/GameAPI.cpp:106-111`) writes `info->stackDepth` and `info->stack[]` into the active `ScriptRunner` without checking script identity.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- **Counter-argument 1 (`info->ip >= dataSize` does NOT OOB):** Carefully verified in `TESScriptRunManager.cpp:133, 161-165` — if `info->ip >= apScript->GetHeader()->dataSize` (or if unsigned wrap occurs), `uiDataOffset < dataSize` is immediately false and the loop exits cleanly without reading past `pScriptData`.
- **Unrefuted faults:** Whenever `0 <= info->ip < dataSize` (always true for uninitialized slot `0`, and true for cross-script collisions whenever Script A's saved offset is smaller than Script B's `dataSize`), `RestoreIP` deterministically causes either an **infinite freeze** (reproducible in 1 console line: `RestoreIP 0`) or a **heap OOB read / mid-instruction bytecode corruption** (`GetNextLine` reading past `dataSize` at `dataSize - 1..-3`, or misinterpreting mid-instruction bytes as opcodes / negative `SInt16 aiLineSize`).

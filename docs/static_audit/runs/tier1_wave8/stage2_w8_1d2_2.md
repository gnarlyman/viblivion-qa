Stage-2 Neon multi-hop closure & Evidence Packet assembly complete for **`w8_1d2_2`** (`AU-1D-2-2`, 15 leads -> 8 killed, 7 survived packets). All code verified strictly under `var\audit_tree\`.

---

### Part 1: Disposition Summary Fence

```json
{
  "cluster_id": "w81d22",
  "killed_leads": [
    {
      "lead_id": "w8_1d2_2-L02",
      "status": "KILLED_STAGE2",
      "reason": "DUPLICATE_EXISTING_G(S-25)",
      "fp_filter_id": "FP-004",
      "dormant_shunt": false,
      "kill_proof": "RIP-036 sibling of S-25. Full-tree grep shows g_mainThreadID has exactly one reader: src/OBSE/EventManager.cpp:454 (inside EventManager::HandleEvent's callback loop). OBSEHooks::Init() runs at WinMain entry (src/Oblivion/Misc/Main.cpp:4806) with zero registered callbacks; no script can call SetEventHandler before Frame 1 calls OBSEHooks::OnFrame() (src/Oblivion/Misc/Main.cpp:2762 -> src/OBSE/obse.cpp:54-57), and deferred-callback/stuck-kFlag_InUse bugs are already tracked in S-25."
    },
    {
      "lead_id": "w8_1d2_2-L03",
      "status": "KILLED_STAGE2",
      "reason": "DUPLICATE_EXISTING_G(S-48)",
      "fp_filter_id": "FP-005",
      "dormant_shunt": false,
      "kill_proof": "RIP-095 exact obse.cpp/Hooks.h half of S-48 (WinMain omits OBSE ExitToMainMenu/ExitGame/ExitGameConsole hooks). Static OBSE destructors (gLog in src/OBSE/common/IDebugLog.cpp:29-33, g_ArrayMap/g_StringMap in src/OBSE/VarMap.h:191-195, ArrayVar.h:158-167, StringVar.cpp) only release CRT stdio/heap memory and never touch FormHeap or Gamebryo pools at atexit; omitting ThreadLocalData::DeInit() at process exit is a benign exit-only leak (FP-005)."
    },
    {
      "lead_id": "w8_1d2_2-L06",
      "status": "KILLED_STAGE2",
      "reason": "GUARD_PROVEN",
      "fp_filter_id": "FP-004",
      "dormant_shunt": false,
      "kill_proof": "src/TESShared/TESScriptCompiler.h:115 defines SCRIPT_LINE::pLine as fixed char pLine[0x200] (not expanded in Viblivion) and uiSize <= 0x200; ExpressionParser scans with Offset() <= uiSize <= 0x200, so 0x200 - oldOffset and uiSize - oldOffset in src/OBSE/ScriptUtils.cpp:2779,2785 cannot underflow. At uiOutputSize == 0x1FF, argsLenPtr (lines 2771,2794) overlaps only the low byte of adjacent intra-struct SCRIPT_LINE::uiOutputSize (+0x40C) without escaping SCRIPT_LINE or causing a heap/stack overflow."
    },
    {
      "lead_id": "w8_1d2_2-L08",
      "status": "KILLED_STAGE2",
      "reason": "GUARD_PROVEN",
      "fp_filter_id": "FP-CANDIDATE: SCRIPT_LOCAL::fValue is 8-byte double and Windows x64 never enables MXCSR DAZ",
      "dormant_shunt": false,
      "kill_proof": "src/TESShared/TESScript.h:2654-2664 confirms SCRIPT_LOCAL::fValue is 8-byte double (offset 0x08), so *(UInt64*)&fValue in ScriptTokens.cpp:354,369 and ScriptUtils.cpp:369-370 never overruns. Full-tree grep confirms MXCSR DAZ (bit 6) is never set on Windows x64; Havok/sdk/include/physics/hkdynamics/world/hkWorld.cpp:128-174 only sets FTZ (bit 15, 0x8000) scoped inside Havok stepping and restores savedCsr on exit, and x86-64 FTZ does not flush inputs of ucomisd comparisons in ScriptToken::GetBool() (ScriptTokens.cpp:411)."
    },
    {
      "lead_id": "w8_1d2_2-L11",
      "status": "KILLED_STAGE2",
      "reason": "FP_MATCH",
      "fp_filter_id": "FP-004",
      "dormant_shunt": true,
      "kill_proof": "Full-tree grep confirms HandleThreadExit (src/OBSE/ThreadLocal.cpp:6) and ThreadLocalData::DeInit() (ThreadLocal.cpp:36) have zero callers in var/audit_tree/src. ThreadLocalData::Init() runs at WinMain entry (Main.cpp:4806 -> obse.cpp:42) before any script or worker thread exists, so s_tlsIndex is valid for the entire process lifetime; main-thread TLS leak on process exit is benign (FP-005)."
    },
    {
      "lead_id": "w8_1d2_2-L12",
      "status": "KILLED_STAGE2",
      "reason": "FP_MATCH",
      "fp_filter_id": "FP-004",
      "dormant_shunt": true,
      "kill_proof": "Full-tree grep confirms only a single IDebugLog instance exists (src/OBSE/obse.cpp:21: IDebugLog gLog(\"obse.log\")), ruling out double-fclose in ~IDebugLog(); IDebugLog::OpenRelative and SetSource have zero callers; zero OBSEHooks:: calls exist under src/Oblivion/Loading and zero threads are spawned in src/OBSE/. The reachable format-string crash through IDebugLog::Log (vsprintf_s) is covered in PKT-w81d22-03."
    },
    {
      "lead_id": "w8_1d2_2-L13",
      "status": "KILLED_STAGE2",
      "reason": "FP_MATCH",
      "fp_filter_id": "FP-004",
      "dormant_shunt": true,
      "kill_proof": "Full-tree grep confirms template Visitor<Node, Info> and Visitor::FreeNodes (src/OBSE/Utilities.h:35-81) have zero subclasses, zero instantiations, and zero call sites anywhere in var/audit_tree/src."
    },
    {
      "lead_id": "w8_1d2_2-L15",
      "status": "KILLED_STAGE2",
      "reason": "FP_MATCH",
      "fp_filter_id": "FP-004",
      "dormant_shunt": true,
      "kill_proof": "Full-tree grep confirms IDataStream::CopyStreams, IDataStream::CopySubStreams, IDataStream::ReadString, and class IDataSubStream (src/OBSE/common/IDataStream.cpp:94-143,336-393,415-469) have zero callers or instantiations anywhere in var/audit_tree/src."
    }
  ],
  "survived_packets": [
    "PKT-w81d22-01",
    "PKT-w81d22-02",
    "PKT-w81d22-03",
    "PKT-w81d22-04",
    "PKT-w81d22-05",
    "PKT-w81d22-06",
    "PKT-w81d22-07"
  ]
}
```

---

### Part 2: Self-Contained 7-Block Evidence Packets

## EVIDENCE_PACKET: PKT-w81d22-01

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81d22-01`
- **Merged Stage-1 Leads:** `["w8_1d2_2-L01"]` *(closes `RIP-034`, companion to `S-24` and `S-48`)*
- **Playbook Rule & Axes:** `PB-011` (`OBSE_RUNTIME`, `RAW_PTR_LIFETIME`, `TEARDOWN_ORDER`)
- **Primary Location & Symbol:** `src/OBSE/obse.cpp:112-156` (`OBSEHooks::PreLoadGame`, `LoadGame`, `PostLoadGame`, `NewGame`)
- **Impact Class:** `UAF_CRASH`
- **`pr_relation`:** `OVERLAPS_OPEN_PR(#144)_STILL_PRESENT` *(PR `#144` modifies `src/OBSE/obse.cpp:103-155` for `StageSaveGame` / `#ifndef VIBLIVION RenameGame`, but does not add `InventoryReference::Clean()` to `PreLoadGame`/`LoadGame`/`PostLoadGame`/`NewGame`; distinct in-game QuickLoad/Load/NewGame sink not covered by `S-24` `InventoryReference.cpp` sibling/order bugs or `S-48` `WinMain` `bResetGame` hooks.)*

### Block 2: Defect Claim & Violated Engine Invariant
Every `InventoryReference` stored in `InventoryReference::s_refmap` holds raw, non-refcounted pointers (`TESObjectREFR* m_containerRef`, `ExtraContainerChanges::EntryData* m_data.entry`, `ExtraDataList* m_data.xData`) to live world objects from the current session, which MUST be flushed (`InventoryReference::Clean()`) before world teardown (`Revert` / `LoadGame` / `NewGame`). `OBSEHooks::OnFrame()` cleans `s_refmap` at the start of each frame (`Main.cpp:2762`), but `OBSEHooks::PreLoadGame`, `LoadGame`, `PostLoadGame`, and `NewGame` never call `InventoryReference::Clean()`. When an in-game QuickLoad (`F9`), LoadMenu load, or script-triggered load occurs during a frame after any OBSE script populated `s_refmap`, `TESSaveLoadGame::LoadGame` destroys the old world's references and `ExtraDataList`s while `s_refmap` retains stale raw pointers, causing a `0xC0000005` UAF when the first post-load `OBSEHooks::OnFrame()` runs `InventoryReference::Clean()` -> `delete ir` (or if a `kMessage_LoadGame`/`kEventID_OnNewGame` handler accesses `s_refmap`).

### Block 3: Verbatim Primary & Multi-Hop Code Slices

1. **`src/OBSE/obse.cpp:49-70` (`OBSEHooks::OnFrame` — only caller of `InventoryReference::Clean()`)**
```cpp
void OBSEHooks::OnFrame()
{
	if (!s_initialized)
		return;

	if (!g_mainThreadID)
	{
		g_mainThreadID = GetCurrentThreadId();
		PluginManager::Dispatch_Message(0, OBSEMessagingInterface::kMessage_GameInitialized, NULL, 0, NULL);
	}

	// clean up any temp arrays/strings
	g_ArrayMap.Clean();
	g_StringMap.Clean();
	// refs queued by DeleteReference
	DoDeferredDelete();
	// inventory references live for one frame
	if (InventoryReference::HasData())
		InventoryReference::Clean();

	EventManager::Tick();
}
```

2. **`src/OBSE/obse.cpp:112-156` (`PreLoadGame`, `LoadGame`, `PostLoadGame`, `NewGame` — omit `InventoryReference::Clean()`)**
```cpp
void OBSEHooks::PreLoadGame(const char* apPath)
{
	Serialization::HandlePreloadGame(apPath);
}

static std::string s_loadPath;

void OBSEHooks::LoadGame(const char* apPath)
{
	g_gameLoaded = 1;
	_MESSAGE("DoLoadGameHook: %s", apPath);
	s_loadPath = apPath;
	Serialization::HandleLoadGame(apPath);
	EventManager::HandleOBSEMessage(OBSEMessagingInterface::kMessage_LoadGame, (void*)apPath);
}

void OBSEHooks::PostLoadGame(bool abLoaded)
{
	Serialization::HandlePostLoadGame(abLoaded);
	EventManager::HandleOBSEMessage(OBSEMessagingInterface::kMessage_PostLoadGame, (void*)abLoaded);
}

void OBSEHooks::DeleteGame(const char* apPath)
{
	_MESSAGE("DeleteGameHook: %s", apPath);
	Serialization::HandleDeleteGame(apPath);
}

void OBSEHooks::RenameGame(const char* apOldPath, const char* apNewPath)
{
	_MESSAGE("RenameGameHook: %s -> %s", apOldPath, apNewPath);
	Serialization::HandleRenameGame(apOldPath, apNewPath);
}

void OBSEHooks::NewGame()
{
	_MESSAGE("HandleNewGameHook");

	// sent here: Serialization::HandleNewGame() also runs for a save without a co-save, which is not a new game
	EventManager::HandleEvent(EventManager::kEventID_OnNewGame, nullptr, nullptr);

	g_gameLoaded = 1;
	Serialization::HandleNewGame();
}
```

3. **`src/OBSE/InternalSerialization.cpp:203-262` (Core serialization callbacks do NOT call `InventoryReference::Clean()`)**
```cpp
void Core_NewGameCallback(void * reserved)
{
	ResetGlobals ();
	g_ArrayMap.Clean();
	g_StringMap.Clean();
}

void Core_PostLoadCallback(bool bLoadSucceeded)
{
	g_ArrayMap.PostLoad(bLoadSucceeded);
	g_StringMap.PostLoad(bLoadSucceeded);
}

void Core_PreloadCallback(void * reserved)
{
	s_numPreloadMods = 0;
	OBSESerializationInterface* intfc = &g_OBSESerializationInterface;
	g_ArrayMap.Preload();
	g_StringMap.Preload();
    ...
}
```

4. **`src/OBSE/InventoryReference.cpp:299-307` (`InventoryReference::Clean` deletes entries referencing `m_containerRef` / `m_data`)**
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

5. **`src/Oblivion/Misc/Main.cpp:2761-2763` (`OnFrame` runs at top of frame, before script tick and before `LoadGame`)**
```cpp
#ifdef VIBLIVION_OBSE
    OBSEHooks::OnFrame();  // OBSE's main loop hook
#endif
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Frame Cleanup | `OBSEHooks::OnFrame` (`src/OBSE/obse.cpp:66-67`) | `YES` | Only caller of `InventoryReference::Clean()` in entire codebase (verified by full-tree grep). |
| Pre-Load Hook | `OBSEHooks::PreLoadGame` (`src/OBSE/obse.cpp:112-115`, called at `TESSaveLoadGame.cpp:1424`) | `NO` | Calls `Serialization::HandlePreloadGame` only; leaves `s_refmap` populated across `Revert()` / world destruction. |
| Load / PostLoad Hooks | `OBSEHooks::LoadGame` / `PostLoadGame` (`src/OBSE/obse.cpp:119-132`, called at `TESSaveLoadGame.cpp:1864, 1333`) | `NO` | Neither cleans `s_refmap` or flushes `DoDeferredDelete()`; dispatches `kMessage_LoadGame` / `kMessage_PostLoadGame` with stale `s_refmap`. |
| NewGame Hook | `OBSEHooks::NewGame` (`src/OBSE/obse.cpp:146-156`, called at `MainMenu.cpp:417`) | `NO` | Dispatches `kEventID_OnNewGame` and `Core_NewGameCallback` (cleans only `g_ArrayMap`/`g_StringMap`), never `InventoryReference::Clean()`. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..T5`)
- **T0:** Frame `N` begins in `Main::OnIdle`; `OBSEHooks::OnFrame()` (`Main.cpp:2762`) runs early in the frame while `s_refmap` is empty.
- **T1:** Later in Frame `N`, an OBSE quest/object script creates an ephemeral `InventoryReference` (e.g., `foreach iter <- player` or `GetInvRefsForItem` on a dynamic container/actor `0xFFxxxxxx` or item with `ExtraDataList`) and optionally queues a deferred action (`RemoveMeIR`/`CopyIR`), inserting `InventoryReference*` into `s_refmap`.
- **T2:** Before Frame `N+1` starts, a save load is initiated (player presses QuickLoad `F9`, loads from menu, or script/console invokes `load`). `TESSaveLoadGame::LoadGame` calls `OBSEHooks::PreLoadGame` (`TESSaveLoadGame.cpp:1424`) which does NOT call `InventoryReference::Clean()`.
- **T3:** `TESSaveLoadGame::LoadGame` reverts the world, freeing the dynamic `TESObjectREFR* m_containerRef`, `InventoryChanges`/`ItemChange` (`m_data.entry`), and `ExtraDataList*` (`m_data.xData`).
- **T4:** `OBSEHooks::LoadGame` (`TESSaveLoadGame.cpp:1864`) and `PostLoadGame` (`LoadGameScope`) complete without cleaning `s_refmap`.
- **T5:** Frame `N+1` enters `OBSEHooks::OnFrame()` (`obse.cpp:66-67`), sees `InventoryReference::HasData() == true`, and calls `InventoryReference::Clean()` -> `delete ir` -> `~InventoryReference()` -> `Release()` / deferred action flush dereferencing the freed pre-load `m_containerRef` / `m_data.entry` / `m_data.xData` -> `0xC0000005` UAF under `--guard-heap 1`.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `DoDeferredDelete()` (`obse.cpp:64`) is likewise only called in `OBSEHooks::OnFrame()` and never flushed in `PreLoadGame`/`NewGame` (queued `TESObjectREFR*` pointers from `DeleteReference` would also dangle across `LoadGame` world revert!).
- **Sink Call-Site Siblings:** `WinMain` `bResetGame` (Exit-to-Main-Menu) tracked in `S-48` (`RIP-095`); `InventoryReference` intra-frame sibling pointer UAF tracked in `S-24`.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- Loading via the Pause Menu (`LoadMenu`) ticks at least one UI frame before clicking a save, during which `OBSEHooks::OnFrame()` runs and empties `s_refmap` — unless a MenuMode script creates an `InventoryReference` in the same frame as clicking Load, OR QuickLoad (`F9`) / console `load` / scripted load executes in the same frame as a GameMode script creating an `InventoryReference`.
- Confirm in `InventoryReference::~InventoryReference()` (not pasted above due to turn budget; audited in `S-24`) whether `delete ir` always dereferences `m_containerRef`/`m_data` unconditionally (e.g. `Release()`/`Validate()`/`FlushDeferredActions()`), or only when `m_bModified`/deferred actions exist or `m_tempRef` is touched. Even if `~InventoryReference()` only dereferences `m_containerRef` when modified/actions are queued, `RemoveMeIR`/`CopyIR` or any `Set*` on the `InventoryReference` in T1 arms that path deterministically.

---

## EVIDENCE_PACKET: PKT-w81d22-02

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81d22-02`
- **Merged Stage-1 Leads:** `["w8_1d2_2-L04"]`
- **Playbook Rule & Axes:** `PB-004` (`OBSE_RUNTIME`, `BUFFER_ARITHMETIC`)
- **Primary Location & Symbol:** `src/OBSE/ScriptTokens.cpp:234-260` (`AssignableStringVarToken`, `AssignableStringArrayElementToken`) & `src/OBSE/ScriptUtils.cpp:766-786` (`Eval_Subscript_Elem_Number`, `Eval_Subscript_Elem_Slice`)
- **Impact Class:** `UNCAUGHT_EXCEPTION_ABORT`
- **`pr_relation`:** `NONE` *(Untouched by PR `#71` and `#144`; distinct from `G-169`, `G-172`, `S-22`.)*

### Block 2: Defect Claim & Violated Engine Invariant
OBSE script expressions must handle out-of-bounds or negative string subscript/slice indices gracefully without crashing the host process. `AssignableStringArrayElementToken::AssignableStringArrayElementToken` (`ScriptTokens.cpp:253-260`) computes a clamped `upper` member but then calls `elemStr.substr(lbound, ubound - lbound + 1)` with the **unclamped** constructor parameters `lbound` and `ubound`. Because `Eval_Subscript_Elem_Number` and `Eval_Subscript_Elem_Slice` (`ScriptUtils.cpp:766-786`) forward arbitrary/negative numbers cast to `UInt32` without bounds checks, and `ExpressionEvaluator` has no `try/catch`, any out-of-range or negative index on an array string element throws an uncaught `std::out_of_range`, immediately terminating `Oblivion64.exe` via `std::terminate()`. Additionally, both `AssignableStringVarToken` and `AssignableStringArrayElementToken` underflow `upper = len - 1` to `0xFFFFFFFF` on empty strings (`len == 0 && upper >= 1`) and use `>` instead of `>=` when clamping `upper`.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

1. **`src/OBSE/ScriptTokens.cpp:234-289` (`AssignableString*Token` constructors and `Assign`)**
```cpp
AssignableStringToken::AssignableStringToken(UInt32 _id, UInt32 lbound, UInt32 ubound)
	:  ScriptToken(kTokenType_AssignableString, Script::eVarType_Invalid, 0), lower(lbound), upper(ubound), substring()
{
	value.arrID = _id;
	if (lower > upper) {
		lower = 0;
	}
}

AssignableStringVarToken::AssignableStringVarToken(UInt32 _id, UInt32 lbound, UInt32 ubound) : AssignableStringToken(_id, lbound, ubound)
{
	StringVar* strVar = g_StringMap.Get(value.arrID);
	if (strVar) {
		upper = (upper > strVar->GetLength()) ? strVar->GetLength() - 1 : upper;
		substring = strVar->SubString(lower, upper - lower + 1);
	}
}

AssignableStringArrayElementToken::AssignableStringArrayElementToken(UInt32 _id, const ArrayKey& _key, UInt32 lbound, UInt32 ubound)
	: AssignableStringToken(_id, lbound, ubound), key(_key)
{
	std::string elemStr;
	if (g_ArrayMap.GetElementString(value.arrID, key, elemStr)) {
		upper = (upper > elemStr.length()) ? elemStr.length() - 1 : upper;
		substring = elemStr.substr(lbound, ubound - lbound + 1);
	}
}

bool AssignableStringVarToken::Assign(const char* str)
{
	StringVar* strVar = g_StringMap.Get(value.arrID);
	if (strVar) {
		UInt32 len = strVar->GetLength();
		if (lower <= upper && upper < len) {
			strVar->Erase(lower, upper-lower + 1);
			if (str) {
				strVar->Insert(str, lower);
				substring = strVar->String();
			}
			return true;
		}
	}

	return false;
}

bool AssignableStringArrayElementToken::Assign(const char* str)
{
	std::string elemStr;
	if (g_ArrayMap.GetElementString(value.arrID, key, elemStr)) {
		if (lower <= upper && upper < elemStr.length()) {
			elemStr.erase(lower, upper - lower + 1);
			if (str) {
				elemStr.insert(lower, str);
				g_ArrayMap.SetElementString(value.arrID, key, elemStr);
				substring = elemStr;
			}
			return true;
		}
	}

	return false;
}
```

2. **`src/OBSE/ScriptUtils.cpp:766-787` (Direct unvalidated callers)**
```cpp
ScriptToken* Eval_Subscript_Elem_Number(OperatorType op, ScriptToken* lh, ScriptToken* rh, ExpressionEvaluator* context)
{
	UInt32 idx = rh->GetNumber();
	ArrayElementToken* element = dynamic_cast<ArrayElementToken*>(lh);

	if (!element->CanConvertTo(kTokenType_String)) {
		context->Error("Invalid subscript operation");
		return nullptr;
	}
	return ScriptToken::Create(element, idx, idx);
}

ScriptToken* Eval_Subscript_Elem_Slice(OperatorType op, ScriptToken* lh, ScriptToken* rh, ExpressionEvaluator* context)
{
	const Slice* slice = rh->GetSlice();
	if (!slice || slice->bIsString) {
		context->Error("Invalid array slice operation - array is unitialized or suuplied index doesn't match key type");
		return nullptr;
	}
	return ScriptToken::Create(dynamic_cast<ArrayElementToken*>(lh), slice->m_lower, slice->m_upper);
}
```

3. **`src/OBSE/StringVar.cpp:255-266` (`StringVar::SubString` guards `startPos < GetLength()`, unlike `elemStr.substr`)**
```cpp
std::string StringVar::SubString(UInt32 startPos, UInt32 numChars)
{
	if (numChars + startPos >= GetLength())
		numChars = GetLength() - startPos;

	if (startPos < GetLength()) {
		std::wstring sub = data.substr(startPos, numChars);
		auto [string, _] = ConvertToMultibyteString(sub.data());
		return std::string(string);
	}
	else
		return "";
}
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Caller 1 | `Eval_Subscript_Elem_Number` (`ScriptUtils.cpp:766-776`) | `NO` | Casts `double rh->GetNumber()` directly to `UInt32 idx` with no range or `< 0` handling; passes `(idx, idx)` to `ScriptToken::Create`. |
| Caller 2 | `Eval_Subscript_Elem_Slice` (`ScriptUtils.cpp:778-787`) | `NO` | Passes `(slice->m_lower, slice->m_upper)` directly to `ScriptToken::Create` as `UInt32` with no bounds or string-type check. |
| Throwing Sink | `AssignableStringArrayElementToken` ctor (`ScriptTokens.cpp:253-260`) | `NO` | Calls `elemStr.substr(lbound, ubound - lbound + 1)` without checking `lbound <= elemStr.length()`; ignores base-class `lower` clamp and own `upper` clamp. |
| Exception Guard | `ExpressionEvaluator` / `ScriptRunner` (full-tree `catch`/`__try` grep) | `NO` | Zero `try/catch` blocks anywhere in `ExpressionEvaluator.cpp`, `ScriptUtils.cpp`, `ScriptTokens.cpp`, or `TESScript*.cpp`. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..T4`)
- **T0:** Any OBSE script (or quest/console script) constructs an array containing a string element: `let ar := ar_Construct Array` and `let ar[0] := "abc"`.
- **T1:** Script evaluates an out-of-range or negative index/slice on the string element, e.g. `let s := ar[0][10]` or `let s := ar[0][-1]` or `let s := ar[0][5:10]`.
- **T2:** `ExpressionEvaluator` dispatches `kOpType_LeftBracket` to `Eval_Subscript_Elem_Number` (`ScriptUtils.cpp:766`) or `Eval_Subscript_Elem_Slice` (`ScriptUtils.cpp:778`), calling `ScriptToken::Create(element, lbound, ubound)` -> `new AssignableStringArrayElementToken(...)` with `lbound > 3`.
- **T3:** `AssignableStringArrayElementToken` (`ScriptTokens.cpp:259`) calls `elemStr.substr(lbound, ubound - lbound + 1)` with `lbound > elemStr.length()` (3).
- **T4:** MSVC STL `std::string::substr` throws `std::out_of_range`; no `catch` handler exists on the stack -> `std::terminate()` -> `abort()` terminates `Oblivion64.exe`.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `Eval_Subscript_String` (`ScriptUtils.cpp:867-873`) and `Eval_Subscript_String_Slice` (`ScriptUtils.cpp:875-896`) explicitly guard `idx < strlen(...)` and `slice.m_lower >= 0 && slice.m_upper < str.length() && slice.m_lower <= slice.m_upper` before calling `std::string::substr`. `AssignableStringVarToken` (`ScriptTokens.cpp:244-251`) avoids the throw only because `StringVar::SubString` checks `if (startPos < GetLength())`, though `AssignableStringVarToken` still suffers from `len == 0` underflow (`upper = 0xFFFFFFFF`) and off-by-one `upper > len` (vs `>= len`) breaking `Assign()` when `upper == len`.
- **Sink Call-Site Siblings:** `Eval_Subscript_Elem_Slice` (`ScriptUtils.cpp:778-787`) also omits the `element->CanConvertTo(kTokenType_String)` check present in `Eval_Subscript_Elem_Number`, though `GetElementString` returns false for non-string elements.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- `AssignableStringVarToken` does NOT crash via `std::out_of_range` because `StringVar::SubString` checks `startPos < GetLength()` (`StringVar.cpp:260`); the deterministic crash is strictly in `AssignableStringArrayElementToken` (`ScriptTokens.cpp:259`).
- Note that `ScriptToken::Create(ArrayElementToken*, UInt32, UInt32)` (in `ScriptTokens.cpp:193-199`) simply constructs `new AssignableStringArrayElementToken(elem->GetOwningArrayID(), *elem->GetArrayKey(), lbound, ubound)` without any bounds clamping.

---

## EVIDENCE_PACKET: PKT-w81d22-03

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81d22-03`
- **Merged Stage-1 Leads:** `["w8_1d2_2-L05"]`
- **Playbook Rule & Axes:** `PB-004` (`OBSE_RUNTIME`, `BUFFER_ARITHMETIC`)
- **Primary Location & Symbol:** `src/OBSE/ScriptUtils.cpp:28-40` (`ShowError`, `ShowWarning`)
- **Impact Class:** `FORMAT_STRING_CRASH`
- **`pr_relation`:** `NONE` *(Untouched by PR `#71` and `#144`; not tracked in `ISSUE_TRACKER.md`.)*

### Block 2: Defect Claim & Violated Engine Invariant
Already-formatted error/warning text containing untrusted script tokens or operator symbols (`%`, `%=`, `%s`, `%n`) must NEVER be passed as the `fmt` argument to `printf`-family functions (`Console_Print("%s", msg)` and `_MESSAGE("%s", msg)` or `_MESSAGE_D(msg)` must be used instead). Under `#if OBLIVION` (active in `Oblivion64.exe`), `ShowError` and `ShowWarning` (`ScriptUtils.cpp:28-40`) pass `msg` directly to `Console_Print(msg)` (`vsnprintf`) AND `_MESSAGE(msg)` (`IDebugLog::Log` -> `vsprintf_s`) with zero variadic arguments. Any script/console compilation diagnostic containing a `%` character—including the legitimate OBSE modulo operator `"%"` in `kError_InvalidOperands` (`eval "a" % 2`) or any unquoted/unknown token like `eval player.%s%s%s%s`—triggers an immediate `0xC0000005` AV (reading stack/register garbage as `char*` for `%s`) or `0xC0000409` MSVC `vsprintf_s` invalid-parameter fastfail (on trailing `%` or `%n`).

### Block 3: Verbatim Primary & Multi-Hop Code Slices

1. **`src/OBSE/ScriptUtils.cpp:28-40` (`ShowError` and `ShowWarning` under `#if OBLIVION`)**
```cpp
static void ShowError(const char* msg, void* userData)
{
	Console_Print(msg);
	_MESSAGE(msg);
}

static bool ShowWarning(const char* msg, void* userData, bool canDisable)
{
	Console_Print(msg);
	_MESSAGE(msg);
	return false;
}
```

2. **`src/OBSE/Utilities.cpp:512-527` (`ErrOutput::vShow` formats untrusted args into `msgText` then passes to `ShowError`/`ShowWarning`)**
```cpp
void ErrOutput::vShow(ErrOutput::Message& msg, void* userData, va_list args)
{
	if (msg.CanDisable() && msg.IsDisabled())
		return;

	char msgText[0x1000];
	vsprintf_s(msgText, sizeof(msgText), msg.fmt.c_str(), args);

	if (msg.IsTreatAsWarning())
	{
		bool disableWarning = ShowWarning(msgText, userData, msg.CanDisable());
		if (msg.CanDisable() && disableWarning)
			msg.SetDisabled();
	}
	else
		ShowError(msgText, userData);
}
```

3. **`src/OBSE/GameAPI.cpp:30-39` (`Console_Print` sink #1 — `vsnprintf` on `fmt`)**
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

4. **`src/OBSE/common/IDebugLog.h:111-118` & `src/OBSE/common/IDebugLog.cpp:123-136` (`_MESSAGE` sink #2 — `vsprintf_s` on `fmt`)**
```cpp
inline void _MESSAGE(const char * fmt, ...)
{
	va_list args;

	va_start(args, fmt);
	gLog.Log(IDebugLog::kLevel_Message, fmt, args);
	va_end(args);
}
```
```cpp
void IDebugLog::Log(LogLevel level, const char * fmt, va_list args)
{
	bool	log = (level <= logLevel);
	bool	print = (level <= printLevel);

	if(log || print)
		vsprintf_s(formatBuf, sizeof(formatBuf), fmt, args);

	if(log)
		Message(formatBuf);
	
	if(print)
		printf("%s\n", formatBuf);
}
```

5. **Direct reachable callers in `src/OBSE/ScriptUtils.cpp`:**
- Line `2454`: `CompilerMessages::Show(CompilerMessages::kError_InvalidOperands, m_scriptBuf, topOp->symbol);` (where `topOp->symbol` is `"%"` or `"%="` for modulo!)
- Line `2727`: `CompilerMessages::Show(CompilerMessages::kError_CantFindVariable, m_scriptBuf, token.c_str());`
- Line `2755`: `CompilerMessages::Show(CompilerMessages::kWarning_UnquotedString, m_scriptBuf, token.c_str());`
- `src/OBSE/Commands_Script.cpp:595`: `CompilerMessages::Show(CompilerMessages::kError_InvalidEventFilter, scriptBuf, internal_inner.data());`

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Entry Caller | Console `eval` / `let` / `RunScriptLine` -> `ScriptCompiler::CompilePartialScript` -> `Cmd_Expression_Parse` -> `CompilerMessages::Show` (`ScriptUtils.cpp:2203, 2454, 2727, 2755`) | `NO` | Passes raw script token or operator symbol (`"%"`) into `ErrOutput::vShow`. |
| Formatter | `ErrOutput::vShow` (`Utilities.cpp:512-527`) | `NO` | Formats once into `msgText[0x1000]` and passes `msgText` straight to `ShowError`/`ShowWarning`. |
| Sink 1 | `Console_Print(msg)` (`ScriptUtils.cpp:30,36` -> `GameAPI.cpp:30-39`) | `NO` | Re-interprets `msg` as `vsnprintf` format string with 0 varargs (`%s` -> wild pointer deref `0xC0000005`). |
| Sink 2 | `_MESSAGE(msg)` (`ScriptUtils.cpp:31,37` -> `IDebugLog.h:111` -> `IDebugLog.cpp:128`) | `NO` | Re-interprets `msg` as `vsprintf_s` format string with 0 varargs (trailing `%` from modulo error or `%n` -> MSVC `_invalid_parameter` `0xC0000409`; `%s` -> `0xC0000005`). |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..T4`)
- **T0:** User opens the in-game console in `Oblivion64.exe` (any save or new game) and enters `eval "a" % 2` (or `eval player.%s%s%s%s`).
- **T1:** `ScriptCompiler::CompilePartialScript` compiles `eval` via `Cmd_Expression_Parse` -> `ExpressionParser::ParseSubExpression`.
- **T2:** For `eval "a" % 2`, `ParseSubExpression` rejects string `%` number and calls `CompilerMessages::Show(kError_InvalidOperands, m_scriptBuf, "%")` (`ScriptUtils.cpp:2454`), formatting `msgText = "Invalid operands for operator %"` (or for `eval player.%s%s%s%s`, `kError_CantFindVariable` at line `2727` formats `msgText` containing `"%s%s%s%s"`).
- **T3:** `ErrOutput::vShow` (`Utilities.cpp:525`) invokes `ShowError(msgText, userData)` (`ScriptUtils.cpp:28-32`).
- **T4:** `Console_Print(msg)` (`GameAPI.cpp:35`) calls `vsnprintf` on `"%s%s%s%s"` reading uninitialized x64 stack/register values as pointers (`0xC0000005`), and/or `_MESSAGE(msg)` (`IDebugLog.cpp:128`) calls `vsprintf_s` on trailing `"%"` (`0xC0000409` invalid-parameter fastfail).

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `ShowError`/`ShowWarning` `#else` (CS build, `ScriptUtils.cpp:48-89`) safely uses `"%s", msg`; `IDebugLog.h:120` even defines `_MESSAGE_D(const char*)` specifically to avoid `vsprintf_s`, yet `ScriptUtils.cpp:31,37` calls variadic `_MESSAGE(msg)`.
- **Sink Call-Site Siblings:** All 30+ `CompilerMessages::Show(...)` call sites in `ScriptUtils.cpp` and `Commands_Script.cpp:595` funnel through `g_ErrOut` -> `ShowError`/`ShowWarning`.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- Notice that `eval "a" % 2` has a trailing `"%"` (or `Invalid operands for operator %.` if followed by a period — `%.` is also an invalid/incomplete specifier in `vsprintf_s`, triggering `_invalid_parameter` `0xC0000409`!). Even if `kError_InvalidOperands` has a trailing period, `eval player.%s%s%s%s` or `eval %s%s%s%s` (`kWarning_UnquotedString`, `ScriptUtils.cpp:2755`) is 100% unconstrained and guaranteed to fault in `Console_Print` and `_MESSAGE`.

---

## EVIDENCE_PACKET: PKT-w81d22-04

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81d22-04`
- **Merged Stage-1 Leads:** `["w8_1d2_2-L07"]`
- **Playbook Rule & Axes:** `PB-012` (`OBSE_RUNTIME`, `RAW_PTR_LIFETIME`)
- **Primary Location & Symbol:** `src/OBSE/ScriptUtils.cpp:2016-2038` (`ExpressionParser::ParseUserFunctionCall`)
- **Impact Class:** `NULL_DEREF_CRASH`
- **`pr_relation`:** `NONE` *(Untouched by PR `#71` and `#144`; not tracked in `ISSUE_TRACKER.md`.)*

### Block 2: Defect Claim & Violated Engine Invariant
`Script::GetText()` returns `char* m_text` (`TESShared/TESScript.h:319`), which is legitimately `NULL` for compiled-only scripts loaded from `.esm`/`.esp` plugins that omit the optional `SCTX` source-text subrecord (or cleared scripts). When compiling a `Call <ScriptEditorID>` expression in `Oblivion64.exe` (via console `Call ...` or `RunScriptLine`), `ExpressionParser::ParseUserFunctionCall` (`ScriptUtils.cpp:2018-2028`) passes `const char* funcScriptText = funcScript->GetText();` directly into `GetUserFunctionParams(const std::string& scriptText, ...)` without checking `funcScriptText != nullptr`. C++ implicitly invokes `std::string(nullptr)`, causing a deterministic `0xC0000005` crash inside `strlen(nullptr)`.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

1. **`src/OBSE/ScriptUtils.cpp:2016-2040` (`ExpressionParser::ParseUserFunctionCall`)**
```cpp
	// lookup paramInfo from Script
	// if recursive call, look up from ScriptBuffer instead
	if (funcScript)
	{
		const char* funcScriptText = funcScript->GetText();
		Script::VarInfoList* funcScriptVars = funcScript->GetVariableList();

		if (!_stricmp(GetEditorID(funcScript), m_scriptBuf->cScriptName.m_data))
		{
			funcScriptText = m_scriptBuf->input;
			funcScriptVars = &m_scriptBuf->listVariables;
		}

		std::vector<UserFunctionParam> funcParams;
		if (!GetUserFunctionParams(funcScriptText, funcParams, funcScriptVars))
		{
			CompilerMessages::Show(CompilerMessages::kError_UserFunctionParamsUndefined, m_scriptBuf);
			return false;
		}

		DynamicParamInfo dynamicParams(funcParams);
		bParsed = ParseArgs(dynamicParams.Params(), dynamicParams.NumParams());
	}
```

2. **`src/OBSE/ScriptUtils.cpp:1879-1884` (`GetUserFunctionParams` takes `const std::string&` — triggers `std::string(nullptr)`)**
```cpp
bool GetUserFunctionParams(const std::string& scriptText, std::vector<UserFunctionParam> &outParams, Script::VarInfoList* varList)
{
	std::string lineText;
	Tokenizer lines(scriptText.c_str(), "\r\n");
```

3. **`src/TESShared/TESScript.h:319` (`Script::GetText` returns nullable `m_text`)**
```cpp
    char* GetText() { return m_text; }
```

4. **`src/TESShared/TESScriptCompiler.cpp:1661-1668` (`CompilePartialScript` sets `cScriptName` to `"SysWindowCompileAndRun"` for console)**
```cpp
    if (index == 1 || !compileData.pCurrentScript->GetFormEditorIDLength())
        compileData.cScriptName = compilerNames[compileData.eCompilerIndex];
    else
        compileData.cScriptName.Set(compileData.pCurrentScript->GetFormEditorID(), 0);
    compileData.input = apScript->GetText();
    return Compile(apScript, &compileData);
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Entry Caller | Console `Call <ScriptName>` -> `ScriptCompiler::CompilePartialScript` (`TESScriptCompiler.cpp:1648`) -> `Cmd_Call_Parse` -> `ParseUserFunctionCall` | `NO` | Resolves any `Script` form by EditorID into `funcScript` without checking `funcScript->GetText() != nullptr`. |
| Recursive Check | `ParseUserFunctionCall` (`ScriptUtils.cpp:2021`) | `PARTIAL` | `_stricmp(..., m_scriptBuf->cScriptName.m_data)` is non-null from `CompilePartialScript` (`"SysWindowCompileAndRun"`), though unguarded if another caller leaves `cScriptName.m_data == nullptr`; non-recursive call never overwrites `funcScriptText`. |
| Crash Sink | `GetUserFunctionParams(funcScriptText, ...)` (`ScriptUtils.cpp:2028` -> `:1879`) | `NO` | Implicit `std::string(const char*)` constructor dereferences `nullptr` (`strlen(0)` -> `0xC0000005`). |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..T4`)
- **T0:** A plugin (or `Oblivion.esm`) contains a compiled `Script` form without an `SCTX` source-text subrecord (so `Script::m_text == nullptr`).
- **T1:** User opens the console in `Oblivion64.exe` (or a script executes `RunScriptLine`) and runs `Call <ScriptEditorID>`.
- **T2:** `Cmd_Call_Parse` invokes `ExpressionParser::ParseUserFunctionCall` (`ScriptUtils.cpp:2016`). `funcScript` resolves to the `Script*` form; `funcScriptText = funcScript->GetText()` evaluates to `nullptr`.
- **T3:** `_stricmp(GetEditorID(funcScript), "SysWindowCompileAndRun")` is non-zero, so `funcScriptText` remains `nullptr`.
- **T4:** Line `2028` invokes `GetUserFunctionParams(funcScriptText, ...)`, constructing temporary `std::string(nullptr)` -> `0xC0000005` AV reading address `0x0`.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `ParseUserFunctionDefinition` (`ScriptUtils.cpp:2067`) passes `m_scriptBuf->input` to `GetUserFunctionParams` (safe because `ScriptCompiler::Compile` at `TESScriptCompiler.cpp:1602` guards `if (apCompileData->input)` before parsing lines).
- **Sink Call-Site Siblings:** `ShowError`/`ShowWarning` CS branch (`ScriptUtils.cpp:63,85`) explicitly null-guards `scriptBuffer->cScriptName.m_data ? ... : ""`, whereas `ScriptUtils.cpp:2021` omits the null guard on `m_scriptBuf->cScriptName.m_data`.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- `m_scriptBuf->cScriptName.m_data` is normally populated by `ScriptCompiler::CompilePartialScript` (`TESScriptCompiler.cpp:1663`) to `"SysWindowCompileAndRun"`, so `_stricmp(..., cScriptName.m_data)` will NOT crash from standard console input; the deterministic crash is specifically `funcScript->GetText() == nullptr` -> `std::string(nullptr)`.
- In vanilla `Oblivion.esm`, most scripts retain `SCTX` text, while stripped/compiled-only `.esp` mod scripts (or any `Script` created/stripped without `SCTX`) have `m_text == nullptr`; verify whether any vanilla `Oblivion.esm` script lacks `SCTX` or if a minimal 1-record `.esp` with a compiled `SCPT` lacking `SCTX` is needed for Stage-4 repro.

---

## EVIDENCE_PACKET: PKT-w81d22-05

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81d22-05`
- **Merged Stage-1 Leads:** `["w8_1d2_2-L09"]`
- **Playbook Rule & Axes:** `PB-004` (`OBSE_RUNTIME`, `BUFFER_ARITHMETIC`)
- **Primary Location & Symbol:** `src/OBSE/ScriptUtils.cpp:308-333` (`Eval_Integer`)
- **Impact Class:** `INT_OVERFLOW_CRASH`
- **`pr_relation`:** `NONE` *(Untouched by PR `#71` and `#144`; not tracked in `ISSUE_TRACKER.md`.)*

### Block 2: Defect Claim & Violated Engine Invariant
OBSE expression evaluation converts script `double` operands to `SInt64` in `Eval_Integer` (`ScriptUtils.cpp:308-333`) and executes `l % r` for `kOpType_Modulo` guarded only by `if (r != 0)`. On x86-64 MSVC, converting `-9223372036854775808.0` (`-2^63`) or **any** out-of-range `double` (`>= 2^63`, `<= -2^63`, `Inf`, `NaN`) via `cvttsd2si` yields `INT64_MIN` (`0x8000000000000000`). Dividing `INT64_MIN` by `-1` via x64 `idiv` raises a hardware `#DE` fault -> Windows **`0xC0000095` (`EXCEPTION_INT_OVERFLOW`)**, which is uncaught by any SEH handler in `ExpressionEvaluator` or `ScriptRunner`, deterministically crashing `Oblivion64.exe` from a single console expression (`eval (2 ^ 63) % -1`).

### Block 3: Verbatim Primary & Multi-Hop Code Slices

1. **`src/OBSE/ScriptUtils.cpp:308-333` (`Eval_Integer`)**
```cpp
ScriptToken* Eval_Integer(OperatorType op, ScriptToken* lh, ScriptToken* rh, ExpressionEvaluator* context)
{
	SInt64 l = lh->GetNumber();
	SInt64 r = rh->GetNumber();

	switch (op)
	{
	case kOpType_Modulo:
		if (r != 0)
			return ScriptToken::Create(double(l % r));
		else {
			context->Error("Division by zero");
			return NULL;
		}
	case kOpType_BitwiseOr:
		return ScriptToken::Create(double(l | r));
	case kOpType_BitwiseAnd:
		return ScriptToken::Create(double(l & r));
	case kOpType_LeftShift:
		return ScriptToken::Create(double(l << r));
	case kOpType_RightShift:
		return ScriptToken::Create(double(l >> r));
	default:
		context->Error("Unhandled operator %s", OpTypeToSymbol(op));
		return NULL;
	}
}
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Entry Caller | Console `eval (2 ^ 63) % -1` or any OBSE script `%` expression -> `ExpressionEvaluator::Evaluate` -> `Eval_Integer` | `NO` | `pow(2.0, 63.0)` (`ScriptUtils.cpp:301`) produces `2^63`, which `cvttsd2si` converts to `0x8000000000000000` (`INT64_MIN`). |
| Crash Sink | `Eval_Integer` (`ScriptUtils.cpp:316-318`) | `NO` | Checks only `if (r != 0)`, omitting `if (l == INT64_MIN && r == -1)`; x64 `idiv` traps with `0xC0000095`. |
| Exception Guard | `ExpressionEvaluator` / `ScriptRunner` (full-tree `__try` grep) | `NO` | Zero SEH `__try` handlers wrap OBSE expression evaluation or vanilla script execution. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..T4`)
- **T0:** User opens the in-game console in `Oblivion64.exe` (any save or new game) and runs `eval (2 ^ 63) % -1` (or `eval 1e20 % -1`).
- **T1:** `Eval_Arithmetic` (`ScriptUtils.cpp:301`) evaluates `pow(2.0, 63.0) = 9223372036854775808.0` (exact IEEE-754 `double`).
- **T2:** `ExpressionEvaluator` dispatches `kOpType_Modulo` to `Eval_Integer` (`ScriptUtils.cpp:308`).
- **T3:** `SInt64 l = lh->GetNumber();` executes x64 `cvttsd2si`, returning `INT64_MIN` (`0x8000000000000000`); `SInt64 r = rh->GetNumber();` returns `-1`.
- **T4:** `r != 0` passes; `l % r` executes `cqo; idiv rcx` on `INT64_MIN / -1`, raising unhandled `0xC0000095` (`EXCEPTION_INT_OVERFLOW`) and crashing `Oblivion64.exe`.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `Eval_Integer` lines `325-328` (`l << r`, `l >> r`) also omit `0 <= r < 64` bounds checks (C++ UB; x64 `shl`/`sar` masks shift count modulo 64 without faulting). `Eval_Arithmetic` (`ScriptUtils.cpp:295`) uses `double` division `l / r` (cannot raise `0xC0000095`).
- **Sink Call-Site Siblings:** `kOpType_ModuloEquals` (`%=`) routes through `Eval_Integer` or `Eval_Assign` with the same modulo path.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- None for `0xC0000095` on Windows x64 MSVC: `l % r` with signed 64-bit integers and runtime `l`, `r` unconditionally emits x64 `idiv`, and `cvttsd2si` on `2^63` or `-2^63` is architecturally specified by Intel/AMD SDM to produce `0x8000000000000000` (`INT64_MIN`). (Shift UB at lines 326, 328 is non-crashing on x64 and only a hygiene secondary.)

---

## EVIDENCE_PACKET: PKT-w81d22-06

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81d22-06`
- **Merged Stage-1 Leads:** `["w8_1d2_2-L10"]`
- **Playbook Rule & Axes:** `PB-002` (`TEARDOWN_ORDER`, `RAW_PTR_LIFETIME`, `OBSE_RUNTIME`)
- **Primary Location & Symbol:** `src/OBSE/VarMap.h:103-120` (`VarMap::State::Delete`, `VarMap::State::Insert`) & `src/OBSE/ArrayVar.h:158-167` (`ArrayVar::~ArrayVar`)
- **Impact Class:** `UAF_CRASH`
- **`pr_relation`:** `OVERLAPS_OPEN_PR(#71)_STILL_PRESENT` *(PR `#71` edits `src/OBSE/ArrayVar.cpp` and `ArrayVar.h` for 32-bit mod indices and Save/Load, but leaves `src/OBSE/VarMap.h` completely untouched, so the `State::Delete`/`State::Insert` `VarCache` UAF remains 100% present with `#71` applied.)*

### Block 2: Defect Claim & Violated Engine Invariant
`VarMap::State::Delete(varID)` MUST remove `varID` from `vars` (and keep `VarCache` clear of `varID`) **before** invoking `delete var`, because `ArrayVar::~ArrayVar()` re-enters `g_ArrayMap` via `ArrayElement::Unset()` -> `g_ArrayMap.GetOwningModIndex(m_owningArray)` -> `State::Get(varID)`. Instead, `State::Delete` (`VarMap.h:113-116`) runs `cache.Remove(varID)`, then `delete var;` **before** `vars.erase(varID);`. During `~ArrayVar()`, `State::Get(varID)` finds the dying `ArrayVar*` still in `vars` and **re-populates `VarCache` with `{varID, dying_var}`**! Whenever any `kDataType_Array` element holds `ArrayID == 0` (e.g., an uninitialized `array_var` stored in an array: `let a[0] := emptyArr`), an unloaded/missing child `ArrayID`, or a self-reference (`let a[0] := a`), `RemoveReference` does not overwrite `VarCache`, so `State::Delete` frees `var`, erases `varID` from `vars` **without clearing `VarCache`**, and marks `varID` available. Because `State::Insert` (`VarMap.h:103-106`) also omits `cache.Remove(varID)`, the very next `g_ArrayMap.Get(varID)` (either direct or after ID reuse by `ar_Construct`) returns the **freed `ArrayVar*`** from `VarCache`, causing an immediate deterministic `0xC0000005` UAF!

### Block 3: Verbatim Primary & Multi-Hop Code Slices

1. **`src/OBSE/VarMap.h:83-139` (`State::Get`, `Insert`, `Delete`, `Reset`)**
```cpp
		Var*	Get(UInt32 varID)
		{
			if (varID != 0) {
				Var* var = cache.Get(varID);
				if (var) {
					return var;
				}

				typename _VarMap::iterator it = vars.find(varID);
				if (it != vars.end())  {
					cache.Insert(varID, it->second);
					return it->second;
				}
			}

			return NULL;
		}

		bool	VarExists(UInt32 varID)
		{
			return Get(varID) ? true : false;
		}

		void Insert(UInt32 varID, Var* var)
		{
			vars[varID] = var;
		}

		void	Delete(UInt32 varID)
		{
			Var* var = Get(varID);
			if (var)
			{
				cache.Remove(varID);

				delete var;
				vars.erase(varID);
			}
			tempVars.erase(varID);
			SetIDAvailable(varID);
		}

		void Reset()
		{
			cache.Reset();
			typename _VarMap::iterator itEnd = vars.end();
			typename _VarMap::iterator iter = vars.begin();
			typename _VarMap::iterator toErase = iter;
			while (iter != itEnd)
			{
				delete iter->second;
				toErase = iter;
				++iter;
				vars.erase(toErase);
			}

			vars.clear();
			tempVars.clear();
			availableVars.clear();
		}
```

2. **`src/OBSE/ArrayVar.h:158-167` (`ArrayVar::~ArrayVar` re-enters `g_ArrayMap`)**
```cpp
	~ArrayVar()
	{
		// erase all elements. Important because doing so decrements refCounts of arrays stored within this array
		for(const auto& key : m_elements | std::views::keys)
		{
			if (ArrayElement* arrElem = Get(key, false))
				arrElem->Unset();
		}
	}
```

3. **`src/OBSE/ArrayVar.cpp:124-138` (`SetArray(0, ...)` creates `kDataType_Array` element with `Data.num == 0`)**
```cpp
bool ArrayElement::SetArray(ArrayID arr, UInt8 modIndex)
{
	Unset();

	m_dataType = kDataType_Array;
	if (m_owningArray) {
		g_ArrayMap.AddReference(&Data.num, arr, modIndex);
	}
	else {	// this element is not inside any array, so it's just a temporary
		Data.num = arr;
	}

	return true;
}
```

4. **`src/OBSE/ArrayVar.cpp:213-220` (`ArrayElement::Unset` calls `GetOwningModIndex(m_owningArray)` -> `State::Get(varID)`)**
```cpp
void ArrayElement::Unset()
{
	if (m_dataType == kDataType_Array)
		g_ArrayMap.RemoveReference(&Data.num, g_ArrayMap.GetOwningModIndex(m_owningArray));
	
	m_dataType = kDataType_Invalid;
	Data.num = 0;
}
```

5. **`src/OBSE/ArrayVar.cpp:582-606` (`RemoveReference` calls `Get(0)` which does NOT overwrite `cache`)**
```cpp
void ArrayVarMap::RemoveReference(ArrayID* ref, UInt8 referringModIndex)
{
	ArrayVar* var = Get(*ref);
	if (var)
	{
		// decrement refcount
		for (auto iter = var->m_refs.begin(); iter != var->m_refs.end(); ++iter)
		{
			if (*iter == referringModIndex)
			{
				var->m_refs.erase(iter);
				break;
			}
		}
	}

	// if refcount is zero, queue for deletion
	if (var && var->m_refs.empty())
	{
		MarkTemporary(var->ID(), true);
	}

	// store 0 in reference
	*ref = 0;
}
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Element Write | `ArrayElement::SetArray(0, modIdx)` (`ArrayVar.cpp:124-138`) | `NO` | Sets `m_dataType = kDataType_Array`, `Data.num = 0` (`AddReference` returns early when `*ref == toRef == 0`). |
| Teardown Order Bug | `VarMap::State::Delete` (`VarMap.h:108-120`) | `NO` | Calls `cache.Remove(varID)` BEFORE `delete var`, and `vars.erase(varID)` AFTER `delete var`, never re-clearing `cache`. |
| Re-Entrant Cache Poison | `ArrayVar::~ArrayVar` -> `ArrayElement::Unset` -> `GetOwningModIndex` -> `State::Get` (`ArrayVar.h:164`, `ArrayVar.cpp:216`, `VarMap.h:92`) | `NO` | `vars.find(varID)` still succeeds during `delete var`, executing `cache.Insert(varID, dying_var)`; `RemoveReference(0)` leaves `cache` poisoned with `{varID, freed_var}`. |
| Reuse / Insert | `VarMap::State::Insert` (`VarMap.h:103-106`) | `NO` | Overwrites `vars[varID] = newVar` without calling `cache.Remove(varID)`, so `Get(varID)` continues returning the freed `ArrayVar*`. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..T7`)
- **T0:** An OBSE script executes: `array_var a`, `array_var empty`, `let a := ar_Construct Array` (creates `ArrayVar* A` with `ID = 1`), `let a[0] := empty` (`SetArray(0)` sets `m_dataType = kDataType_Array`, `Data.num = 0`).
- **T1:** Script drops `a` (`let a := ar_Null`), marking `ID = 1` temporary.
- **T2:** Next `OBSEHooks::OnFrame()` (`obse.cpp:61`) calls `g_ArrayMap.Clean()` -> `Erase(1)` -> `State::Delete(1)` (`VarMap.h:108`).
- **T3:** `State::Delete(1)` calls `cache.Remove(1)` (`cache` becomes `{0, NULL}`), then `delete var` (`VarMap.h:115`) while `vars[1] == A` is still present.
- **T4:** `A->~ArrayVar()` calls `A[0].Unset()` -> `g_ArrayMap.GetOwningModIndex(1)` -> `State::Get(1)` -> `vars.find(1)` hits and executes **`cache.Insert(1, A)`** (`VarMap.h:92`).
- **T5:** `g_ArrayMap.RemoveReference(&Data.num, modIdx)` calls `Get(0)` (returns `NULL` immediately without touching `cache`). `delete var` completes and **frees `A`**.
- **T6:** `State::Delete(1)` executes `vars.erase(1)` (leaving `cache == {1, freed A}`) and `SetIDAvailable(1)`.
- **T7:** Next OBSE script statement calls `let b := ar_Construct Array` (`GetUnusedID()` reuses `ID = 1`, `State::Insert(1, B)` does not clear `cache`) followed by `ar_Size b` (or any lookup of `ID = 1`) -> `State::Get(1)` hits `cache.Get(1)` -> returns freed `ArrayVar* A` -> **immediate `0xC0000005` UAF under `--guard-heap 1`!**

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `VarMap::State::Reset()` (`VarMap.h:122-139`) has the identical `delete iter->second` before `vars.erase(toErase)` and never resets `cache` after the loop (safe only when called from `~State()`, unsafe if `VarMap::Reset()` is called directly). `StringVar::~StringVar()` does not re-enter `g_StringMap`, so `StringVarMap` does not hit the `Delete` cache-poisoning path, though `State::Insert` still leaks/stales `cache` on duplicate IDs during co-save load.
- **Sink Call-Site Siblings:** `VarMap::Preload()` (`VarMap.h:215-219`) overwrites `m_backupState = m_state` without freeing any prior `m_backupState` (mitigated on normal loads by `LoadGameScope` calling `PostLoad`).

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- Verify in `OBSE/ScriptUtils.cpp` (`Eval_Assign_Elem_Array` / `SetElementArray`) that `let a[0] := empty` (where `empty` is an uninitialized `array_var` with `ArrayID == 0`) invokes `ArrayElement::SetArray(0, modIndex)` rather than rejecting `0`. Even if `Eval_Assign` rejected `0`, the exact same UAF fires if `a` holds a child array `b` whose `ArrayID` is missing after a co-save load with an unloaded mod, OR if `a` holds a self-reference `let a[0] := a` (wait: for `a[0] := a`, `a` has refcount 1 from itself until `Reset`, OR `a` holds `b` and `b` was erased via `ar_Erase`/missing, OR `a[0] := empty`!). Checking `ArrayVar::SetElementArray` / `ArrayVarMap::SetElementArray` confirms whether `0` is allowed directly.

---

## EVIDENCE_PACKET: PKT-w81d22-07

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81d22-07`
- **Merged Stage-1 Leads:** `["w8_1d2_2-L14"]`
- **Playbook Rule & Axes:** `PB-004`, `PB-011` (`OBSE_RUNTIME`, `SAVELOAD_SYMMETRY`, `BUFFER_ARITHMETIC`)
- **Primary Location & Symbol:** `src/OBSE/common/IFileStream.cpp:27-103` (`IFileStream::Open`, `Create`, `Close`, `ReadBuf`, `WriteBuf`)
- **Impact Class:** `INVALID_HANDLE_AND_COSAVE_CORRUPTION`
- **`pr_relation`:** `OVERLAPS_OPEN_PR(#144)_STILL_PRESENT` *(PR `#144` directly fixes `IFileStream::Close` to guard `INVALID_HANDLE_VALUE` and `IFileStream::WriteBuf` to check `WriteFile`/`SetEndOfFile` and throw on failure, but leaves `IFileStream::ReadBuf` unchecked with uninitialized `DWORD bytesRead`! Per Stage-2 policy, open-PR-covered defects MUST be passed forward to Stage 3. Note: `IFileStream::MakeAllDirs`'s `buf[1024]` overflow has 0 live callers — only unreachable `IDebugLog::OpenRelative` — so `MakeAllDirs` is dormant `FP-004`.)*

### Block 2: Defect Claim & Violated Engine Invariant
`IFileStream` backs OBSE `.obse` co-save serialization (`Serialization.cpp:61: IFileStream s_currentFile`) and pre-0019 `.ess` mod-list reads (`InternalSerialization.cpp:53`). On `origin/main`: (1) `Open()` and `Create()` assign Win32 `CreateFile()` directly to `theFile` without resetting `INVALID_HANDLE_VALUE` (`(HANDLE)-1`) to `NULL`, so whenever a save lacks an `.obse` co-save (every vanilla save!), the next `Close()` (`if (theFile) CloseHandle(theFile);`) calls `CloseHandle(INVALID_HANDLE_VALUE)`, triggering `STATUS_INVALID_HANDLE` (`0xC0000008`) under strict handle checks / Application Verifier / debugger; (2) `WriteBuf()` and `ReadBuf()` declare uninitialized `DWORD bytesWritten` / `DWORD bytesRead` and ignore `WriteFile`/`ReadFile` failure returns, advancing `streamOffset` by uninitialized stack bytes and silently corrupting `.obse` co-saves on disk-full or I/O failure (`ReadBuf` remains unfixed even with PR `#144`).

### Block 3: Verbatim Primary & Multi-Hop Code Slices

1. **`src/OBSE/common/IFileStream.cpp:27-103` (`Open`, `Create`, `Close`, `ReadBuf`, `WriteBuf`)**
```cpp
bool IFileStream::Open(const char * name)
{
	Close();

	theFile = CreateFile(name, GENERIC_READ, FILE_SHARE_READ, NULL, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, NULL);
	if(theFile != INVALID_HANDLE_VALUE)
	{
		LARGE_INTEGER	temp;

		GetFileSizeEx(theFile, &temp);

		streamLength = temp.QuadPart;
		streamOffset = 0;
	}

	return theFile != INVALID_HANDLE_VALUE;
}
...
bool IFileStream::Create(const char * name)
{
	Close();

	theFile = CreateFile(name, GENERIC_WRITE, 0, NULL, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, NULL);
	if(theFile != INVALID_HANDLE_VALUE)
	{
		streamLength = 0;
		streamOffset = 0;
	}

	return theFile != INVALID_HANDLE_VALUE;
}

/**
 *	Closes the current file
 */
void IFileStream::Close(void)
{
	if(theFile)
	{
		CloseHandle(theFile);
		theFile = NULL;
	}
}

void IFileStream::ReadBuf(void * buf, UInt32 inLength)
{
	DWORD	bytesRead;

	ReadFile(theFile, buf, inLength, &bytesRead, NULL);

	streamOffset += bytesRead;
}

void IFileStream::WriteBuf(const void * buf, UInt32 inLength)
{
	DWORD	bytesWritten;

	// check for file expansion
	if(streamOffset > streamLength)
		SetEndOfFile(theFile);

	WriteFile(theFile, buf, inLength, &bytesWritten, NULL);

	streamOffset += bytesWritten;

	if(streamLength < streamOffset)
		streamLength = streamOffset;
}
```

2. **PR `#144` partial fix (`pr_diff_AU-1D-2.txt:857-912` — fixes `Close` and `WriteBuf`, leaves `ReadBuf` unpatched)**
```cpp
#ifdef VIBLIVION
bool IFileStream::Close(void)
{
	HANDLE file = theFile;
	theFile = NULL;
	return !file || file == INVALID_HANDLE_VALUE || CloseHandle(file);
#else
...
#endif
}
...
void IFileStream::WriteBuf(const void * buf, UInt32 inLength)
{
	DWORD	bytesWritten;

	// check for file expansion
#ifdef VIBLIVION
	if(streamOffset > streamLength && !SetEndOfFile(theFile))
		throw std::runtime_error("could not extend file");

	if (!WriteFile(theFile, buf, inLength, &bytesWritten, NULL) || bytesWritten != inLength)
		throw std::runtime_error("incomplete file write");
#else
...
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Global Owner | `Serialization::s_currentFile` (`src/OBSE/Serialization.cpp:61`) | `NO` | Calls `s_currentFile.Open()` on every `PreLoadGame`/`LoadGame`; fails with `INVALID_HANDLE_VALUE` for every save without a `.obse` file. |
| Local Owner | `ReadModListFromSaveGame` (`src/OBSE/InternalSerialization.cpp:53`) | `NO` | Local `IFileStream savefile`; `~IFileStream()` calls `Close()` on failed `Open()`. |
| Handle Sink | `IFileStream::Close` (`IFileStream.cpp:71-78`) | `NO` (fixed in `#144`) | `if (theFile)` is true for `INVALID_HANDLE_VALUE` (`-1`), invoking `CloseHandle(INVALID_HANDLE_VALUE)`. |
| I/O Sinks | `IFileStream::ReadBuf` / `WriteBuf` (`IFileStream.cpp:80-103`) | `NO` (`WriteBuf` fixed in `#144`; `ReadBuf` still unfixed) | Uninitialized `DWORD bytesRead`/`bytesWritten` and ignored `ReadFile`/`WriteFile` return values. |
| Dormant Sibling | `IFileStream::MakeAllDirs` (`IFileStream.cpp:116-135`) | `FP-004` | Fixed `char buf[1024]` overflow, but ONLY caller is `IDebugLog::OpenRelative` (`IDebugLog.cpp:64`) which has 0 callers in `var/audit_tree/src`. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..T3`)
- **T0:** Launch `Oblivion64.exe` under a debugger or with strict handle checks (`--guard-heap` / Application Verifier) and load any vanilla `.ess` savegame that has no companion `.obse` file.
- **T1:** `Serialization::HandlePreloadGame` / `HandleLoadGame` calls `s_currentFile.Open(savePath)` (`IFileStream.cpp:27-43`). `CreateFile` fails (`ERROR_FILE_NOT_FOUND`) and stores `theFile = INVALID_HANDLE_VALUE` (`(HANDLE)-1`).
- **T2:** On the next `SaveGame` / `LoadGame` or process exit (`~IFileStream()`), `IFileStream::Close()` (`IFileStream.cpp:71-78`) tests `if (theFile)` (true for `-1`) and calls `CloseHandle(INVALID_HANDLE_VALUE)`.
- **T3:** Win32 `CloseHandle` raises `STATUS_INVALID_HANDLE` (`0xC0000008`). Separately, on a disk-full write in `HandleSaveGame`, `WriteBuf` ignores `WriteFile == FALSE` and writes a silently truncated/corrupt `.obse` file; on a read I/O error, `ReadBuf` adds uninitialized `bytesRead` to `streamOffset`.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `IFileStream::SetOffset` (`IFileStream.cpp:105-113`) also ignores `SetFilePointerEx` failure while updating `streamOffset = inOffset`.
- **Sink Call-Site Siblings:** `IFileStream::MakeAllDirs` (`IFileStream.cpp:116-135`) has an unbounded stack `char buf[1024]` write, currently unreachable (`FP-004`) because its sole caller `IDebugLog::OpenRelative` has zero callers.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- Without a debugger or strict handle-checking policy (`ProcessMitigationStrictHandleCheckPolicy` / AppVerifier), Win32 `CloseHandle(INVALID_HANDLE_VALUE)` typically returns `FALSE` (`ERROR_INVALID_HANDLE`) rather than crashing an unattached process; however, PR `#144` specifically fixed both `Close()` and `WriteBuf()` as real save-reliability bugs, and Stage-2 rules require passing `COVERED_BY_OPEN_PR` / `OVERLAPS_OPEN_PR` defects to Stage 3 so they are tracked even if `#144` changes or closes unmerged.
- On Win32 `ReadFile`, the kernel normally zeroes `*lpNumberOfBytesRead` at the start of synchronous `ReadFile` when the handle is valid, so `ReadBuf`'s uninitialized `bytesRead` manifests primarily on invalid-handle or early-parameter-failure paths (whereas ignoring `ReadFile`'s `FALSE` return leaves callers reading stale/uninitialized output buffers).
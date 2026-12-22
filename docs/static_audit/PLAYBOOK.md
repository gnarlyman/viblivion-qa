# Viblivion Static-to-Runtime Vulnerability & Save-Integrity Playbook (`v1.6`)

Reference defect taxonomy and false-positive filter set for auditing `Oblivion64.exe` (`viblivion` Windows x64 port of *TES IV: Oblivion* v1.2.0416 + integrated native x64 OBSE + Gamebryo/Havok/Vulkan runtime).

## Fixed Invariant Axes Enum
`RAW_PTR_LIFETIME` | `SAVELOAD_SYMMETRY` | `MOD_LIMITS` | `BUFFER_ARITHMETIC` | `CONCURRENCY_LOCKFREE` | `TEARDOWN_ORDER` | `ITERATOR_INVALIDATION` | `X64_PORT_ABI` | `OBSE_RUNTIME` | `RENDER_RESOURCE`

> **Guard-Heap Modes:** `--guard-heap 1` enables page heap (immediate `0xC0000005` AV on first read/write of freed memory — primary oracle for UAF/OOB). `--guard-heap 2` enables canaries + poisoned quarantine + `GuardHeap.log` allocation stacks (does **not** fault on reads of freed memory).

---

## Positive Bug Classes (`PB-001` .. `PB-012`)

### `PB-001` — Un-cleared Raw Form / Ref / Actor / Package / Cell Pointer Surviving Eviction or Reset
- **Invariant Axes:** `RAW_PTR_LIFETIME`, `SAVELOAD_SYMMETRY`
- **Severity / Blast Radius:** `CRITICAL` — Immediate `0xC0000005` UAF crash on frame tick, UI interaction, or save serialization, or garbage `iFormID` bytes written into `.ess` saves.
- **What to Look For:** Classes, UI menus, AI/process objects, world entities, or `BSExtraData` nodes storing raw `TESForm*`, `TESObjectREFR*`, `Actor*`, `TESPackage*`, or `TESObjectCELL*` pointers without refcounting (`NiPointer`/`BSPointer`) or numeric `FormID` re-lookup. Enumerate **all** lifecycle exits of the pointee: (1) explicit form/ref deletion & deferred garbage collection, (2) cell eviction (`pcb` / `UnLoadAllTempData` / exterior grid detach), (3) actor disable, death, respawn, or AI/process rebuild, and (4) `Revert`/`LoadGame` world clear. Flag any holder left non-null across any sink that later runs an update tick or `.ess` sizing/save pass (exemplar: `#131`, dialogue menu retained raw speaker pointer after speaker was disabled mid-dialogue).
- **Why It Breaks in Viblivion:** x64 `FormHeap` / OS page reclamation and `--guard-heap 1` immediately unmap freed allocations (under --guard-heap 1; --guard-heap 2 quarantines with canaries & GuardHeap.log stacks without faulting freed reads), turning 32-bit stale-heap reads into deterministic access violations or corrupting `.ess` FormID records.
- **Stage-0 Anchor Tag:** `RAW_FORM_PTR_FIELD`, `EXTRA_RAW_PTR_SINK`, `DELETE_OR_CELL_EVICT_SINK`
- **Typical Stage-4 Runtime Proof:** `--guard-heap 1 (or --guard-heap 2 for canaries/GuardHeap.log stacks)` + standalone `@repro` script triggering pointee disable, deletion, `pcb`, or actor reset followed by tick and `save`; verify crash RVA or stale FormID via `savescan` / `ess_diff.py`.

### `PB-002` — Teardown-Registry & Unlink-Before-Scrub Ordering Mismatch
- **Invariant Axes:** `TEARDOWN_ORDER`, `RAW_PTR_LIFETIME`
- **Severity / Blast Radius:** `CRITICAL` — Global pointer-scrub helper silently misses an already-unlinked owner or external `BSExtraData` holder, arming a delayed UAF on subsequent tick or `.ess` save pass.
- **What to Look For:** Multi-step teardown, state-reset, or process/object replacement flows where **Step 1** unlinks an owner, actor process, or reference from a global manager, process list, or cell list (or overwrites its active state pointer), and **Step 2** destroys an owned child/sub-object whose destructor or cleanup routine scans that same registry to scrub back-pointers—skipping the already-unlinked owner or external `BSExtraData` nodes attached outside the registry.
- **Why It Breaks in Viblivion:** x64 heap reuse and `--guard-heap 1` (page heap) fault deterministically the next time the orphaned `BSExtraData` or sibling pointer is traversed during AI updates, cell transitions, or save sizing/serialization.
- **Stage-0 Anchor Tag:** `UNLINK_BEFORE_CHILD_DTOR`, `REGISTRY_SCRUB_SCAN`, `STATE_SWAP_TEARDOWN`
- **Typical Stage-4 Runtime Proof:** `--guard-heap 1 (or --guard-heap 2 for canaries/GuardHeap.log stacks)` + `@repro` driving the state replacement/reset path that unlinks the owner prior to child destruction, immediately followed by `save` (exercising save-size/data walks) or next-frame tick.

### `PB-003` — Save/Load Quartet Asymmetry & Two-Phase Pointer Swizzle Hazards
- **Invariant Axes:** `SAVELOAD_SYMMETRY`, `RAW_PTR_LIFETIME`
- **Severity / Blast Radius:** `CRITICAL` — Save stream boundary corruption, duplicated persistent world entries on reload, or wild-pointer crash dereferencing an unswizzled 32-bit `FormID` as a 64-bit pointer.
- **What to Look For:** Asymmetry across `GetSaveSize`, `SaveGame`, `LoadGame`, `InitLoadGame`, `FinishInitLoadGame`, and `Revert`: (1) `GetSaveSize` vs `SaveGame` branch/filter byte-count drift; (2) `LoadGame` storing a 32-bit numeric `FormID` in a pointer slot where an early `return` or error path skips `InitLoadGame` resolution, or a callback/UI hook dereferences the slot before `InitLoadGame` finishes; (3) `LoadGame` inserting into persistent lists without prior `Revert` cleanup (exemplar: `#127`, persistent-cell double-list insertion on load).
- **Why It Breaks in Viblivion:** On x64, an unswizzled 32-bit `FormID` (e.g., `0x01004321`) sitting in an 8-byte pointer field lies in unmapped low virtual memory and faults immediately on dereference.
- **Stage-0 Anchor Tag:** `SAVELOAD_QUARTET_ASYMMETRY`, `UNSWIZZLED_NUMERIC_ID_EXIT`, `LOAD_WITHOUT_REVERT_CLEAR`
- **Typical Stage-4 Runtime Proof:** `@repro` `save` -> `load` -> `save` round-trip (plus missing-plugin load fixture) under `--guard-heap 1`; inspect record framing and list multiplicity via `savescan` and `ess_diff.py`.

### `PB-004` — Save / Co-Save Chunk Size Truncation & Unsigned Length Underflow
- **Invariant Axes:** `BUFFER_ARITHMETIC`, `SAVELOAD_SYMMETRY`, `MOD_LIMITS`
- **Severity / Blast Radius:** `CRITICAL` — Silent `.ess`/`.obse` corruption above 64 KB, stack/heap buffer overflow on load, or `~4 GB` unsigned loop spin/OOM.
- **What to Look For:** (1) `UInt16` chunk or subrecord length headers wrapping modulo `65,536` when dynamic lists (inventory, active effects, script vars, strings, crime records) grow under heavy mods; (2) `ReadRecordData` / `LoadDataEndian` / `ReadBuf` reading unchecked save lengths into fixed stack/heap buffers or `count * sizeof(T)` allocations without overflow checks; (3) unsigned `while (len > 0) { ... len -= step; }` loops lacking `len >= step` guards.
- **Why It Breaks in Viblivion:** Heavy modded playthroughs routinely push dynamic records past 64 KB, and x64 stack cookies / `--guard-heap 1` immediately trap unchecked `ReadBuf` overruns.
- **Stage-0 Anchor Tag:** `UINT16_CHUNK_LEN`, `UNCHECKED_READBUF_SIZE`, `UNSIGNED_REMAINING_SUB`
- **Typical Stage-4 Runtime Proof:** Minimal `.esp` or `@repro` batch loop inflating record payload past `65,535` bytes (or boundary-length sandbox save fixture) under `--guard-heap 1 (or --guard-heap 2 for canaries/GuardHeap.log stacks)` + `savescan`.

### `PB-005` — 64-Bit Port ABI, Pointer Truncation & Struct/Buffer Width Assumptions
- **Invariant Axes:** `X64_PORT_ABI`, `BUFFER_ARITHMETIC`, `SAVELOAD_SYMMETRY`
- **Severity / Blast Radius:** `CRITICAL` — High-VA (`> 4 GB`) pointer truncation crashes, stack smash on `%p` or fixed scratch buffers, broken Retail `.ess` compatibility, or float32 accumulator drift.
- **What to Look For:** (1) Casting 64-bit pointers (`void*`, `TESForm*`, `NiAVObject*`, `hkpWorldObject*`, `uintptr_t`) to 32-bit integers (`UInt32`, `int`, `long`, `DWORD`) in hash keys, collision/property handles, sort comparators, or UI item data (exemplars: `049b183` pointer truncation; `4b04c95` Havok 64-bit handle key truncation); (2) serializing `sizeof(void*)` or pointer-containing structs directly to `.ess`/`.obse`; (3) fixed buffers assuming 8-char `%p` hex width or undersized static tables (`049b183` `g_aucSavedBipObjects` overflow & `%p` buffer); (4) `float` long-running time accumulators losing sub-frame precision (`#139` `fCellAppTime` float32 drift).
- **Why It Breaks in Viblivion:** x64 ASLR and `FormHeap` allocate above `0x1_0000_0000` where 32-bit casts discard upper address bits, and 16-hex-digit `%p` doubles formatted pointer length.
- **Stage-0 Anchor Tag:** `PTR_TO_32BIT_TRUNC`, `SIZEOF_PTR_IN_STREAM`, `FIXED_32BIT_SCRATCH_BUF`
- **Typical Stage-4 Runtime Proof:** `--guard-heap 1 (or --guard-heap 2 for canaries/GuardHeap.log stacks)` (high-VA allocations) + `@repro` exercising the handle/hash/format/save path; `ess_diff.py` verifying binary record parity against 32-bit Retail `.ess`.

### `PB-006` — Mod-Scale & Load-Order Ceilings (`0xFE`/`0xFF` & Fixed Index Arrays)
- **Invariant Axes:** `MOD_LIMITS`, `BUFFER_ARITHMETIC`
- **Severity / Blast Radius:** `HIGH` — Infinite `UInt8` load loop at 255 plugins, OOB read/write on `files[0xFF]` or fixed `[255]`/`[256]` arrays, or `0xFFxxxxxx` dynamic FormID exhaustion/collision.
- **What to Look For:** (1) `UInt8` loop counters bounded by `<= ucCompileIndex` or `< iFileCount` wrapping `255 -> 0`; (2) indexing `TESDataHandler` plugin arrays via `formID >> 24` without filtering `0xFF` runtime-created forms; (3) fixed `[255]`/`[256]`/`[512]` stack or `.bss` arrays indexed by plugin index, biped slot, or active effect count without bounds checks (`049b183`); (4) `0xFFxxxxxx` dynamic FormID allocator wraparound without collision checks on `CreateTempForm` / script clones.
- **Why It Breaks in Viblivion:** Modern mod lists run 200–254 active plugins with high-rate scripted spawns that saturate 8-bit indices and dynamic `0xFF` FormID space.
- **Stage-0 Anchor Tag:** `UINT8_MOD_LOOP_WRAP`, `MOD_INDEX_FF_UNCHECKED`, `FIXED_ARRAY_255_256`
- **Typical Stage-4 Runtime Proof:** Sandbox load-order fixture with `254–255` minimal dummy `.esp` plugins or `@repro` high-volume dynamic form creation loop under `--guard-heap 1 (or --guard-heap 2 for canaries/GuardHeap.log stacks)`.

### `PB-007` — Lock-Free Container, Hazard-Pointer & Intrusive Refcount Races
- **Invariant Axes:** `CONCURRENCY_LOCKFREE`, `RAW_PTR_LIFETIME`
- **Severity / Blast Radius:** `CRITICAL` — Nondeterministic multi-threaded UAF, `NiPointer<T>` double-delete, or severed free-list node/key leaks under concurrent IO/clone/main-thread churn.
- **What to Look For:** (1) Unlocked cross-thread reads/copies/writes of shared `NiPointer<T>` slots (`m_pObject` load + `IncRefCount` racing concurrent `DecRefCount -> delete`; exemplar: `G-165`); (2) `LockFreeMap` / `LockFreeQueue` methods (`ThreadSafeStructures.h` and custom `ModelMap`/`TaskMap`/`RefMap` specializations) zeroing `node->Data` before unlink CAS succeeds or aliasing `pDeleteHead` inside `node->Data` while concurrent readers inspect marked nodes (exemplar: `G-164`); (3) non-atomic `volatile` accesses or 32-bit `Interlocked*` ops on 64-bit shared pointers.
- **Why It Breaks in Viblivion:** Multi-core modern CPUs + unlocked high-FPS main-thread cadence widen preemption windows between background IO/clone workers and main-thread cache eviction.
- **Stage-0 Anchor Tag:** `LOCKFREE_DATA_BEFORE_CAS`, `DELETE_HEAD_DATA_ALIAS`, `SHARED_NIPTR_UNLOCKED`
- **Typical Stage-4 Runtime Proof:** `--guard-heap 1 (or --guard-heap 2 for canaries/GuardHeap.log stacks)` + 2-core CPU affinity (`0x3`) stress run executing rapid exterior `coc` / `pcb` streaming `@repro` loops.

### `PB-008` — Cross-Thread Live-State & Load / Render / Clone Lock Gaps
- **Invariant Axes:** `CONCURRENCY_LOCKFREE`, `RENDER_RESOURCE`, `RAW_PTR_LIFETIME`
- **Severity / Blast Radius:** `CRITICAL` — Mid-load or cell-transition access violation when render, background-clone, Havok, or audio threads read scenegraph/light/cell lists being mutated or freed on the main thread.
- **What to Look For:** Main-thread `LoadGame`, cell detach, or form destruction mutating `NiNode` child arrays, `NiDynamicEffect` light lists, `TESObjectCELL` reference lists, or model/texture caches without acquiring the governing `NiCriticalSection` / `BSCriticalSection` held by `BackgroundCloneThread`, worker threads, or render submission (exemplars: `#126`, `#150` render and save/load lock races). Check unlocked "empty/size" fast-paths and asymmetric error-return unlocks.
- **Why It Breaks in Viblivion:** Unlocked FPS (`> 60 Hz`) and fast NVMe asset streaming drastically increase concurrent worker/render vs main-thread teardown collisions.
- **Stage-0 Anchor Tag:** `UNLOCKED_SCENEGRAPH_MUTATE`, `LOAD_RENDER_LOCK_GAP`, `BG_CLONE_SHARED_LIST`
- **Typical Stage-4 Runtime Proof:** Uncapped-FPS `@repro` loop rapidly alternating heavy exterior `coc` hops, `pcb`, and `load` under `--guard-heap 1 (or --guard-heap 2 for canaries/GuardHeap.log stacks)`.

### `PB-009` — Container Iterator Invalidation Across Re-Entrant Callbacks
- **Invariant Axes:** `ITERATOR_INVALIDATION`, `RAW_PTR_LIFETIME`, `OBSE_RUNTIME`
- **Severity / Blast Radius:** `HIGH` — Immediate UAF reading `iter->pNext` from a freed list node or stale `std::vector` pointer after synchronous script/gameplay mutation.
- **What to Look For:** Loops walking `BSSimpleList<T>`, `NiTPointerList<T>`, `NiTPointerMap<K,V>`, `NiTArray<T>`, or `std::vector<T>` whose body invokes virtual methods, magic/combat ticks, `Activate`, `Kill`, `RemoveItem`, `EquipItem`, `MoveTo`, dialogue scripts, or OBSE event callbacks capable of unlinking/freeing the current node (or pre-fetched `pNext` node) or reallocating the backing buffer mid-walk.
- **Why It Breaks in Viblivion:** x64 `--guard-heap 1` (page heap) unmaps freed list nodes and reallocated vector slabs immediately, faulting on `iter = iter->GetNext()` instead of reading stale 32-bit heap memory.
- **Stage-0 Anchor Tag:** `LIST_WALK_REENTRANT_DISPATCH`, `VECTOR_ITER_CALLBACK_MUTATE`
- **Typical Stage-4 Runtime Proof:** `--guard-heap 1 (or --guard-heap 2 for canaries/GuardHeap.log stacks)` + minimal `.esp`/`.obse` script callback removing or disabling the currently walked and adjacent container elements via `@repro`.

### `PB-010` — Static / Singleton Pool Teardown Order & Leaked-Owner Quit UAF
- **Invariant Axes:** `TEARDOWN_ORDER`, `RENDER_RESOURCE`, `RAW_PTR_LIFETIME`
- **Severity / Blast Radius:** `MEDIUM-HIGH` — Deterministic `0xC0000005` crash on normal game exit (`qqq`) during CRT `atexit` static destruction.
- **What to Look For:** File-scope/static `NiPointer<T>` variables, static arrays, or singletons destroyed by CRT `atexit` **after** `WinMain` tears down custom backing pools (`NiD3DPass::ShutdownPools`, `NiD3DShader::ShutdownPools`, `FormHeap`, `NiMemManager`)—especially when shutdown checks `refCount > 1` ("leaking") and skips destroying an owner without clearing its static smart-pointer tables (exemplars: `G-154`, `G-163`).
- **Why It Breaks in Viblivion:** Pool shutdown unmaps slab memory before `ucrt` executes dynamic `atexit` destructors, faulting inside `NiPointer<T>::~NiPointer`.
- **Stage-0 Anchor Tag:** `STATIC_NIPTR_ARRAY`, `POOL_SHUTDOWN_BEFORE_ATEXIT`, `LEAK_GUARD_SKIPS_CLEAR`
- **Typical Stage-4 Runtime Proof:** Standalone `Oblivion64.exe` `@repro` traversing the subsystem to populate static smart-pointer slots followed by clean `qqq` exit; verify exit code `0` vs `0xC0000005` WER dump.

### `PB-011` — OBSE Ephemeral Reference, Command ABI & Co-Save Remapping Hazards
- **Invariant Axes:** `OBSE_RUNTIME`, `RAW_PTR_LIFETIME`, `SAVELOAD_SYMMETRY`, `X64_PORT_ABI`
- **Severity / Blast Radius:** `HIGH` — Crash or silent array/string/form corruption in OBSE mods via dangling `InventoryReference*`, unchecked command downcasts, x64 pointer truncation, or unmapped `.obse` mod indices.
- **What to Look For:** (1) Ephemeral `InventoryReference` `TESObjectREFR*` pointers cached across frame ticks, container edits (`RemoveItem`/`AddItem`), or nested user-function calls; (2) OBSE command handlers `static_cast`-ing `TESForm*` arguments to derived classes (`Actor*`, `TESObjectCONT*`) without `OBLIVION_CAST`/`DYNAMIC_CAST` + null checks, or stuffing 64-bit pointers into 32-bit script slots; (3) `.obse` co-save loaders failing to handle `ResolveModIndex` failure when plugins are removed/reordered.
- **Why It Breaks in Viblivion:** Native x64 OBSE passes live 64-bit pointers across command/event boundaries while legacy handlers assume 32-bit widths and forgiving heap reuse.
- **Stage-0 Anchor Tag:** `OBSE_EPHEMERAL_INVREF`, `OBSE_RAW_STATIC_CAST`, `OBSE_COSAVE_RESOLVE_MODIDX`
- **Typical Stage-4 Runtime Proof:** Minimal `.esp` + OBSE test script run via `@repro` under `--guard-heap 1 (or --guard-heap 2 for canaries/GuardHeap.log stacks)` (mutating container while holding an inventory ref, passing wrong form type, or loading `.ess`+`.obse` after dropping a dummy plugin).

### `PB-012` — Unchecked Null / Uninitialized Deref on Rare World-State Transitions
- **Invariant Axes:** `RAW_PTR_LIFETIME`, `SAVELOAD_SYMMETRY`
- **Severity / Blast Radius:** `MEDIUM-HIGH` — Deterministic null/uninitialized pointer crash (`0xC0000005`) during rare gameplay transitions (disabled/dead/deleted actor mid-UI/magic/crime flow, missing-plugin `LoadGame`, or `showracemenu` rebuilds).
- **What to Look For:** Unchecked dereference of `TESForm::GetFormByNumericID(id)`, `pActor->GetProcess()`, `pRef->GetParentCell()`, or uninitialized member pointers reachable when an actor is disabled/killed/evicted mid-interaction (`#131`), an optional plugin record is absent during `LoadGame`/`InitLoadGame`, or player skeleton/process state rebuilds during `showracemenu` or arrest. *(Apply `FP-004` if 100% of reachable callers enforce non-null.)*
- **Why It Breaks in Viblivion:** High-FPS frame pacing and modded world states hit transitional frames where process, cell, or looked-up form pointers are legitimately `nullptr`.
- **Stage-0 Anchor Tag:** `UNCHECKED_GETFORM_DEREF`, `UNCHECKED_GETPROCESS_CELL`, `PARTIAL_CTOR_UNINIT_PTR`
- **Typical Stage-4 Runtime Proof:** Standalone `@repro` console sequence driving the state collision (`disable` / `kill` / `pcb` / `showracemenu` mid-flow or dropped-`.esp` load) and confirming crash vs clean handling.

---

## Negative False-Positive Filters (`FP-001` .. `FP-016`)

- **`FP-001` — Valid Two-Phase FormID-in-Pointer Swizzle (`DROP` | Axes: `SAVELOAD_SYMMETRY`, `RAW_PTR_LIFETIME`, `X64_PORT_ABI`):**
  Storing a 32-bit numeric `FormID` in a pointer slot during `LoadGame` (`pForm = (TESForm*)(uintptr_t)id`) is standard vanilla serialization—**not** a bug—when every `LoadGame` exit leaves the slot `nullptr` or queued for `InitLoadGame`, `InitLoadGame` unconditionally resolves/nulls it via `GetFormByNumericID` / `ConvertNumericID`, and nothing dereferences it prior to `InitLoadGame`.
- **`FP-002` — Proven Single-Thread-Only `LockFreeMap` / Container Instances (`DROP` | Axes: `CONCURRENCY_LOCKFREE`):**
  Instantiations of `LockFreeMap` / `LockFreeQueue` accessed exclusively on a single thread (e.g., main-thread-only `LODMap`) cannot hit multi-threaded CAS/deletion races. Require concrete multi-thread reachability before citing `PB-007`.
- **`FP-003` — Dead Preprocessor Branches on Windows x64 (`DROP` | Axes: `*`):**
  Never report code inside `#ifdef XENON`, `#ifdef _XBOX`, `#ifdef OBLIVION_1_0`, `#ifdef TES_CS`, `#if 0`, or inactive `#ifndef VIBLIVION` legacy 32-bit blocks compiled out of `Oblivion64.exe`.
- **`FP-004` — Caller-Enforced Invariants / Dormant Helper Flaws (`SHUNT_DORMANT_HAZARDS` | Axes: `*`):**
  If an internal helper lacks a null, bounds, or lock check, **but 100% of reachable transitive callers** in `Oblivion64.exe` guarantee the invariant, never mint `S-n`; shunt to `dormant_hazards.jsonl` (`DORMANT_BY_CALLERS`).
- **`FP-005` — Benign Process-Exit-Only Memory Leaks (`DROP` | Axes: `RAW_PTR_LIFETIME`, `TEARDOWN_ORDER`, `RENDER_RESOURCE`):**
  One-time singleton/static allocations left unfreed at `WinMain` exit are non-issues unless they compound mid-session (per frame/cell/load) or trigger a CRT `atexit` UAF crash against an already-unmapped pool (`PB-010`).
- **`FP-006` — Intentional Vanilla 32-Bit `FormID` / `UInt32` Values (`DROP` | Axes: `X64_PORT_ABI`, `MOD_LIMITS`, `SAVELOAD_SYMMETRY`):**
  `FormID`, TES4 fourCC tags, and OBSE array/string IDs are legitimately 32-bit `UInt32` values on x64. Only raw 64-bit pointer (`T*`/`uintptr_t`) truncation or unbounded `size_t` byte/element count truncation is a bug.
- **`FP-007` — `ActiveEffect::Dispel(true)` Does Not Unlink List Nodes (`DROP` | Axes: `ITERATOR_INVALIDATION`, `RAW_PTR_LIFETIME`):**
  `ActiveEffect::Dispel(true)` only sets `bFinished`/`bDone` and calls `Finish()` without unlinking nodes from `ActiveEffectList`. Do not flag `ActiveEffectList` walks for iterator invalidation solely because the body calls `Dispel(true)`.
- **`FP-008` — `TESSaveLoadGame::CreateBuffer(isize)` Slab Is Non-Reallocating (`DROP` | Axes: `SAVELOAD_SYMMETRY`, `BUFFER_ARITHMETIC`):**
  `TESSaveLoadGame::CreateBuffer(isize)` allocates a fixed non-reallocating per-form slab; caching a `UInt16* pcount` pointer across `SaveGameData`/`SaveNumericID` calls inside the same record cannot dangle from buffer reallocation.
- **`FP-009` — `ActiveEffectList` Ownership Restricted to `MiddleHighProcess`+ & `PlayerCharacter` (`DROP` | Axes: `RAW_PTR_LIFETIME`, `TEARDOWN_ORDER`):**
  `ActiveEffectList` exists and serializes strictly on `MiddleHighProcess`+ and `PlayerCharacter` (`BaseProcess::GetActiveEffectList()` returns `0` on `LowProcess`/`MiddleLowProcess`). Process-list scans restricted to `if (i < 2)` (e.g. `ReferDestructorNullOut`, `CleanUpOtherMobileObjects`, `NonActorMagicCaster`) are exact for `ActiveEffect` holders.
- **`FP-010` — `TESForm::GetTemporary()` Tests `FORM_Temporary` (`0x4000`), Not `0xFFxxxxxx` Refs (`DROP` | Axes: `RAW_PTR_LIFETIME`, `SAVELOAD_SYMMETRY`):**
  `TESForm::GetTemporary()` checks flag `FORM_Temporary` (`0x4000`, scratch/preview forms), NOT `0xFFxxxxxx` cell-temp/summoned/`PlaceAtMe` actors purged by `pcb` / `UnLoadAllTempData`. Do not assume `if (!ref->GetTemporary())` guards against cell eviction or `pcb` UAFs (nor treat `GetTemporary() == false` as proof a `0xFFxxxxxx` actor cannot be freed).
- **`FP-011` — MSVC x64 Non-Virtual Null-`this`-Guarded (`if (this)`) or Unused-`this` Method Calls (`DROP` | Axes: `RAW_PTR_LIFETIME`, `X64_PORT_ABI`):**
  On Windows MSVC x64 (`cl.exe`), non-virtual single-inheritance member calls `p->Method(...)` (no vtable or `vbtable` adjustment) pass `rcx == 0` unchanged without faulting when every path inside `Method` either never reads `this` (e.g., `TESActorBaseData::GetFactionReaction`, `Actor::IsPc()`) or explicitly guards `if (this)` / `this ? ... : 0` (e.g., `bhkUnaryAction::operator*()` at `bhkUnaryAction.h:40` proven non-crashing in `S-11` / `vib_run_13796`, `bhkWorld::MarkForWrite`/`UnMarkForWrite` at `bhkWorld.h:487,490`, and `NiTSimpleList::ItemsInList()` at `NiTSimpleList.inl:74-83`). Refute Windows x64 `0xC0000005` crash claims on such calls; note them strictly as latent standard C++ UB / Clang-GCC portability hygiene rather than crash `S-*` issues.
- **`FP-012` — Bypassed 32-Bit `MemoryHeap` Block Slab & `MemoryPool` Code Under `VIBLIVION` (`X64_PORT_ABI`, `TEARDOWN_ORDER`, `CONCURRENCY_LOCKFREE`):**
  On `VIBLIVION` builds, `MemoryHeap::InitHeap` (`MemoryHeap.cpp:430-439`) sets `uiHeapSize = 0` and `bNoPools = 1` and returns early, permanently bypassing `MemoryHeap`'s 28-bit `Block` slab allocator, all `MemoryPool` instances (`g_apPoolsByAddress[addr >> 24]`, 4-byte pool alignment, `DeletePools`), and `DeleteHeap` slab unmapping at `atexit`.
- **`FP-013` — Permanently-Null `NiTArray::SetAt` Function-Local Static `NiPointer` Sentinel (`TEARDOWN_ORDER`, `RAW_PTR_LIFETIME`):**
  Function-local `static NiPointer<T> null;` empty-slot sentinels inside `NiTArray<NiPointer<T>>::SetAt` specializations (e.g., `NiD3DPass.cpp:96`, `NiD3DShaderConstantMap.cpp:84`) are default-initialized to `nullptr` and never mutated; their `atexit` destructors check `if (m_pObject)` (false) and never touch destroyed `NiTPool` singletons.
- **`FP-014` — `Actor::ShouldTalkTo` Dominating Guard Guarantees Non-Null `GetCurrentAIProcess()` (`DROP` | Axes: `RAW_PTR_LIFETIME`):**
  Because `Actor::ShouldTalkTo` (`Actor.cpp:13037-13038`) immediately returns `false` when `GetCurrentAIProcess() == nullptr`, do not report null `GetCurrentAIProcess()` / `pCurrentProcess` dereferences on straight-line paths unconditionally dominated by `actor->ShouldTalkTo(...) == true` (unless bypassed by a disjunction or separated by re-entrant AI teardown).
- **`FP-015` — Bilateral `PTYPE_DIALOGUE` `DialoguePackage*` Aliasing Coordinated via `Character::EndDialogue` (`DROP` | Axes: `TEARDOWN_ORDER`, `RAW_PTR_LIFETIME`):**
  Sharing a created `PTYPE_DIALOGUE` (`0x12`) `DialoguePackage*` across `pconact` and `ptaract` via `PutCreatedPackage(..., false, true)` is coordinated bilateral ownership: `HighProcess::ProcessDialogue` (`HighProcess.cpp:2848-2854`) and `PutCreatedPackage`, `Disable`, `MovetoMiddleHigh`/`MovetoLow`, and `~Actor` invoke `EndInterruptPackage()` -> `Character::EndDialogue()` (`Character.cpp:1624-1703`), clearing both actors' `pCurrentPackage` slots before deleting `pdpack` once prior to `LowProcess::~LowProcess`.
- **`FP-016` — Uncalled Vanilla Virtual Overrides & Dead Methods With Zero Call Sites (`DROP` | Axes: `ITERATOR_INVALIDATION`, `RAW_PTR_LIFETIME`):**
  Require at least one verified live call site (or reachable virtual dispatch site on the base interface) in `Oblivion64.exe` before promoting defects in virtual overrides or helper methods; legacy vanilla methods retained solely via uncalled vtable entries (e.g., `LowProcess::UpdateFollowers` / `HighProcess::UpdateFollowers`) cannot execute at runtime.

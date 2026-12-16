# G-53: Shutdown — Double Free of a Summoned Scamp in `TESObjectCELL::ClearRefList` (`0xC0000374`, `s_crime_bounty_jail_stolen_confiscation`)

| Field | Value |
|---|---|
| **ID** | `G-53` |
| **Domain** | Game Issue / AI / Ownership (use-after-free class) |
| **Category / Title** | Shutdown — Double Free of a Summoned Scamp in `TESObjectCELL::ClearRefList` (`0xC0000374`, `s_crime_bounty_jail_stolen_confiscation`) |
| **Status** | ~~**FIXED ON `main`** by [new-coke/viblivion#112](https://github.com/new-coke/viblivion/pull/112), merged 2026-12-15 as `30628bd` (squash diff identical to the validated head `1515849`; see [validation.md](validation.md)). Earlier status: dump analysed; intermittent (1 crash in 6 normal-heap runs).~~ |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

`V#3169` (build 53) captured all 7 shots and the end save (`Harness.log`: `Game Saved`, `quit`; `shim.log`: `alt_f4: real SDL_QUIT delivered at f=9507`), then exited with `0xC0000374`. Dump `E:\ViblivionQA\dumps\Oblivion64.exe.26328.dmp`. The rerun `V#3171` exited cleanly. It is the only build-53 failure with `clean_quit` true. Possibly the shutdown family of G-18; unproven until the dump is read. **Dump analysis (worker w32, cdb with build 53's `Oblivion64.pdb`, source `ffb9129`):** main thread `WinMain` (`Main.cpp:4813`, `delete tes`) → `TES::~TES` (`TES.cpp:4441`) → `TESDataHandler::ClearData` (`:1912`) → `~TESWorldSpace` (`:574`) → `~TESObjectCELL` (`:2921`) → `ClearRefList` (`TESObjectCELL.cpp:4831`, `delete pref`) → `RtlFreeHeap`; `!analyze` bucket `HEAP_CORRUPTION_ACTIONABLE_BlockNotBusy_DOUBLE_FREE`. The ref is `FF000928` (creature ref, base `000C8924` `SummonScamp`, flags `0x528` incl. deleted + persistent) in persistent cell `0x2C11B` of `ICImperialPrisonDistrict`; its vtable was already the base `TESForm` one and `!heap -x` shows the `0x1b0` block (`sizeof(Creature)` `0x1a0`) as `LFH;free`. Stale pointers to it remain in the player's `HighProcess` head tracking (`+0x450`, `+0x480`), `g_processManager.ActorsCloseToPlayer` and the cell's ref list. The scamp comes from the hostile Conjurer fighting in the Prison District at the end of the scenario (in both Retail goldens and both viblivion runs). The summon cleanup paths read (`SummonCreatureEffect::Finish`, `FadeAndDelete`) only mark or fade the creature, so the first free is not identified. Probably a latent vanilla bug that the NT heap exposes (Retail's pooled `MemoryHeap` would not detect a double free; same pattern as G-47) — unproven. Nothing on `origin/main` (`3af1a55`) or in the last 80 PRs. Older `clean_quit=True` failures with 7/7 shots (`V#567`, `V#573`, `V#836`, builds 13/16) recorded no dump. **Standalone repro (inferred, intermittent):** in the Imperial City Prison District, let a Conjurer summon a Scamp in combat, then quit to desktop with the scamp alive: the process ends with `0xC0000374`. **Next:** four build-53 runs with `--guard-heap 1` to catch the first free. **Guard-heap mode 1 (`V#3179`–`V#3182`):** every run crashed earlier, in combat, on a different bug (G-55: out-of-bounds read on the same Scamp, not a free), so mode 1 cannot reach the shutdown double free. Mode 1 keeps only the allocating stack. Next: `--guard-heap 2` (32-byte tail via `malloc`, so G-55's read stays readable; on a double free it logs `double free … first freed from (rva)` to `GuardHeap.log`, `MemoryHeap.cpp:798-818`, 6 frames). **Guard-heap mode 2 (`V#3188`–`V#3191`):** all four exited cleanly with 7/7 shots and wrote no `GuardHeap.log` (mode 2 writes only on detected damage, `MemoryHeap.cpp:751-762`, `:798-818`), so the double free did not occur in those runs. **Eight more guard-heap-2 runs (`V#3192`–`V#3199`):** 7 exited cleanly with no `GuardHeap.log`; `V#3195` failed mid-run with a different defect (G-56). The shutdown double free did not recur in 12 guard-heap-2 runs.


## 2026-12-16: still present on upstream #113 (predates #112)

- **The crash:** V#10669 (build 210 = #113 `45bbd7e` with `RenderThread=0`) crashed at quit with this issue's stack. The persistent deleted SummonScamp ref `FF000903` (base `000C8924`) was freed a second time in `ClearRefList` under `TES::~TES`.
- **Crash rates** (`s_unlocked_fps_240hz_simulation_parity`):
  - #113 build 210 (`RenderThread=0`): 4/10.
  - #113 build 165 (render thread on): 1/10.
  - #113 + #112 cherry-picked (216, `RenderThread=0`): 0/12.
  - `main` 164: 0/10.
  - Fork #16 175 also lacks #112 but did not crash in 20 runs, probably because its timing differs.
- **Fix:** #113 and #16 need a rebase onto `main`.
- Details: [bisect_README](../../reports/pr16_full_stack/bisect_README.md).

**Game Issue (original Oblivion bug, also in retail code). Crash.** Ended the 29-hour game of `batch1_neutral` (build 408, 6.4 million frames) on 2026-12-31 12:06 MST.

### What happens
In the Shivering Isles an active obelisk makes a Knight of Order and then "activates" it. The game reads the activator as a character. An obelisk is none, so the pointer is null and the game crashes.

### Evidence
- `0xC0000005`, read at `0x88`, `Oblivion64.exe+0x1bd97e` = `TESNPC::Activate` (`src/TESShared/TESNPC.cpp:1137-1140`), `mov rcx,[r12+88h]` with `r12 = 0` (`pActionActor`).
- Dump: `F:\ViblivionQA\dumps\kept\batch1_neutral_202\Oblivion64.exe.19352.dmp`
- Stack: `ScriptRunner::EvaluateLine` -> `Script::ActivateFunction` -> `TESObjectREFR::Activate` -> `TESNPC::Activate`.
- Script `SEObeliskSpawnBoxSCRIPT` (`0008D303`), line `mySpawn.activate myObelisk 1`. Obelisk `SEObelisk18` (`0007CFA3`), knight `FF00C66A` (base `SEKnightOfOrder4Obelisk` `00094B25`, which has no script of its own).

### Cause
```cpp
Actor* pActionActor = dynamic_cast<Actor*>(apActionRef);   // null for an obelisk
...
if (pprocess->GetFadeState()) return false;
TESPackage* pactionpackage = pActionActor->GetCurrentAIProcess()->GetPackageThatIsRunning();   // crash
```
Retail 1.2.0416 at `0x524660` does the same: after the fade check comes `mov ecx,[edi+58h]` with no test of `edi`. The checks before it (no AI process, fade state) can return earlier. My reading, not proven: usually the new knight is still fading in, which hides the bug.

`origin/main` still has the line (checked 2026-12-31).

### Repro (from the code, NOT run yet)
Any save, outdoors, console:
1. `player.placeatme 00094B25 1`
2. Wait until the knight has faded in, open the console, click the knight.
3. `activate 0007CFA3 1`

Expected with the bug: crash.

### Suggested fix
In `TESNPC::Activate` return false when `pActionActor` is null, before its AI process is read. Later lines (1176 ff.) use it too.

## Fix & Verification (`2026-12-31`, `Build #413` / `qa-live-rc12`)

- **Fork PR (Ready, `standalone`, `qa-soaking`):** [`gnarlyman/viblivion#120`](https://github.com/gnarlyman/viblivion/pull/120) (`3a65abd`, `MERGEABLE`, read-back verified)
- **QA Assets PR:** [`gnarlyman/viblivion-qa#396`](https://github.com/gnarlyman/viblivion-qa/pull/396) (`cdf9dad5ae4f4cb8f0f9d77616d8a54ddf52cd45`): `s_g220_tesnpc_activate_non_actor.txt`, `docs/repro/repro_g220_tesnpc_activate.txt`, `docs/assets/g220_tesnpc_activate_comparison.png`.
- **Change:** `src/TESShared/TESNPC.cpp` (`TESNPC::Activate`, `#ifdef VIBLIVION`): return `false` when `!pActionActor` or `!pActionActor->GetCurrentAIProcess()` before dereferencing `GetPackageThatIsRunning()`, matching `TESCreature::Activate`.
- **3-Way + Smoke Verification (`vibqa.sqlite`):**
  - Retail `1.2.0416` (`R#15532`): crashed `0xC0000005` (`1/2` shots, `37.01s`).
  - Before `Build #411` (`V#15533`): crashed `0xC0000005` (`1/2` shots, `29.54s`).
  - After `Build #413` (`qa-live-rc12`, `cb2120d6`, `V#15534`): **`PASS` (`exit 0`, `2/2` shots, `1` save, `clean_quit=true`, `19.69s`)**.
  - Smoke `s_look_around` (`Build #413`, `V#15535`): **`PASS` (`11/11` shots, `2/2` saves, `clean_quit=true`, `16.83s`)**.
  - Standalone `@repro` (`Repro.log`): Before `#411` crashed `0xC0000005`; After `g220-verify` `PASS (1 passed, 0 failed, 0 errors)`.
- **Certification:** `E:\ViblivionQA\ops\certified_build.json` updated to `on_game_stop_build_id: 413` / `latest_certified_build_id: 413` (`build_id: 408` preserved while the 3 older `#408` games stay up). Ticket `#18` completed.

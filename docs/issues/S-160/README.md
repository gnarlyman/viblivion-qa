# S-160: HighProcess::ProcessGreet unbounded sprintf stack overflow under tfh and unguarded ptarget Actor downcast / null-process virtual call

| Field | Value |
|---|---|
| **ID** | `S-160` |
| **Domain** | Game Issue (`viblivion`) / `AI / Ownership` |
| **Rule / Axes** | `PB-004`, `PB-012` (`BUFFER_ARITHMETIC`, `RAW_PTR_LIFETIME`) |
| **Severity** | `HIGH` |
| **PR Relation** | `NONE` |
| **Status** | **OPEN_REPRO_DEFERRED** — `vib_run_24` (`@spawn` error), `vib_run_26` (`bGeneralSubtitles:Interface >> NOT FOUND`, `SayTo FF0008FE` invalid actor), `vib_run_28` (`bGeneralSubtitles:GamePlay=1`, `Say HELLO 1`, `exit=0`, `frames_run=601`, SE condition filters prevented subtitle overflow). |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
In `HighProcess::ProcessGreet` (`src/Oblivion/AI/HighProcess.cpp:4299-4462`), two unchecked assumptions fail on reachable console/script and modded dialogue paths:
1. **Stack buffer overflow (`HighProcess.cpp:4301, 4422`):** `char buffer[0x104]` (`260` bytes) is formatted via unbounded `sprintf(buffer, "'%s' :%s", apActor->GetFullName(), pResponse->GetText().String())` whenever `bGeneralSubtitles` and `Interface::GetFullHelp()` (`tfh`) are enabled. Combined actor name + subtitle lengths `>= 256` bytes overrun `buffer` and trip `/GS` (`0xC0000409`).
2. **Unchecked `TESObjectREFR* -> Actor*` downcast & null `BaseProcess*` virtual call (`HighProcess.cpp:4368-4369, 4401-4402`):** `ptarget` (`TESObjectREFR*` from `GetDialogueItemTarget()`, set by `Script::SayTo` at `TESScriptFunctions.cpp:8562` without an `IsActor()` check) is unconditionally cast to `Actor*` and dispatched through virtual `GetCurrentAIProcess()->SetLastGreeted(apActor)` with only `!ptarget->GetDisabled()`, omitting the `ptarget->IsActor() && ((Actor*)ptarget)->GetCurrentAIProcess()` check used at line `4458`.

## Chronological Witness (`T0..Tk`)
- **T0 (`TESScriptFunctions.cpp:4627`):** Enable General Subtitles and toggle `tfh` (`Interface::GetFullHelp() == true`).
- **T1 (`TESScriptFunctions.cpp:8646-8659`):** Set a voiced NPC's name to `>= 250` bytes (integrated x64 OBSE `SetName` or `.esp` record) and run `<npc>.Say HELLO 1`.
- **T2 (`HighProcess.cpp:4422`):** `sprintf` writes `> 260` bytes into `buffer[0x104]`, corrupting the stack cookie (`0xC0000409`).
- **T2_alt (`TESScriptFunctions.cpp:8554-8565` -> `HighProcess.cpp:4369, 4402`):** Run `<npc>.SayTo <non_actor_or_processless_ref> HELLO 1`; `ProcessGreet` reads `pCurrentProcess` out-of-bounds or calls virtual `SetLastGreeted` on `nullptr` (`0xC0000005`).

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
- Launch `Oblivion64.exe --guard-heap 1`, load any cell with a voiced NPC, run `SetINI "bGeneralSubtitles:Interface" 1`, `tfh`, `<npcRef>.SetName "<260-char string>"`, and `<npcRef>.Say HELLO 1` (confirming `0xC0000409`).
- Separately run `<npcRef>.SayTo <door_or_container_ref> HELLO 1` under `--guard-heap 1` (confirming `0xC0000005` in `HighProcess::ProcessGreet`).

## Proposed Fix & Ripple Surface
- Replace `sprintf` at `HighProcess.cpp:4422` with `snprintf(buffer, sizeof(buffer), "'%s' :%s", ...)`.
- Guard lines `4368` and `4401` (and `pDialogTarget` assignment at `4365` / `Script::SayTo` at `TESScriptFunctions.cpp:8556`) with `ptarget->IsActor() && ((Actor*)ptarget)->GetCurrentAIProcess()`, matching `HighProcess.cpp:4458`.

- **Audit Unit / Packet:** `AU-1C-4-3` / `PKT-w81c4hpa-03` (`origin/main` @ `81c0ecd`, Wave 8 `Helium -> Neon -> Carbon`, Playbook `v1.5`)

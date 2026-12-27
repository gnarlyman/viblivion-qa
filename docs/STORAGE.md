# Storage map and cleanup plan (`viblivion-qa`)

Catalog taken 2026-12-22 (06:00 UTC), host `i9-13900KF`. Sizes are logical bytes. Scan data lives in the session scratchpad (`catalog/level2.csv`, `worktrees.csv`); Codex's repo inventory is in `scratchpad/health_35/inventory.md`.

> **Junction safety ([H-511](issues/H-511/README.md)).** Several trees below hold NTFS junctions into the Steam game install. Never `robocopy /MOVE` (or `/MIR`, `/PURGE`) without `/XJ`. Never use PowerShell 5.1 `Remove-Item -Recurse` or `Get-ChildItem -Recurse` sizing on them, because both follow junctions. Delete with `vibqa.sandbox.safe_remove_sandbox` or Python ≥ 3.8 `shutil.rmtree`, which unlink junctions without entering them. On 2026-12-21 21:35 local, `robocopy /MOVE` moved the game's `Data\Shaders, Music, Video, LSData, Textures` out of the install. The affected runs showed a black or brown world behind the HUD. The installation was restored at 05:51:57 UTC on December 22.

## AI session disk budget

Run `vibqa play storage` for free space, the 20 largest sessions and the last seven days of retained data by UTC file modification date. These are logical bytes in decimal GB. Files deleted since a given date are absent, and a growing journal contributes its full current size to its last modification date. The command skips links, junctions and the save tree.

| Command | What it does |
|---|---|
| `vibqa play storage --limit 5` | Largest five sessions, and what packing would still save. Read only |
| `vibqa play storage --session ID` | One session. Read only |
| `vibqa play storage --json` | All sessions and dates. Read only |
| `vibqa play pack ID [ID ...]` | Packs the logs of these finished sessions. `--pictures` turns their PNG pictures into WebP too |
| `vibqa play pack --all --pictures` | Every session that ended a day ago or earlier. `--shard K/N` for several at the same time |
| `vibqa play pack ID --undo` | Gives the logs back as they were, byte for byte |
| `vibqa play pack --all --check` | Reads every packed session back and compares it with `packed.json`. Changes nothing |

### What a session leaves behind ([H-520](issues/H-520/README.md))

A new session is stored small from the start. Nothing has to be set.

| While it plays | After it has ended | Size |
|---|---|---|
| `turns.jsonl` | `turns.jsonl.xz`, and the last steps in `turns.tail.jsonl` for the page | 1 % |
| `status.jsonl` | `status.jsonl.xz`, and the last line in `status.json` | 1 % |
| `mailbox*/`, up to 30,000 files | `mailbox*.tar.xz` | 2 % |
| `frames/tNNNN.webp`, written straight from the shim's picture | the same | 9 % of a PNG |

- **`packed.json`** has the size, time and SHA-256 of what was packed. An original is deleted only after its packed copy was read back and is the same. A pass that was cut off leaves both, and the next one goes on. Two processes never work on the same session (`packing.lock`).
- **Small sessions** (under 4 MB in these files) stay as they are.
- **Crashes:** the last 100 pictures before a crash or a freeze become PNG, exact to the pixel. Old sessions that crashed keep all their PNG pictures.
- **Drivers that show the model a picture** (all but `rt-play`) get PNG while they play. These become WebP when the session ends.
- **Pixel comparisons:** set `VIBQA_PLAY_UNPACKED=1` to leave everything as it was written. The pictures of `rt-play` are WebP all the same.

**Reading a session in a script.** The journals call every picture `frames/tNNNN.png`, whatever its file is.

| Do not | Use |
|---|---|
| `open(folder / "turns.jsonl")` | `vibqa.play.journal.open_lines(folder / "turns.jsonl")` or `read_lines` |
| `(folder / "turns.jsonl").is_file()` | `journal.kept(folder / "turns.jsonl")` |
| the last line of `status.jsonl` | `vibqa.play.store.current_status(folder)` |
| `folder / "mailbox"` | `with vibqa.play.packing.mailbox(folder) as box:` |
| `folder / row["frame"]` | `vibqa.play.retention.resolve_frame(folder, row["frame"])` |

A tool or a frozen copy of the code from before 2026-12-27 does not find packed logs. Run `vibqa play pack ID --undo` first.

## Where things live

| Path | Size | What it is | Owner / written by |
|---|---:|---|---|
| `E:\ViblivionQA\` | ~1.17 TB | `artifacts_root` in `config.toml` | all runners |
| ├ `ai_sessions\` | 149 GB on 2026-12-27 | 3,361 AI play sessions, 2,671 of them packed, + `_nodes\` save tree (13.4 GB, 10,314 nodes on 2026-12-22) | `vibqa play` |
| ├ `dumps\` → junction to `F:\ViblivionQA\dumps` | 152 GB | 100 full WER dumps (`DumpType=2`, `DumpCount=100`) | Windows Error Reporting (`HKLM\...\LocalDumps\Oblivion64.exe`) |
| ├ `artifacts\` | 134 GB | per-run captures: `vib_run_*` 107 GB (12,758 runs), `cmp_*`, `_thumbs` | `run-viblivion`, `sweep`, compare |
| ├ `worktrees\` | 104.5 GB | 149 viblivion source worktrees (~1.9 GB each) | `vibqa build`, agents |
| ├ `scratch\`, `scratch_probes\`, `repro\` | 57 + 60 + 30 GB | ad hoc investigations | agents (manual) |
| ├ `builds\` | 42 GB | 316 staged builds (`Oblivion64.exe` + pdb + `VkShaders`) referenced by the `builds` table | `vibqa build` |
| ├ `sandboxes\` | 18 GB | 284 leftover sandboxes. Every `vib_run_*` belongs to a finished run (`ok` 156, `cancelled` 29, `failed` 21, `timeout` 13) | `--keep-sandbox` |
| ├ `mods\` | 1.9 GB | Mods for scenarios: `archives\`, `packages\` ([layout](specs/nexus_mods_spec.md)). Sandboxes link into it. The hand-made `alivewaters\` and `ocov2\` are no longer used. | `vibqa mods` |
| ├ `golden\` | 7.6 GB | Retail golden captures (1,096 runs) | `capture-retail` |
| ├ `archive\`, `reports\`, `notes\`, `ai_investigations\` | 8.6 + 3.7 + 1.4 + 1.3 GB | kept evidence and reports | agents |
| ├ `tmp_g28_*`, `play\` | < 0.2 GB real | **contain junctions into the game install** (naive sizing shows ~5 GB each) | old G-28 experiments, manual play |
| ├ ~30 `*_tests_20261216*` dirs | 0 | empty pytest leftovers | pytest |
| └ `db\vibqa.sqlite` | 0.56 GB | runs 13,854 · artifacts 401k · events 692k · no `running` rows | harness |
| `F:\ViblivionQA\dumps\` | 152 GB | the real dump folder (see above) | WER |
| `F:\ViblivionQA\dumps\kept\<session or vib_run_id>\` | ~1 GB each | dumps taken out of the rotation, at most five of the same crash in the same build ([H-517](issues/H-517/README.md)). `vibqa crashes` lists them | play sessions, `run-viblivion`, `sweep` |
| `D:\StaticAudit\` | 177 GB | static-audit instance: `sandboxes\` 161 GB (31 kept sandboxes, each with a full **copy** of the game BSAs, about 5 GB), `mods\` 15.8 GB, `vibqa\` | Gemini static-audit session |
| `D:\ViblivionQA\dumps` | — | junction to `F:\ViblivionQA\dumps` | |
| `C:\Users\mschon\repos\viblivion-qa\` | 110 GB | repo. `var\` 108.6 GB, of which `var\agent-chat\` 91.5 GB (suite fixtures 39.7, diagnostic-archive 34.2, gate-volume 17.2) | AI play tooling |
| `C:\Users\mschon\.codex\worktrees\` | 18.6 GB | Codex worktrees of viblivion / viblivion-qa | Codex |

## Cleanup plan

### Done on 2026-12-22 (about 368 GB)

Free space after cleanup: C: 946 GB, D: 1,863 GB, E: 900 GB, F: 1,276 GB. The game install was checked before and after every step. The log is in the session scratchpad (`cleanup_log.jsonl`).

| Item | Freed | Check before deleting |
|---|---:|---|
| `D:\StaticAudit\sandboxes\`, `mods\static_audit_s{3,7,14}` | 177 GB | no reparse points, no running games; game `Shaders` and `D:\StaticAudit\vibqa\` intact after |
| `var\agent-chat\suite-*` (65 pytest output trees) | 41 GB | no reference from `src` or `tests`; their junctions only point at each other |
| `var\agent-chat\diagnostic-archive` | 34.6 GB | full byte comparison: all 38 sessions identical on `E:\ViblivionQA\ai_sessions` |
| `E:\ViblivionQA\sandboxes\` (284) | 19.1 GB | no `running` DB row; removed with `safe_remove_sandbox` |
| 130 clean worktrees | 82.3 GB | `git status` clean at recheck; each HEAD kept as `refs/archive/wt/<name>` (120 in `viblivion`, 10 in `viblivion-qa`), then `git worktree prune` |
| 13,123 leftover mailbox BMPs | 6.7 GB | converted to `mailbox/frame_<seq>.png`, pixels compared before deleting; they are the missing turn frames of [AI-357](issues/AI-357/README.md) |

### Tier A candidates after verification (done; kept for reference)

| Item | Reclaim | Why it is safe | How |
|---|---:|---|---|
| `D:\StaticAudit\sandboxes\` (31) | 161 GB | all 31 runs finished (ok 21, failed 5, cancelled 5); copies of game BSAs + shots already in `artifacts\` | junction-safe delete |
| `E:\ViblivionQA\sandboxes\vib_run_*` (219) + `ai_*` (64) | 18 GB | finished runs; artifacts copied out at run end | `safe_remove_sandbox` per dir |
| clean `E:\ViblivionQA\worktrees\*` (135 of 149) | 81 GB | no uncommitted changes. **First** keep each HEAD as `refs/archive/wt/<name>` in `..\viblivion` (zero disk cost), then `git worktree remove` / `prune` | git |
| `var\agent-chat\diagnostic-archive` | 34 GB | 38 sessions matched by file name and size, with identical manifest SHA-256 values against `E:` | delete after a final hash check |
| empty dirs, repo `loop.cpp` / `qa.db` (0 bytes), `.tmp-work-history-review-tests\` | ~0 | empty or unreferenced | delete |

### Tier B items requiring a decision

| Item | Size | Options |
|---|---:|---|
| AI session frames | 549 GB | 756 sessions are cited in `docs/` (252 GB). 1,479 uncited (283 GB, 1,226 of them from the last 3 days). Options: (1) convert frame `.bmp` to `.png` (lossless, about 90 % smaller on dated sessions; confirm the WebUI frame route first); (2) thin uncited sessions to every 10th frame plus the last 20; (3) delete uncited sessions older than N days. Keep `_nodes\` (needed for `--from-node`). |
| Uncited dumps | 80 GB (67 files) | 33 cited dumps (72 GB) back issue docs, and most of those already have `stack.txt` extracted. Keep the 15 dumps from the broken-install window (17 GB) as incident evidence for H-511. |
| `scratch\`, `scratch_probes\`, `repro\` | 147 GB | ad hoc. Keep what an issue doc cites; archive or delete the rest. |
| `artifacts\vib_run_*` for old builds | up to 107 GB | DB-referenced. Deleting breaks those runs in the WebUI. Needs a retention rule (e.g. keep goldens, the latest N runs per scenario and build, and anything cited). |
| `builds\` not used in 14 days | part of 42 GB | each build can be rebuilt from its SHA |
| dirty worktrees (14) | 23.5 GB | uncommitted diffs. Save each as a patch first. |
| `var\agent-chat\suite-*` fixtures | 39.7 GB | Codex: test fixtures. Check whether the tests need them. |

### Keep

`db\`, `golden\`, `builds\` in active use, `ai_sessions\_nodes\`, `var\agent-chat\gate-volume` (7.3 GB unique, cited in AI-352). `D:\StaticAudit\mods\static_audit_s14\` was deleted on 2026-12-22 with approval, after the restore was verified.

## Data produced on the broken install

From 2026-12-22 04:35 UTC until the restore at 05:51:57 UTC, the game ran without `Data\Shaders`. Captures show only the HUD over a black world, and exterior loads crash in `ParallaxShader` SetPixelShader. Treat runtime results from that window as unverified on a clean install. [H-511](issues/H-511/README.md) lists them.

# H-520: The recordings of AI play fill the drive

**Type:** Harness / QA Runner. **Status:** open. New sessions are stored small from now on, and the old ones are packed: 1,312 GB became 149 GB ([#75](https://github.com/gnarlyman/viblivion-qa/pull/75)). The limit for `ai_sessions` and the archive on the NAS are not decided. Found on 2026-12-27.

**Seen:** three of four test sessions were refused with `disk_full`: 131 GB free on `E:`, 140 needed with four other games running. Running games save and stop at 50 GB.

**Cause:** 3.6 GB for each hour that one character plays, 257 GB a day for three around the clock. `ai_sessions` had 1,312 GB in 3,339 sessions. Pictures were kept as PNG, and logs as they were written. The option to store pictures as WebP was never switched on, and did not work for careers: a stretch that ends with `play stop` was not eligible, and a frozen copy of the code found no `docs` to check for cited sessions.

## What a session of 1 h 50 min takes

| Part of `batch1_neutral_037` | Before | Now | How |
|---|---:|---:|---|
| 9,803 pictures | 4.02 GB | 0.38 GB | Written as WebP straight from the shim's picture. 13 ms each, a PNG takes 25 |
| `turns.jsonl`, `status.jsonl` | 1.79 GB | 0.02 GB | xz when the session ends, nothing lost |
| `mailbox`, 30,706 files | 0.80 GB | 0.01 GB | one xz file when the session ends, nothing lost |
| **Total** | **6.67 GB** | **about 0.5 GB** | |

- An original is deleted only after its copy was read back from the disk. Logs have to be the same byte for byte, pictures the same view at the same size.
- The last 100 pictures before a crash or a freeze are kept as exact PNG.
- The WebUI, the audits and the tools read packed sessions like any other. Reading is as fast: unpacking runs at 1 GB/s, the JSON behind it at 0.1.
- `vibqa play pack ID --undo` gives the logs back. How to read a session in a script: [STORAGE.md](../../STORAGE.md).

## Old sessions

The owner approved all of it on 2026-12-27: logs, all pictures, cited sessions, and sessions of other agents. Sessions that crashed keep their PNG pictures, and saves are not touched.

| Step | Result |
|---|---|
| Step pictures of 1,523 sessions to WebP, 09:06 to 09:55 | 720,532 pictures, 261 GB saved, 0 errors |
| Trial on 12 sessions, page compared before and after | The same, all pictures load |
| Logs and remaining pictures of all sessions, `vibqa play pack --all --pictures` | 1,095 GB became 149 GB. 2,671 sessions are packed, 0 errors |
| `vibqa play pack --all --check`: every packed session read back | 2,671 of 2,671 are right: logs by SHA-256, mailboxes by the number and size of their files |

**Free on `E:`:** 1,297 GB, up from 110 GB. The 61 sessions that crashed or froze keep 30 GB of PNG. Sessions with less than 4 MB of logs were left as they are.

832 sessions have no pictures. All of them are from 13 to 18 December, and an earlier clean-up deleted the pictures of that time ([AI-554](../AI-554/README.md)). 331 of them are not packed at all.

## What else fills `E:`

Measured on 2026-12-27, besides `ai_sessions`: about 460 GB.

| Folder in `E:\ViblivionQA` | Size | What |
|---|---:|---|
| `artifacts` | 151 GB | Captures of each scenario run |
| `scratch_probes` | 65 GB | Trials of December 9 and 10 |
| `scratch` | 61 GB | Trials for single pull requests. 78 of 86 folders are older than a week |
| `builds` | 50 GB | |
| `worktrees` | 37 GB | |
| `repro` | 32 GB | 192 runs of December 11 |
| `mods`, `golden`, `archive`, others | 65 GB | |

## Open, for the owner

1. **A limit for `ai_sessions`,** checked at the end of each session, not by a timer (H-53). What is too old goes to the NAS as one file. Result, summary and saves stay.
2. **Fewer dumps in the rotation of Windows:** 328 GB on `F:`, up to 100 dumps. The ones that matter are kept apart ([H-517](../H-517/README.md)), 44 GB.
3. **Old trials:** `scratch_probes`, `repro` and the old part of `scratch`, about 150 GB. Keep what a document cites, archive or delete the rest.

`D:` is empty (1,979 GB free) and can hold the archive until the NAS is set up.

**Code:** `packing.py`, `retention.py`, `journal.py`, `session.py`. **Tests:** `test_play_packing.py`, `test_play_retention.py`, `test_play_frames.py`.

## 2026-12-29: `ai_sessions\_cache` holds 2.6 GB, most of it out of date

- `rt_play\code`: 1.2 GB of code copies, one per code version. Nothing removes them.
- About 700 MB of tables of older versions (`esm_world_*_v1`-`v39`, `ground_*_v1`/`v2`, `solid_*_v1`/`v2`, `navgrid_*_v1`/`v2`, …). Each version writes a new file and leaves the old one.

All of it can be built again. Wanted: when a table is written, those of the same name with an older version go; and code copies go once no session that still runs, or is kept for replay, names them. Not removed by hand: other tools may still name the old versions.

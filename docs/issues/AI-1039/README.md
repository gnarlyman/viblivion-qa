# Death and load_menu reloads leave Oblivion64.exe parked 115-173s; 5 paths unnecessarily kill live engines

**Classification:** AI Play / Harness Issue (`viblivion-qa`).

## Summary (Measured `2026-12-31`)
In-engine `LoadMenu` (`1038`) reload via `running.take_over()` takes only **1.5-1.8s** (`load_menu`, 53f) or **4.7-6.3s** (`dead`, ~273f). Across 7 measured transitions (`batch1_knight_183..186`, `vanilla_new_good_009..011`, `vanilla_new_evil_015..017`), total failure-to-`turn=0` took **74-173s** (`parked_ms`: **60.2-164.3s**):

- **Phase A (`rt_play/pilot.py:839-855`)**: `_live_on()` does not check `s._game_over()` or modal `MessageMenu` (`1001`), ticking dead-corpse frames and blocking on in-flight LLM calls (12-120s worst case).
- **Phase B (`session.py:6267-6381`, `packing.py:163-199`, `checkpoints.py:239-372, 679-739`, `career.py:345`)**: Synchronous post-park `mailbox.tar.xz` LZMA pack+verify+unlink of up to 47,776 files (`25-85s`), `checkpoints.clean_progress()` full-career `.ess` re-hashing & code-id cache-miss storm (`20-65s`), `career.last_state()` decompressing all chapters from turn 0, and 7x seed `.ess` parsing.
- **Phase C (`session.py:1723-1848`, `pilot.py:678-702`)**: Cold subprocess `PlaySession.preflight()` re-parses ESM/ESP catalogs ~50 times (**56.2-60.9s** every reload), and cold planner `stand_by` stalls `11-29s` at `turn=0`.

## Avoidable `Oblivion64.exe` Kills
1. `running.KEPT` (`running.py:35-36`) omits `error`, `driver_timeout`, `driver_error`, `driver_invalid`.
2. `cli.py:638-643` (`request_stop`) writes `mailbox/stop`, which kills `Oblivion64.exe` via `TurnExit("stop_file")`.
3. `career.py:854, 917` (`kept_game`) kills parked engines on supervisor exit/restart.
4. `session.py:1890` skips seeding `Saves/weye.ess` for `new_game` launches, risking `CannotTakeOver` on a first forced `LoadMenu`.
5. `running.differs()` restarts live engines on `Audio:bMusicEnabled` changes.

## Fix Plan
- Offload post-park `packing`, `retention`, `review`, `timeline` to a detached low-priority subprocess (`CREATE_NO_WINDOW`).
- Disk-cache immutable `preflight()` ESM/world catalogs keyed by active plugin file signatures + loader digest.
- Cache `.ess` SHA-256 by `(size, mtime_ns)`, key `clean_progress` cache on `_VERIFIER_FILES` hash (`REMEMBERED=256`), parse seed `.ess` once, read `turns.tail.jsonl` first in `last_state`.
- Immediate `_game_over()` abort in `_live_on()` + same-encounter plan carryover.
- Park on `error`/`driver_*`, stop writing `mailbox/stop` on soft stop, adopt alive parked `game.json` on `career.py` start/self-reexec, seed `weye.ess`, ignore `bMusicEnabled` in `differs()`.

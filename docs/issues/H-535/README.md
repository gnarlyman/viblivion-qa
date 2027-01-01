# WebUI click/video freezes, O(N^2) chat delta storm, and 25 GB SQLite event bloat

## Summary
Live profiling on `:8770` and `E:\ViblivionQA` identified compounding backend, frontend, and SQLite retention bottlenecks causing UI click stalls, live game video playback freezes during AI chat, and 25.66 GB of runaway SQLite disk usage.

## Baseline Metrics (2027-01-01)
| Metric | Baseline |
| --- | --- |
| `E:\ViblivionQA\db\vibqa.sqlite` | 17,080.92 MB (4,373,530 pages, `freelist=0`, `auto_vacuum=0`, `events` rowid max `1,400,688`, avg `37,763 B`/row) |
| `E:\ViblivionQA\db\ops.sqlite` | 8,576.39 MB (2,195,557 pages, `freelist=2,176,379` = 8.30 GB free, `auto_vacuum=0`, `ops_events` 2,000 rows avg `37,416 B`/row) |
| `E:\ViblivionQA\ai_sessions\_usage\decision_calls.jsonl` | 21.95 MB |
| `E:\ViblivionQA\runtime\` | 43 exported runtime directories |
| `GET /api/comparisons?history=true&compact=true` | 2,019.1 ms / 4,575,227 B |
| `GET /api/overview` | 1,692.6 ms / 934,504 B |
| `GET /api/perf` | 521.3 ms / 929,342 B |
| `GET /api/ai/sessions/vanilla_new_knight_048?since=-1&limit=120` | 325.3 ms / 128,450 B (`If-None-Match` returned `200` in 43.4 ms instead of `304`) |
| `GET /api/scenarios?compact=true` | 183.8 ms / 1,051,724 B |
| `GET /api/ops/overview` | 75.4 ms / 68,176 B |
| `GET /api/ops/chat/agy-lead` | 27.9 ms / 915,287 B |
| `GET /api/ops/chat/claude-lead` | 42.7 ms / 703,140 B |
| `GET /api/ops/chat/codex-lead` | 30.0 ms / 548,390 B |
| `GET /api/ai/usage` | 16.1 ms / 249,478 B (`304` in 19.5 ms) |
| `GET /api/ai/sessions?recent=24` | 42.3 ms / 65,430 B (`304` in 18.4 ms) |
| `GET /api/ai/sessions?recent=0` | 39.9 ms / 13,488 B (`304` in 2.5 ms) |
| `GET /api/health` | 20.4 ms / 435 B |
| `GET /api/active` | 26.1 ms / 7,648 B |

## Root Causes
1. **Runaway SQLite disk usage & synchronous WAL checkpoints:** `vibqa.sqlite:events` has zero retention trigger/drain; `chat_harness.py` flushes full cumulative 40-70 KB messages every 80 ms into `ops_events` and forwards them into `vibqa.sqlite:events`. `ops.sqlite` retains 8.30 GB of unvacuumed freelist pages.
2. **O(N^2) chat streaming DOM rebuilds & event-loop stalls:** `ops.js:syncTranscriptMessagesInPlace()` re-renders all 80 messages on route changes, `ops_lead_updated`, and side-panel updates, destroying in-flight click targets and re-running Markdown/DOMPurify + escaping closed thoughts. `/api/events` runs `json.dumps` on the asyncio event loop shared with `ai_video.py:_relay()` H.264/PCM WebSockets.
3. **Poor `#ai?s=<sid>` 304 hit rate & tab-hover subprocess storms:** `rt_sig` changes 10x/sec with `telemetry_10hz.jsonl`, and `ai_session` does heavy `.ess`/incident reads before checking `If-None-Match`. `ai_watch.js` spawns `vibqa.live.streamer` immediately on `pointerover`.
4. **Uncached heavy endpoints & SSE click-eating:** `ComparisonHistory.completed()`, `read_bridge_and_stack_status()`, and `IssueTrackerManager.parse_rows()` lack mtime/TTL caching. Background SSE refreshes replace `root.innerHTML` mid-click.
5. **No bounded WebUI/storage metrics:** Lack of `Server-Timing`, asyncio event-loop lag, browser longtask/event duration, MSE video seek/drop counters, and SQLite freelist health surfaced on `#doctor`.

## Plan
- Worker 1 (`qa-codex-1`, `perf/webui-backend-db`): DB retention + drain threads, slim/coalesced `ops_chat_delta` + compact chat API + on-demand message endpoint, `/api/events` off-loop serialization, `/api/ai/sessions/{sid}` early ETag/304 & frame wait semaphore, caches for history/bridge/tracker/CLI, and zero-disk `src/vibqa/web/metrics.py`.
- Worker 2 (`qa-codex-scen`, `perf/webui-frontend-ui`): O(1) revision-gated chat rendering + lazy closed thoughts + throttled streaming markdown, pointer-interaction guards against SSE click-eating, `#ai` watch cadence/hover-intent/panel memoization, `#live` connection reduction, `perf_telemetry.js` + `#doctor` card, and Playwright responsiveness tests.
- Deploy via runtime export, compact `vibqa.sqlite` and `ops.sqlite` safely (without stopping `viblivion-qa-chat`), prune stale runtime exports, and re-benchmark.

## Resolution & Live Verification (2027-01-01, PR #481, `web-c89e96b6`)

Merged [PR #481](https://github.com/gnarlyman/viblivion-qa/pull/481) (`c89e96b6b39af631ba1f3aecaba5e202c93e52dd`), deployed `E:\ViblivionQA\runtime\web-c89e96b6` to `viblivion-qa-web-local` (`:8770`), pruned 15 old `web-*` runtime exports (`225.22 MB`) and stale `tmpd0q6w3l4` (`10.25 MB`), pruned `1,249,537` old `vibqa.sqlite:events` rows (keeping `4,000`), and compacted both SQLite databases with `auto_vacuum = INCREMENTAL` (`2`) and zero non-event rows lost.

### Live Before / After (`:8770`)

| Metric | Baseline (`web-c14fa80a`) | After (`web-c89e96b6`) | Delta |
| :--- | :--- | :--- | :--- |
| `vibqa.sqlite` size | `17,182.45 MB` (`auto_vacuum=0`) | `491.38 MB` (`auto_vacuum=2`, `events` span `4,000`) | **-97.1%** (`-16,691 MB`) |
| `ops.sqlite` size | `8,576.39 MB` (`auto_vacuum=0`) | `61.75 MB` (`auto_vacuum=2`, `ops_events` span `2,000`) | **-99.3%** (`-8,515 MB`) |
| `GET /api/ai/sessions/vanilla_new_knight_048?since=-1` (`If-None-Match`) | `200` / `43.4 ms` (`325.3 ms` cold) | **`304` / `3.9–4.2 ms` (`0 B`)** (`17.2 ms` miss) | **304 hits restored** |
| `GET /api/ai/sessions?recent=0` (`If-None-Match`) | `304` / `2.5 ms` | `304` / `2.1–2.2 ms` (`0 B`) | Fast |
| `GET /api/comparisons?history=true&compact=true` | `2,019.1 ms` / `4.58 MB` | **`116.1–135.5 ms`** (`328 KB` gzip) | **~16x faster** |
| `GET /api/comparisons?history=true&compact=true&include_scenarios=true&history_version=<ver>` | `5.15 s` / `4.93 MB` every re-entry | **`66.5–76.7 ms` / `67 B`** (`724.9 ms` cold) | **~70x faster / -99.999%** |
| `GET /api/ops/chat/agy-lead?compact=true` | `951,640 B` (default) | `648,626 B` (`-31.8%`; trimmed `thoughts > 1600`) | Metadata `411 KB` left as follow-up candidate |
| `GET /api/perf/webui` | N/A | `200` / `20.5 ms` (`app;dur=3.60 ms`, `Server-Timing`) | Live |

### Verification
- `ruff check src tests tools/test_webui_responsiveness.py`: passed
- `pytest` (16 files including 12 Playwright responsiveness tests): `186 passed`
- Isolated `vibqa serve` + `tools/ui_check.py` (8 routes): exit `0`, `errors: []`, all 8 screenshots inspected clean
- Post-compaction row counts: all persistent tables in `vibqa.sqlite` and `ops.sqlite` verified `>=` pre-compaction (`builds=415`, `scenarios=453`, `runs=15551`, `artifacts=437348`, `finding_signatures=10317`, `run_observations=156575`, `comparison_summaries=8498`, `batches=773`, `work_orders=24->25`, `raw_incidents=543`, `chat_messages=1368->1370`)
- `viblivion-qa-chat` left running (PID `28780`) with Scheduled Task updated to `web-c89e96b6` and `refresh_requested=1` for cooperative idle upgrade
- Follow-up `src/vibqa/play/**` ticket `#25` remains queued for Team 2 (`qa-claude-1`)

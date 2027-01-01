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

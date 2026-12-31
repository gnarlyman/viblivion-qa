# rt-play loses 21-33% unrecorded Python wall time per session and active WebUI session poll takes 1.37s

**Classification:** AI Play / WebUI Performance Issue (`viblivion-qa`). Follow-up to `AI-1000`.

## Measured Impact (`2026-12-31`, Builds 408/410)
- `batch1_neutral_189`: `21.5%` (`1,978s`) unrecorded Python gap outside `run_s` | `batch1_good_183`: `33.0%` (`2,248s`) | `batch1_knight_181`: `33.3%` (`1,375s`) | `batch1_knight_186`: `28.2%` (`979s`).
- Live WebUI: `GET /api/ai/sessions/{active_sid}` takes **1,367.1 ms**; `GET /api/overview` takes **844.0 ms** (`936.8 KB`).

## Root Causes
1. `session.py:5175, 5316`: Double `_model_obs` on identical `self.cur` between turn N end and turn N+1 start.
2. `vision.py:1272-1276`: `refresh_survey` requires `and cached` (truthy!), so empty `[]` surveys (e.g. `Ghosts of Vitharn`) re-run A* and `_by_word` on every combat tick.
3. `session.py:1574-1585`: Computes `stash.summary`, `preparation.view`, and `tracker.view` synchronously during combat `_model_obs` even though `RtPilot` skips them.
4. `session.py:6149`: `ChapterWriter(self.dir, capacity=1)` breaks `_detach_tail()` (saves 1 row instead of 128), and `soak/chapters.py:217` runs LZMA compression on an in-process GIL thread against 700+ MB `turns.tail.jsonl`.
5. `web/ai.py:689, 981, 1159, 1214`: `@lru_cache` keyed on 10 Hz mutating `turns.tail.jsonl` misses every poll; `ai_frame` blocks FastAPI threadpool via `time.sleep`; `web/app.py:372-402` builds 200 comparisons for overview.
6. `tests/test_play_nav_drawn.py:15, 37`: Import-time `CACHE.is_dir()` on hardcoded `E:/` errors pytest collection without `OSError` guard.

# Twitch Broadcaster Frame Drops (6.5%–9% Actual Loss)

## Classification
- **Domain:** Harness / Live Twitch Broadcaster (`viblivion-qa`)
- **Severity:** High (continuous visible stutter, dropped frames, ~90% single-core CPU burn at 30 fps, unusable at 60 fps)

## Live Baseline Evidence (`i9-13900KF`, `RTX 4090`, 6 live `Oblivion64.exe` soak games)
- **`PID 30424` (`batch1_knight_195`, native `1440x1080`, 30 fps, `h264_nvenc`):** `uptime_s=790.7s`, `frames_sent=22,157`, `dropped_frames=1,532` (**6.46% reported**).
- **`PID 8660` (`vanilla_new_knight_026 -> 027`, `640x480` upscaled, 30 fps, `h264_nvenc`):** `uptime_s=568.4s`, `frames_sent=15,496`, `dropped_frames=904` (**5.51% reported** / **~1,526 actual missed = 8.96% real loss**); live 10s sample burned **88.0% of 1 core** (`61.2%` user + `26.7%` kernel) with 15 `libswscale` worker threads thrashing kernel locks.
- **Ruled out:** Vulkan capture shim (`Local\vibqa_live_19716`: `SHM dropped=0`, `31.06 fps`, `game_us=33.5 us`, `copy_us=320.6 us`) and Python 3.13 Windows `time.sleep` (`+0.20..+0.35 ms` p50 overshoot).

## Measured Root Causes (7)
1. **Synchronous NVENC `delay=0` + `zerolatency=1` + `"b": "0"` bug (`twitch.py`):** `"b": "0"` clobbers `ctx.bit_rate` to `None` (`5700 kbps` instead of `6000 kbps`; `bufsize=2*bitrate` allows `670 KB` IDR bursts); `delay=0` stalls synchronously per frame behind 6 Vulkan games (`10.12 ms` p50 / `16.88 ms` p95 / `45.00 ms` max vs `2.11 ms` p50 / `4.79 ms` p95 / `5.22 ms` max with `nv12`, `tune=ll`, `bf=2`, `multipass=disabled`, `bufsize=bitrate`).
2. **1 Hz full `480x1080` Pillow sidebar rebuild on video thread (`overlay.py`):** `OverlaySnapshot.display_key()` includes `int(engine_uptime_s)` / `int(uptime_s)`, invalidating `_sidebar_cache` every 1.0s (`18.55–28.12 ms` wall spike every second vs `0.22 ms` dirty-rect timer redraw / `0.00 ms` off-thread).
3. **PIL CPU bilinear upscaling (`640x480 -> 1440x1080`) + redundant re-compositing on static frames (`overlay.py`, `twitch.py`):** `12.44–14.16 ms` p50 (`22.68 ms` HUD) every frame even when `last_seq` is unchanged vs `~0.8–1.2 ms` `libswscale` `FilterGraph(threads=4)` and `0.00 ms` on static frames.
4. **Per-frame memory/pixel-format churn + 16-thread `libswscale` kernel thrash (`twitch.py`, `overlay.py`):** BGRA->RGB swizzle (`3.81–5.08 ms`), fresh `6.22 MB` `np.empty` (`VirtualAlloc` + page faults, `1.96 ms`), and `from_ndarray().reformat("yuv420p")` waking 16 threads (`3.18 ms` wall, `10.68 ms` CPU / `5.99 ms` kernel) vs reusable `bgr0` `AVFrame` (`0.23 ms`) + persistent `FilterGraph(threads=4, bgr0->nv12)` (`0.71 ms` wall, `2.26 ms` CPU / `0.69 ms` kernel).
5. **Synchronous disk/directory scans on video thread (`twitch.py`, `overlay.py`):** `discover_career_target()` scans all `4,408` dirs in `ai_sessions/` (`5.81 ms` on `batch1_knight` / `2.19 ms` on `vanilla_new_knight`) every 1.0s; `DecisionFeed.poll()` reads 196–262 KB JSONL tails (`4.96–6.98 ms`); `_atomic_write_json` / `load_twitch_settings` run synchronously every 2.0s.
6. **Blocking RTMPS TLS writes + uncached rollover slates + lazy NVENC open (`twitch.py`, `overlay.py`):** Blocking `container.mux()` over `31.5 ms` RTT WAN stalls pacing; uncached `render_slate(..., last_game_frame=...)` burns `26.7–38 ms/frame` during every session handover; unopened codec lazily initializes NVENC (`~130 ms`) after `stream_started_at`, dropping 4–7 frames at startup.
7. **Pacing, telemetry, keyframe, and priority defects (`twitch.py`, `twitch_settings.py`):** `dropped_frames += target_frame_idx - frame_idx - 1` undercounts every skip by 1 frame; jumping `frame_idx` can skip over `frame_idx % gop == 0` forced IDR; `read_frame()` runs before the pacing sleep gate; broadcaster launches at `BELOW_NORMAL_PRIORITY_CLASS`.

## Prototype Verification Targets
- 3-thread decoupled pipeline (Control/Overlay thread -> Real-Time Pacing/Encode thread -> Bounded Async RTMPS Mux thread) + NVENC `nv12`/`p4`/`ll`/`high`/`bf=2`/`bufsize=bitrate` + pre-opened codecs + `NORMAL_PRIORITY_CLASS`.
- Prototype measurements on this host: `640x480->1440x1080 @ 30fps`: `4.22 ms` p50 / `7.59 ms` p95 / `10.28 ms` max (`0/90` dropped); `1440x1080 @ 60fps`: `4.69 ms` p50 / `5.72 ms` p95 / `6.94 ms` max (`0/180` dropped).

## Resolution — PR #380 (`1d866380`, merged to `main`)
Implemented the 3-thread decoupled NVENC/NV12 broadcast pipeline (`src/vibqa/live/twitch.py`, `src/vibqa/live/overlay.py`, `src/vibqa/web/twitch_settings.py`, `src/vibqa/web/static/views/settings.js`, `tests/test_twitch_broadcaster.py`, `tests/test_twitch_settings_web.py`):

- **Unit & Lint:** `58 passed`, `ruff check src tests` clean.
- **WebUI (`#settings`):** Isolated `vibqa serve` + Playwright `tools/ui_check.py settings` passed with `0` console/page errors; visually verified `ui_settings.png`.
- **4×30s Real-Hardware NVENC SHM Soaks (`i9-13900KF`, `RTX 4090`, 6 live `Oblivion64.exe` games):**

| Run (30s `.flv`, `h264_nvenc`) | Eff FPS | Dropped Gaps | Max DTS Gap | Video / Audio kbps | Keyframe Interval | True CPU (1-core) |
|---|---:|---:|---:|---:|---:|---:|
| Baseline live `PID 8660` (`640x480`, 30fps) | ~27.3 | 8.96% real | >100 ms | ~5700 / 160 | drifted | 88.0% (26.7% kern) |
| `vanilla_new_knight` (`1388x1041`, 30fps) | **30.03** | **0** | **34 ms** | **6020 / 160** | **2000–2000 ms** | **28.9%** (3.1% kern) |
| `vanilla_new_knight` (`1388x1041`, 60fps) | **60.03** | **0** | **17 ms** | **6003 / 160** | **2000–2000 ms** | **52.2%** (4.0% kern) |
| `batch1_good` (`640x480`, 30fps) | **30.03** | **0** | **34 ms** | **6119 / 160** | **2000–2000 ms** | **20.0%** (3.8% kern) |
| `batch1_good` (`640x480`, 60fps) | **60.03** | **0** | **17 ms** | **6006 / 160** | **2000–2000 ms** | **35.1%** (6.5% kern) |

- All 4 soaks verified `mono_v=True`, `mono_a=True`, `neg_v=0`, `neg_a=0`, and visually inspected decoded `.png` frames.
- **Live Rollout:** Currently running live `vibqa.live.twitch` (`PID 8660`) left untouched; rollover onto `1d866380` pending explicit coordinator/user approval.

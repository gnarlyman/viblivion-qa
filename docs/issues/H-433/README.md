# H-433 · Look up a pinned build across the full registry

**Harness / QA Runner.** Launching a targeted interaction on this host returned `Build #135 not found` after build 235 registered. The database still held build 135 at `5a9f1a04a55175054060f31393f57e5cf2d162c3`. Its executable retained SHA-256 `ada913a81c7fa1997e42e988044013507de8558ffa58ed0c0c44853ed8f31a75`.

The explicit selection path searched only the 100 most recent rows. Use the existing primary-key lookup for an explicit build ID. Automatic selection continues to consider the newest eligible builds. An unknown ID must still raise an error.

`tests/test_default_build.py` reproduced the error for build 1 after 100 newer registrations. The regression now passes. The [targeted runs](../AI-237/README.md) and autonomous `L5_terra_135` successfully launched the pinned build. No game change.

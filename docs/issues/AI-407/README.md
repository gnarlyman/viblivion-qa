# AI-407: AI Sessions page built around watching

**Status: BUILT on 2026-12-24, checked on live sessions.** How it works: [Live AI Sessions page](../../AI_PLAY_DESIGN.md#live-ai-sessions-page).

## Asked for

Seeing what happens and watching it in real time matter most. Everything else stays reachable, behind buttons.

## Before

- The live picture was one card among a dozen, started by a button, and scrolled out of sight.
- Turns were codes: `attack ref=FF000F5C style=tactical`, outcome `hostile_near`.
- The page showed the last finished turn, not the one being played.

## Now

![Watching a session](watch.jpg)

![All sessions](all.jpg)

- **Watching:** the video starts by itself and fills the window. Beside it: what the AI does, why, what it expects, and the turns so far.
- **Behind buttons:** Goals, Character, Gear, Tactics, Guide and Run.
- **All sessions:** the live games side by side, the finished ones in a table.
- **Phone:** the picture stays at the top while the rest scrolls.

## Checked

- Playwright Chromium on an isolated `--no-worker` server, against running sessions: 1440×900, 2560×1300, 1000×700, 1920×1080 full
  screen, 390×844 and 844×390. No console error, no failed request, no sideways scrolling.
- `tests/test_ai_viewer.py`, `test_ai_overview.py`, `test_ai_web.py`: wording, opening on a live session, an earlier turn and back,
  panels, recording, and that a stop needs a second click.
- Not tried on a running session: **Stop run** and **Record**. Their requests are tested against a stand-in server.

## Limits

- The dashboard serves the new page at once, but names in turns, the current turn on All sessions and the AI-395 fix come from Python
  code: they need a restart of `vibqa serve`. Until then the page says "Fighting an enemy".
- Classic sessions do not log their decisions, so the page shows their last finished turn.

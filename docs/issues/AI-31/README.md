# AI-31 — Active AI previews swap places as the games advance

_Formerly H-220._

**Harness / QA WebUI. Fixed locally on 2026-12-15.** Observed with three concurrent build 135 New Game sessions, `NG_v4_01` through `NG_v4_03`. No game change or server restart was needed.

## What moved

The [session listing](../../../src/vibqa/play/store.py) sorts by the most recent status write. The [overview](../../../src/vibqa/web/static/views/ai.js) used that order to move existing cards every second. Someone watching a position in the grid could see a different game there on the next refresh. In the two captures below, run 02 moves from center to right on the same turn and frame. In a separate eight-sample check, card order changed four times. All 17 thumbnails in that check matched the session identified by their card, title and link.

| Before, first sample | Before, next sample |
| --- | --- |
| ![Run 02 in the middle](before0.png) | ![Run 02 on the right](before1.png) |

The same card also kept its initial placeholder and LIVE badge state when a queued session started playing. With no image element to update, the first preview could stay blank until a page reload.

## Change and checks

Keep existing cards in place and append newcomers in session ID order. Removing a finished card closes the gap. Update the placeholder, image and LIVE badge in place. The recent sessions table keeps its existing order.

![Fixed grid with the three live sessions in ID order](after0.png)

- [Chromium regression test](../../../tests/test_ai_overview.py) drives the actual polling callback with changing session order, a first frame, a new arrival, completion, an empty grid and a restart. The old code reversed the two cards and, independently, failed to show the second image. The fixed code passed.
- On a separate server with no workers, 15 Chromium observations spaced 1.1 seconds apart kept the order 01, 02, 03. For each of 36 distinct 320-pixel previews, the session ID matched the link, title and image URL. Decoding the corresponding session PNG and applying the server's resize and JPEG settings reproduced its response bytes exactly.
- `tools/ui_check.py` checked `ai` and `ai?s=NG_v4_01` in Chromium with no console or page errors. The running dashboard served the same JavaScript bytes as the tested checkout.

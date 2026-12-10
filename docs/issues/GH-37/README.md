# ~~GH-#37 (`P2`): Controller Icons Corrupted When `Texture Size` != `Large` (`NiDX9SourceTextureData` + `TileImage`)~~

| Field | Value |
|---|---|
| **ID** | `GH-#37` |
| **Domain** | Game Issue |
| **Category / Title** | Graphics / Mip-Skip Single-Mip DDS OOB Upload (`NiDX9SourceTextureData`) |
| **Status** | ~~**MERGED ON `main` (PR #45 (`d36981d`))**~~ |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Clamped `keep >= 1` on 1-mip DDS, passed stripped `dataSize`, and locked `g_iTexMipMapSkip = 0` for controller glyphs (`TileImage.cpp`)

## Evidence & References

[PR #45](https://github.com/new-coke/viblivion/pull/45) (`Fixes #37`) / `lane4_evidence`

## Detailed Notes (Section B3 — Upstream GitHub Issues Triage & Resolution (`#8`, `#30`, `#32`, `#36`, `#37`, `#38` + Non-Bugs `#7`, `#17`, `#29`, `#31`, `#39`))

- **GH-#37 (`P2`): Controller Icons Corrupted When `Texture Size` != `Large` (`NiDX9SourceTextureData` + `TileImage`)** — **OPEN UPSTREAM — [PR #45](https://github.com/new-coke/viblivion/pull/45) (`fix/controller-glyph-mip-skip`, `Fixes #37`)** — *Game Issue (Graphics / Mip-Skip DDS Upload)*. Clamped `keep >= 1` on single-mip DDS textures (`NiDX9SourceTextureData.cpp`), passed the stripped buffer `dataSize` to RHI upload, and locked `g_iTexMipMapSkip = 0` for gamepad button glyphs (`TileImage.cpp`), stopping scrambled/blurry icon corruption (`issue37_before_skip2_journal.png` -> `issue37_after_skip2_journal.png`). **Standalone Repro on `main` (`f3128e1`):** Set `Options -> Video -> Texture Size` to `Medium` or `Small`, open Journal/menus with controller glyphs -> prompt icons render corrupted.

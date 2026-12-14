# G-110: BookMenu Illuminated Initial Letters (Fancy Drop-Caps) Appear Vertically Offset Slightly Too High

| Field | Value |
|---|---|
| **ID** | `G-110` |
| **Domain** | Game Issue (candidate) / UI & Font Layout (`BookMenu` / `Font::PrepText`) |
| **Category / Title** | BookMenu Illuminated Initial Letters (Fancy Drop-Caps) Appear Vertically Offset Slightly Too High |
| **Status** | **OPEN — user-reported; needs Retail `1.2.0416` visual parity check & `BookMenu` / `Font` baseline audit** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

User-reported 2026-12-12: when reading books in `BookMenu` that use large colored illuminated initial characters at the start of paragraphs (`Book/fancy_font/*` inline `<img>` / fancy font tags), those special initial characters appear positioned slightly higher vertically relative to the text lines than expected.

### Parity & Code Checklist

1. **Side-by-Side Retail `1.2.0416` vs `viblivion` Visual Check (`640x480` `iUIScale=1` and Native / Scaled High-Res):**
   - Open an illuminated book (e.g., *Brief History of the Empire* or *The Waters of Oblivion*, `player.additem` + equip in inventory) on Retail `1.2.0416` and `Oblivion64.exe` at both `1x` UI scale and `iUIScale > 1` / widescreen.
   - Overlay the book pages to measure exact Y-offset (in UI canvas units and pixels) of the illuminated initial glyph/image relative to the adjacent body text baseline.
2. **Engine Path Audit (`BookMenu.cpp`, `Font.cpp`, `TileText.cpp`):**
   - Inspect `BookMenu` tag parsing (`<img>` fancy-font inline quad placement / line-height / baseline offset) and `Font::PrepText` / `Font::MakeText` glyph Y-origin math against Retail `1.2.0416` disassembly, including any `iUIScale` or high-resolution scaling interaction.

## Evidence & References

Reported 2026-12-12.

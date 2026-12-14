# G-116: Title (Main) Menu Does Not Resize to Fit After a Resolution Change

| Field | Value |
|---|---|
| **ID** | `G-116` |
| **Domain** | Game Issue (candidate) / UI / Menu (MainMenu layout after resolution change) |
| **Category / Title** | Title (Main) Menu Does Not Resize to Fit After a Resolution Change |
| **Status** | **OPEN — user-reported; needs standalone repro (Options → Video resolution change vs display change) and Retail `1.2.0416` behaviour check** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |
| **Related** | [`G-115`](../G-115/README.md) (display change does not re-fit), [`G-117`](../G-117/README.md) (audio device change), [`G-79`](../G-79/README.md) (main-menu background black after device reset, merged PR #80) |

## Summary

User-reported 2026-12-13: after the resolution changes while the game is running, the Oblivion title (main) menu keeps its old layout — the menu and/or its background are not resized to fit the new resolution.

## Starting points (`origin/main` @ `24f31ba`)

- Find out whether the MainMenu (and its background movie / `MainMenu.xml` tiles) recomputes its layout from `InterfaceManager` screen size after a mode change, or only at menu creation. Retail UI tiles read screen size when the menu is built, so a menu that is already open may keep the old size until it is closed and reopened.
- Compare with in-game HUD / other menus after the same change, to tell whether it is the title menu only or the whole UI root (`pInterfaceRoot`, `iUIScale`; see [`G-29`](../G-29/README.md)).
- Related merged work: [PR #95](https://github.com/new-coke/viblivion/pull/95), [PR #80](https://github.com/new-coke/viblivion/pull/80) (`G-79`).

## To do

1. Standalone repro on `Oblivion64.exe`: at the title menu, change resolution (a) through Options → Video, (b) by changing the desktop / monitor resolution ([`G-115`](../G-115/README.md)); screenshot before/after; check whether leaving and re-entering the menu fixes it.
2. Retail `1.2.0416` comparison (Retail requires a restart for resolution changes, so this may be a viblivion-only path from live resolution changes).

## Evidence & References

Reported 2026-12-13. No upstream PR found (`gh pr list --repo new-coke/viblivion --state all`, 2026-12-13).

# G-71: A Still Player on the FortHomestead Tower Ledge Slides Off After a Turn

| Field | Value |
|---|---|
| **ID** | `G-71` |
| **Domain** | Game Issue (candidate) / Havok 64-bit (character controller), introduced in PR #47 |
| **Category / Title** | A Still Player on the FortHomestead Tower Ledge Slides Off After a Turn |
| **Status** | **OPEN — regression shipped in [PR #47](https://github.com/new-coke/viblivion/pull/47) (`589d9b0` / `v0.0.4`, build 58; inferred root); not yet reported upstream** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

In `s_coast_fort` (old script), after the second walk the player stands against the tower base on a ledge edge. On builds with PR #47 he keeps sliding after the mouse turn, about 0.13 u per frame, then drops about 20 u (Retail Z 798.8 vs viblivion 779.5, on all four earlier build-53 runs). Bisect, one run each: build 39 (plain `main`) rests at Z 797.2, 1.9 u from Retail (`V#3671`, 91.35); build 40 (PR #47 only) slides to 779.4 (`V#3672`, 84.26). Inferred to share G-68's root: the `&& bsupported` that PR #47 adds to the still-character skip keeps an unsupported still player simulated. Standalone repro, built from the logged positions and not run as written: `coc FortHomesteadExterior`, `tgm`, `tai`, `player.setpos x 22037.7`, `player.setpos y 31662.5`, `player.setpos z 801`, `player.setangle z 226`, close the console and turn the mouse. Expected (Retail / `main`): Z stays at about 797–799; on a PR #47 build the player slides and falls to about 779.

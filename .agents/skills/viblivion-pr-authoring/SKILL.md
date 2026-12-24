---
name: viblivion-pr-authoring
description: >-
  Use this skill whenever creating, updating, or reviewing pull requests for
  new-coke/viblivion (including draft PRs). Enforces the standard 6-section
  plain-English PR format, inline Before/After/Retail blink GIF hosting via
  gnarlyman/viblivion-qa, verified standalone Oblivion64.exe repro steps,
  and post-creation read-back verification.
---

# Viblivion PR Authoring Standard

Follow this template and checklist for every PR and PR comment opened against `new-coke/viblivion`. Keep all PR text and comments **terse and succinct**: use short sentences and tight bullets, and cut filler, preamble, and redundant restatements.

## 1. Required 6-Section PR Body Format

Open the PR from a player's perspective in plain, everyday language, and **never** include meta text announcing that you are doing so (no `(Plain English)` in headings, and no *"In basic terms..."*, *"In simple terms..."*, or *"From a player's perspective..."* in prose — just write plainly).

```markdown
### What This Fixes
1–2 terse sentences (or short bullets if multiple symptoms) from a player's perspective: what was broken in-game and what changes.
STRICT JARGON BAN IN THIS TOP SECTION: No C++ class/function names, file paths, hex addresses, INI key names (`iMultiSample`, `iSceneScale`), Vulkan/D3D9/RHI API calls, render-target/buffer names, shader/UV/viewport internals, or x64/pointer terminology. Use normal player terms ("anti-aliasing", "resolution scaling below 100%", "first-person hands", "invisible enemies behind walls") and keep all technical details in `### Root Cause` and below.

### Visual Evidence (Retail vs. Before vs. After)
- Lead with animated Before/After (or Retail/Before/After) blink GIFs hosted on `gnarlyman/viblivion-qa`, with a 1-sentence callout explaining *what to watch* and exact quantitative deltas (MAE, pixel count, position coordinates).
- Add side-by-side / `|Diff| x4` PNGs when helpful.
- Prefer normal-gameplay captures; if a synthetic test script creates a visible artifact (e.g., spawn-frame floating heads), explicitly annotate why it is there and why it helps illustrate the bug.

### Root Cause
Concise technical explanation citing exact files, functions, and Retail 1.2.0416 addresses/behavior where applicable.
Note any pre-existing out-of-scope caveats in a short parenthetical so reviewers don't flag them.

### What Changed
- **`src/path/File.cpp` (`FunctionName`, lines X–Y):**
  - 1–2 concise bullets describing the minimal change.

### Standalone Reproduction Steps (`Oblivion64.exe` only)
Works from any save or new game:
1. Give exact INI settings (e.g. singular `iMultiSample=4`) and standalone `Oblivion64.exe` steps. Prefer a paste-ready `@repro` block on builds containing [#104](https://github.com/new-coke/viblivion/pull/104). See [the repro guide](../../../docs/repro/README.md). Include a multi-line `Ctrl+V` console fallback for builds with [#102](https://github.com/new-coke/viblivion/pull/102) only. Split at loading screens and specify waits. Keep QA tooling out of player steps.
   - **Always embed repro scripts inline in collapsible, copyable `<details>` blocks — NEVER link to GitHub gists or external pages.** Embed every `@repro` script (and any helper `.py` ESP builder or standalone `.cpp` race harness) inline with a blank line right after `</summary>` and right before `</details>` so GitHub renders syntax highlighting and the one-click **Copy** button (expand → Copy → open console `` ` `` → `Ctrl+V`, or save and run `repro <path>`):
     ````markdown
     <details>
     <summary>Repro script: <code>name.txt</code> (expand, click Copy, then press <code>Ctrl+V</code> in console or run <code>repro &lt;path&gt;</code>)</summary>

     ```text
     @repro ...
     ```

     </details>
     ````
     (Use ` ```python ` for `.py` builders and ` ```cpp ` for `.cpp` harnesses.)
2. **Before:** Exact broken behavior (what the player sees or `player.getpos` output).
3. **After:** Exact fixed behavior.

### Verification & Performance
- Prefer headless CLI `--shim` or UI **Shim 60Hz** for automated Viblivion comparisons. Confirm `headless_active` and actual renderer settings on both sides. With #104, check `Repro.log` for a passing verdict and cite the named captures. Use `VIBQA_HEADLESS=0` for visible checks. Report harness throughput separately from gameplay performance.
- **Reproduced & verified with `viblivion-qa` scenarios:**
  - Clickable GitHub blob links to each `scenarios/scripts/<name>.txt` at the verified commit SHA, with run IDs (`V#...` vs `R#...`), exact pillar metrics (never mix `headline_pct` with `visual_pct`), and honest status if any run hit a cap/timeout.
- **Performance / VRAM:** Uncapped Tier-0 frame times (`FPSFrames.csv`) and VRAM deltas where applicable.
- **Regression check:** Full confirmed-scenario sweep summary (honestly noting commit baseline and any transient retries).
```

## 2. Hosting Visual Evidence Cleanly

1. Never dirty `C:\Users\mschon\repos\viblivion-qa`'s working tree.
2. Create a temporary worktree on a dedicated branch (e.g. `assets/pr-<slug>`) from `origin/harness/h121-preworld` or `origin/main`:
   ```powershell
   git -C C:\Users\mschon\repos\viblivion-qa worktree add -B assets/pr-<slug> E:\ViblivionQA\worktrees\wt_qa_assets <base_sha>
   ```
3. Place labeled blink GIFs (with a top header bar outside the game frame so nothing is obscured) and PNGs in `docs/assets/`, inspect extracted frames visually, commit, push to `origin`, record `$ASSETS_SHA`, and remove the temporary worktree.
4. Embed using permanent commit URLs:
   - Images: `https://raw.githubusercontent.com/gnarlyman/viblivion-qa/<ASSETS_SHA>/docs/assets/<file>`
   - Scenarios: `https://github.com/gnarlyman/viblivion-qa/blob/<ASSETS_SHA>/scenarios/scripts/<scenario>.txt`

## 3. Pre-Publish & Post-Publish Verification Checklist

1. **Upstream & Branch Hygiene:** Rebase onto latest `origin/main` in an isolated worktree under `E:\ViblivionQA\worktrees\`, verify `git diff --stat` and CRLF endings, and push to `fork` (`gnarlyman/viblivion`).
2. **Standalone Repro Sanity Check:**
   - Confirm every `coc <Cell>` EditorID actually exists in `Oblivion.esm`.
   - Place `fw` / `set gamehour` **after** `coc` (`CenterOnCell` resets weather).
   - If a `setini` toggle requires a world `Update*` tick (e.g., `UpdateWaterSystem`), explicitly instruct closing the console (`~`) between commands.
   - Verify exact INI key names (e.g., singular `iMultiSample`, not `iMultiSamples`) and confirm in `RendererInfo.txt` that the intended mode actually ran.
3. **PowerShell-Safe Submission:** Always pipe a single-quoted here-string (`@' ... '@`) into `gh pr create --draft ... --body-file -` (or `gh pr edit ... --body-file -`). Never pass markdown in double-quoted `--body "..."`.
4. **Mandatory Read-Back:** Immediately run `gh pr view <N> --repo new-coke/viblivion` and verify:
   - The opening `### What This Fixes` section reads purely from a player's perspective with zero code/engine/API/INI jargon and zero meta text (`(Plain English)`, *"In basic terms..."*, *"From a player's perspective..."*).
   - `mergeable == MERGEABLE`, balanced triple-backtick fences, balanced `<details>`/`</details>` tags with blank lines around every fenced code block inside `<details>`, zero external gist/repro links (`gist.github.com` / `gist.githubusercontent.com`), body length `< 65,536` chars, and zero PowerShell escaping glitches.
   - HTTP `HEAD` returns `200` for every embedded image URL and scenario link.

---
name: viblivion-pr-stacking
description: Native GitHub PR stacking (`--base <parent-branch>`), `stack/up-*` upstream PR mirroring, clean PR labeling, and non-draft `integration/qa-live` release build workflow for `gnarlyman/viblivion` -> `new-coke/viblivion`.
---

# `viblivion` Native GitHub PR Stacking & `integration/qa-live` Workflow

## 1. Branch & Native GitHub PR Stack Layout (`gnarlyman/viblivion` = `fork`, `new-coke/viblivion` = `origin`)
All stack assembly and integration builds run inside `E:\ViblivionQA\worktrees\pool\vib-stack-int`. **NEVER touch `new-coke/viblivion` (`origin`) or force-push the live head branches backing open PRs on `new-coke/viblivion`.**

- `gnarlyman/viblivion:main` — strict mirror of `new-coke/viblivion:main`.
- `staging/upstream-pr144` — `origin/main` + upstream PR `#144` (`EchoEclipseWolf` save corruption fixes), pre-merged into `integration/qa-live` until `#144` lands upstream.
- **Upstream-Open Mirror Branches (`stack/up-<N>-<slug>`):** Ready PRs already open on `new-coke/viblivion` (`up#161`–`#174`) are mirrored onto dedicated fork branches (`stack/up-161-...` .. `stack/up-174-...`) as the bottom links of the fork stacks (or `standalone` PRs when disjoint) so downstream fork PRs resolve adjacent conflicts natively on GitHub without mutating the upstream PR branch refs.
- **3 Chained Native GitHub PR Stacks (`gh api repos/gnarlyman/viblivion/pulls/<N> -X PATCH` setting `base` to parent PR branch):**
  1. `stack:actor-save` — Actor, Reference Teardown, ExtraData & Save (`main <- stack/up-161 <- ... <- fix/g208-save-buffer-worn-marks`)
  2. `stack:threading-render` — Threading, Loaders, RenderThread & Shutdown (`main <- stack/up-173 <- ... <- fix/g209-openal-shutdown-condvar`)
  3. `stack:obse` — OBSE Core Hardening & Native Extension Waves 1–4 (`main <- stack/up-162 <- ... <- feat/obse-wave4b-uncapper`)
- **Disjoint Ready PRs (`standalone`):** Ready PRs that touch zero shared files with any other Ready PR target `base: main` directly.
- **Stack Navigation Header:** Every stacked PR carries an idempotent `<!-- STACK_NAV_START --> ... <!-- STACK_NAV_END -->` block at the top of its description showing `Base`, `Next`, and the ordered clickable `#NN` chain.
- **`integration/qa-live` (Strictly Non-Draft Ready PRs Only):** `staging/upstream-pr144` + the 3 stack tip branches + all `standalone` Ready PRs (**0 Draft PRs**). Every QA sweep and AI Play career runs builds compiled from `integration/qa-live`.

## 2. Clean PR Labels (`gnarlyman/viblivion`)
- `standalone`: Independent Ready PR targeting `main`; touches zero shared files with other open Ready PRs.
- `stack:actor-save` / `stack:threading-render` / `stack:obse`: Chained native GitHub PR stack membership.
- `upstream-open`: Mirrors a Ready PR already open upstream on `new-coke/viblivion` (`[Upstream #N]` title prefix).
- `qa-soaking`: Ready non-draft PR included in the active `integration/qa-live` build.
- `upstream-ready`: Passed `qa-live` parity sweep + AI-play soak + cross-model review; ready to open on `new-coke/viblivion` (**Root-Only Rule:** promote stack-root PRs upstream first as parents merge).
- `needs-verification`: Draft PR awaiting standalone `@repro` or verification; **excluded from stacks and `integration/qa-live`**.
- `fork-only`: Experimental PoC (`#39`) or fork-only change; **excluded from upstream and `integration/qa-live`**.

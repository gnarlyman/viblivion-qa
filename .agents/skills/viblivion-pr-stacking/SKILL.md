---
name: viblivion-pr-stacking
description: Fork PR stacking, `staging/upstream-pr144` rebase, `integration/qa-live` release build workflow, and 5-label upstream promotion pipeline for `gnarlyman/viblivion` -> `new-coke/viblivion`.
---

# `viblivion` Fork PR Stacking & `integration/qa-live` Workflow

## 1. Branch & Stack Layout (`gnarlyman/viblivion` = `fork`, `new-coke/viblivion` = `origin`)
All stack assembly and integration builds run inside `E:\ViblivionQA\worktrees\pool\vib-stack-int`:

- `gnarlyman/viblivion:main` — strict mirror of `new-coke/viblivion:main`.
- `staging/upstream-pr144` — `origin/main` + upstream PR `#144` (`EchoEclipseWolf` save corruption fixes), pre-merged into `integration/qa-live` until `#144` lands upstream.
- **6 Subsystem Stacks on `fork`:**
  1. `stack/1-save-extradata` (`TESSaveLoadGame`, `ExtraDataList`, `InventoryChanges`)
  2. `stack/2-refr-ai-teardown` (`TESObjectREFR`, `Actor`, `ProcessLists`, package UAFs)
  3. `stack/3-threading-io-shutdown` (`RefMap`, `ModelMap`, `NiSemaphore`, `ModelLoader`, `IOManager`, `LipSync`, teardown)
  4. `stack/4-obse-core-and-waves` (OBSE core hardening + clean-room Waves 1–4b: SkyBSA/USV, Blockhead, MenuQue, ConScribe, Uncapper)
  5. `stack/5-render-ui-audio` (Vulkan RHI, shaders, FaceGen DXT, UI menus, OpenAL/dialogue)
  6. `stack/6-physics-highfps` (`physics-fixed60-interp`, character controller buoyancy, `Clone3D` Havok guard)
- `integration/qa-live` — `origin/main` + `staging/upstream-pr144` + `stack/1..6`. Every QA sweep and AI Play career runs builds compiled from `integration/qa-live`.

## 2. 5-Label Upstream Promotion Pipeline (`gnarlyman/viblivion`)
- `stage:1-fixing`: In progress; awaiting standalone `@repro` or `viblivion-qa` scenario permalink.
- `stage:2-soaking`: Merged into `integration/qa-live`; soaking in AI Play + Codex sweeps.
- `stage:3-upstream-ready`: Cross-model 3P Opus verified + sweep green + `viblivion-qa` commit permalink & inline `<details>` `@repro` ready.
- `stage:4-upstream-open`: Currently open on `new-coke/viblivion` (**Root-Only Rule:** only open the root PR of a conflicting stack upstream; promote children as parents merge).
- `scope:fork-only`: Experimental PoC (`#39`) or local integration glue.

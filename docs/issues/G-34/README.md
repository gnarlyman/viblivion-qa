# ~~G-34: AI / Combat — Knockback Pulls the Hit Actor Toward Its Attacker (`s_guard_arrest_resist`)~~

| Field | Value |
|---|---|
| **ID** | `G-34` |
| **Domain** | Game Issue |
| **Category / Title** | AI / Combat — Knockback Pulls the Hit Actor Toward Its Attacker (`s_guard_arrest_resist`) |
| **Status** | ~~**MERGED ON `main` (PR #74 (`7d28cfe`))**~~ |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

**Confirmation (2 runs, build `38` = PR #74 head):** `V#2779` 84.89%, `V#2781` 89.63% vs `81.25%` on build 37 (`V#2700`), same golden `R#2154`. End position y = `−157.22` / `−157.28` (Retail `−157`; build 37 `−37.47`), so the player is now pushed back as on Retail. x still differs (`24.8` / `−34.6`, Retail `12.8`) and `state` stays 90.61%: remaining combat/RNG noise.  User asked why the scenario scores ~80% while looking similar. Opus subagent: headline 81.25 = 0.5×69.08 visual + 0.35×90.60 state + 0.15×100; no hard gate. Shots match until the first punch (`f1388` identical), then the guard's pose and later the dialogue camera differ; after Resist, the player is pushed backwards (−y) on all 5 Retail runs and forwards (+y, toward the guard) on all 27 viblivion runs (builds `16`/`18`/`28`/`31`/`37`), ending ~128 units apart (`pc_pos` the only failing save check). Source: `src/Oblivion/AI/Actor.cpp` knockback `dir = GetLocationOnReference() - target->GetLocationOnReference()` (still on `origin/main`, checked); PR #74 flips it to `target - this` (checked in the PR diff). Build `38` (`fix-issue69-attack-handling`, `0c352e9` = PR #74 head) had no run of this scenario. Secondary noise: the guard's arrest greeting is random (Retail always "Break the law on my watch…"; viblivion varies), and 8 of 25 viblivion runs take other outcomes. Repro (Oblivion64.exe): `tgm`, `player.placeatme 0002937e 1 150 0`, click the guard, `startcombat player`, take an unblocked hit, compare `player.getpos y` before and after: the player slides toward the guard.

## Evidence & References

subagent report 2026-12-08

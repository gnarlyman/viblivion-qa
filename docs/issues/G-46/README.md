# G-46: Magic / Combat — Active-Effect Icon and Green Shader on the Player during the Bandit Fight, viblivion Only (`s_coast_fort`)

| Field | Value |
|---|---|
| **ID** | `G-46` |
| **Domain** | Game Issue (candidate) |
| **Category / Title** | Magic / Combat — Active-Effect Icon and Green Shader on the Player during the Bandit Fight, viblivion Only (`s_coast_fort`) |
| **Status** | **OPEN — can't be tested in the current script** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Worker w16: shots `f2055`–`f2637` of `V#2915` (b53), `V#2691`, `V#963`, `V#1031`, `V#2082`, `V#2208` show a top-right active-effect icon and a green shader on the player; none of `R#2428`, `R#2424`, `R#2371`, `R#2242`, `R#2145`, `R#595` do (sheets `workers\w16\coast_2055.png`, `icon.png`). The end saves show no active-effect difference (expired by then). Attackers are bandits (`LL2NPCPotionsPoison25` 0x8DABE in Oblivion.esm), so a poisoned weapon hit is the best guess; unproven. Also b53 vs b37 (one run each): the yaw snap (+18.5° at key 604) is gone and the first-hit knockback now goes +y like Retail (PR #74, G-34); state track 50 → 75. The low visual (21.8) is the free bandit fight (AI/H-31); fix: `tdetect` before `coc FortHomesteadExterior` and recapture. Probe idea: `s_poisoned_weapon_hit`. **Script fix validated (`a6fa216`, `tdetect` before the `coc`):** `s_coast_fort` 56.90 → 85.34 (visual 21.8 → 78.6); same fix in `s_cave_crackedwood` 84.08 → 96.76 (worker w12's goblin race). One run each; the icon question is now untestable in this scenario (no fight). **Re-test 2026-12-08 (build 63, clean harness `f4d2d7c`, Retail clock, two passes):** `s_coast_fort` no longer has a fight (H-112), so the symptom can't occur.

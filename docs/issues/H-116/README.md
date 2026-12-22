# H-116: `s_wave2_magic_vampire_shrine`: the Vampire Feed Message Box Opens 7 Frames Early on the Retail Clock

| Field | Value |
|---|---|
| **ID** | `H-116` |
| **Domain** | Harness / QA Shim (clock) or Game (candidate) |
| **Category / Title** | `s_wave2_magic_vampire_shrine`: the Vampire Feed Message Box Opens 7 Frames Early on the Retail Clock |
| **Status** | **Fixed** on the Retail clock (`333c533`). The scenario pins the vampire quest poll. Exact-clock timing remains open under [H-121](../H-121/README.md). |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

**Root cause (cdb on both engines, not a game bug, not a clock-API gap):** the "hunger satisfied" box comes from `VampireScript` (quest `Vampire` 00024299, `fQuestDelayTime 0.5`) polling `HasVampireFed`. Mode 3 is held only if the box opens while another menu fades (`PostIdleStuff` sets `bLockMenuModeForFade`; InterfaceManager.cpp:3726/3754, Retail 0x00583F40); here that is the HUDInfoMenu 0.15 s fade-out. The quest delay counts down from boot, including the main menu: Retail 637 menu frames + 2 load frames clamped to 0.166 s (delay 4.051 at world entry), viblivion 91 frames + one 0.15 s load frame (3.333). That leaves the 0.5 s poll 8-9 frames apart, so Retail's box opens inside the fade (mode 3 for 15 frames) and viblivion's after it. **Fix:** the scenario sets `Vampire.fQuestDelayTime to 0.001` right after the `coc TestVampireInterior` (frames 3600-3735). New Retail golden R#3931. **Retail clock:** V#3932 / V#3933 = 88.16 / state 79.75 on both passes (was 83.59 / 69.74); the box opens and closes on the same frames as Retail; discrete game-state gate cleared. **Still open:** the exact clock (`--no-retail-clock`, V#3934) gives 77.01 because the feed ends about 5 frames late there and the box misses its close; also the `.ess` gate and a Retail-only box near Retail frame 19489, both present before the fix. The broader cause is tracked as H-121. Evidence: scratchpad `h116\`.

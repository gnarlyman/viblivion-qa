# AI-280: Gather walked toward a plant ground it could never reach

**AI Play Issue / gathering.** Harness fix in place; live check pending.

## Problem

Haiku v17bc (`20261219_003437_ac51`, model turns 130-168) took the Sinderion Nirnroot job while on the `kvatch_gear` goal. It then called `gather` eight times from inside Skingrad, a separate worldspace. Each call chose the plant ground near Gottshaw Inn, 106,646 units away. Every walk ended `stuck` with the same distance left, and the hint said to call gather again.

## Change

- A ground more than `GROUND_WALK_MAX` (20,000) units away is not walked to. The outcome is `ground_too_far`, with a hint to travel there first.
- A walk that closes less than `GROUND_PROGRESS` (200 units) drops the ground. The outcome is `ground_unreachable`, with a hint to leave the city or building first.
- The `kvatch_gear` goal now asks for gold from work that pays soon, such as Fighters Guild contracts, bounties and loot sales. It says to skip long collecting quests. The job list already rated Sinderion's quest "Poor for urgent income".

## Verification

`tests/test_play_gather.py::test_a_far_or_stuck_gather_walk_is_given_up`. Live check pending.

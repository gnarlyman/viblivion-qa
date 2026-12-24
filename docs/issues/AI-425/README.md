# AI-425: Twelve waits of five seconds for one scene

**Status: FIXED on 2026-12-24 in code and tests. Live evidence is still to come.**

## Seen

`life_01_032`, decisions 39 to 73, the welcome of Martin at Cloud Ruler Temple. She waited twelve times for five seconds, asked four times
whether the part was over, and read the journal four times. `listen` sits out such a scene in one decision, and when she used it at last
(decision 74) Martin spoke to her. The better text for `listen` ([AI-420](../AI-420/README.md)) had not been enough.

## Cause

`wait` and `listen` do the same thing for her, and only `listen` knows when the scene is over. All 45 waits of two seconds or more in 37
sessions of the three careers were for a scene, or for what she had set off, such as a gate that closes.

## Fix

A `wait` of two seconds or more, with no enemy near, is carried out as `listen`: it ends when somebody speaks to her, when it has been
quiet for twelve seconds, when she is hurt or in danger, when a line comes again, or after a minute.

`skills.lets_a_scene_play`, `session._skill_for`. Test: `tests/test_play_vision.py`.

# AI-702: Flames of a past fight were taken for ground that hurts

**AI Play / Navigation** · fixed in code and tests · found on 2026-12-26 in `rt_life_43`

After Kathutet was dead, Mazgra burned on for 15 seconds, one health a second. The harness took that for hurting ground ([AI-501](../AI-501/README.md)) and led Mazgra back off it three times.

**Cause:** the rule already left out a harmful effect on the player, but it asked for a field `harmful` that no recording has.

**Measured:** in the last 260 sessions this rule acted 35 times. Three times such an effect was active, each time for one health a second. At real barriers and traps there was none.

**Fix**, for every character: fire, frost, shock, damage, absorb and sun effects count by their code, also when they have just ended. A loss much faster than the effect is still the ground.

Test: `tests/test_play_hurting.py`.

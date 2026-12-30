**Harness issue (AI play).** `batch1_neutral_143`, 2026-12-30, Crucible (incident 74).

## What happened
At 01:50 Veyra had to wait for a meeting at midnight. The planner asked for `wait_hour` until 23, then until 0. Both were refused with "it is that time already", and no evening came. Veyra followed Ma'zaddha about and stood before a locked house instead.

## Cause
`pilot._just_past` refuses each hour that began less than four hours ago. This was built for AI-543: a plan written at three said "wait until six", was carried out at nine, and cost a day. The rule never asked when the plan was written. A plan written at 01:50 that says 23 means the next evening.

## Plan
Remember the clock at which a plan was asked for. The hour is "already" there only if it came after that, or if it is that very hour now.

## Fixed in #249
A plan remembers the clock at which it was asked for. An hour that was over before that means the next one.

## What happens
`vanilla_new_good_064` (raw incident #207), the test room of Fort Bulwark `01001CF2`. Brienne held Rodgar's Sword, which belongs into the chest `01001D16` there. The plan step "stash" became a trip home to Battlehorn Castle four times (decisions 37-41, 63-67), each "stuck" at (17,-791,-134).

## Cause
`stash.next_step` knew the right chest, but used it only when the chest was among the things in sight. Otherwise it went on to the ordinary storage at home.

## Fix
When a chest in this place waits for something she carries and is out of sight, the step is to travel to that chest. Nothing goes home before.

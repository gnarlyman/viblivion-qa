## What happens
Once a character has been told "You are going in circles ... take another way", every walk ended after its first look. The character decided to leave, the walk code looked for the exits, saw the warning in the same picture and gave the decision back. The next decision did the same.

## Evidence
- Incident 249, `batch1_good_186`, Vitharn Keep: decisions 112, 113 and 129 "fast travel Crucible" each became `survey exits -> searched` and nothing more.
- Six sessions (batch1_good_185/186, batch1_knight_187, batch1_neutral_191, vanilla_new_evil_020, vanilla_new_good_015): with the warning up 54 of 56 walks stopped after the look, without it 136 of 416.

## Cause
`onward._goes_on` ended on any `stalled`, also on one that was there when the character decided.

## Fix
A plan keeps whether the warning was there when it was made (`onward._warned`). Only a new one ends the walk. Test: `test_only_a_warning_that_is_new_ends_the_way`.
